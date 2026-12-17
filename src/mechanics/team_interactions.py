"""Project the existing component evidence in an explicit team scenario."""

from collections import Counter
from fractions import Fraction
import hashlib
import json

from src.mechanics.catalog_components import usable_component_number
from src.mechanics.combat_rules import nominal_all_heads
from src.mechanics.resource_rules import evaluate_status_condition
from src.recommender.sin_resource_estimator import SINS


SCHEMA = "team_mechanics_v1"
_METADATA = {
    "source_scope", "source_action_span", "source_unit_evidence", "resource_spend", "parameter_scaling",
    "resource_stock_requirement", "identity_passive_active", "ego_passive_active", "sin_requirement",
    "conditional_skill", "exclusive_branch", "recipient_selection",
}


def _units(effect):
    return {unit: amount for unit, amount in (
        ("potency", effect["potency_delta"]), ("count", effect["count_delta"]),
        (effect["other_value_unit"], effect["other_value"]),
    ) if unit is not None and amount is not None}


def _effect_view(row):
    effect, link = row["effect"], row["interaction"]
    return {
        "identity_id": row["identity"]["id_code"], "role": row["identity"]["role"],
        "source": {key: effect[key] for key in ("source_component_key", "source_entity_type", "source_url",
                                               "source_snapshot_sha256", "source_text")},
        "mechanic_id": row["mechanic_definition_id"], "operation": effect["effect_type"],
        "definition_match_status": row["definition_match_status"],
        "trigger": effect["trigger"], "recipient": effect["recipient"], "values": _units(effect),
        "conditions": effect["conditions"], "passive_activation": row.get("passive_activation"),
        "condition_status": row.get("source_condition_status", "unknown"),
        "activation": link["activation"], "potential": link["status"],
        "mechanics_verified": effect["mechanics_verified"],
        "target_standard_verified": effect["target_standard_verified"],
        "partners": link["partners"], "requires_same_target": link["requires_same_target"],
        **{key: link[key] for key in ("scaling_operands", "definition_dependencies", "source_application_dependencies",
                                     "recipient_projection", "actor_projection", "skill_target_projection",
                                     "recipient_spend_projections") if key in link},
    }


def _status_gate(definition, recipient, unit, **bounds):
    return {"status_at_recipient": {"mechanic_id": definition, "recipient": recipient, "unit": unit, **bounds}}


def _event_eligibility(row, event, facts, dictionary):
    effect = row["effect"]
    if not effect["trigger"] or not event.get("event"):
        return None
    if event["event"] != effect["trigger"] or row.get("passive_activation") == "inactive":
        return False
    if row.get("skill_form_status") == "not_selected":
        return False
    if row.get("passive_activation") == "unknown" or row.get("skill_form_status") == "unknown":
        return None
    if row.get("definition_match_status") == "definition_conflict":
        return None

    gates = []
    unresolved = ("branch_condition_status" in row and not any(
        condition["condition_type"] == "source_condition_tree" for condition in effect["conditions"]
    ))
    for condition in effect["conditions"]:
        kind = condition["condition_type"]
        if kind == "source_condition_tree":
            gates.append(condition["condition_tree"])
        elif kind in {"self_status_at_least", "target_status_at_least", "resource_stock_requirement"}:
            resource = dictionary.resolve(condition.get("mechanic"), effect["source_snapshot_sha256"])
            unit = condition.get("unit")
            recipient = condition.get("recipient") or ("target" if kind.startswith("target_") else "self")
            bounds = {key: condition[key] for key in ("minimum", "maximum") if condition.get(key) is not None}
            if amount := condition.get("amount"):
                bounds["minimum"] = amount
            if not resource or not unit or not bounds:
                unresolved = True
            else:
                gates.append(_status_gate(resource["mechanic_id"], recipient, unit, **bounds))
        elif kind == "source_scope" and condition.get("coin_index") is not None:
            gates.append({"fact": "coin_index", "value": condition["coin_index"]})
        elif kind == "activation_limit":
            used = event.get("activations_in_period")
            if condition.get("period") in {None, "unknown"} or type(used) is not int or used < 0:
                unresolved = True
            elif used >= condition["count"]:
                return False
        elif kind == "conditional_skill" and row.get("skill_form_status") != "available":
            unresolved = True
        elif kind == "random_target" and effect["recipient"] == "self":
            # Indiscriminate skill targeting does not select the owner of a self effect.
            continue
        elif kind == "tremor_event" and condition.get("operation") in {
            "trigger_tremor_burst", "reduce_count", "scale_stagger_threshold_raise",
        }:
            continue
        elif kind not in _METADATA:
            unresolved = True
    eligible = evaluate_status_condition({"all": gates}, facts)
    return None if unresolved and eligible is not False else eligible


def _recipient(row, event):
    target = event.get("target_id")
    if row["effect"]["recipient"] == "self":
        return row["identity"]["id_code"]
    if not isinstance(target, str) or not target:
        return None
    if row["effect"]["recipient"] in {"enemy", "target"} and not row["effect"]["recipient_selector"]:
        return target
    return target if any(target in item["selected_ids"] for item in row["interaction"].get("recipient_projection", ())) else None


def _pool_key(dictionary, mechanic, unit, recipient):
    profile = dictionary.records.get(mechanic, {}).get("resource_profile", {})
    if unit not in profile.get("units", ()):
        return None
    if profile.get("scope") == "shared":
        return mechanic, unit, None
    if profile.get("scope") == "bearer" and recipient:
        return mechanic, unit, recipient
    return None


def _resource_id(dictionary, spec, digest):
    definition = dictionary.resolve(spec.get("mechanic"), digest)
    resolved = definition["mechanic_id"] if definition else None
    explicit = spec.get("resource_id")
    if explicit is None:
        return resolved
    return explicit if explicit in dictionary.records and (not spec.get("mechanic") or explicit == resolved) else None


def _spend_bound(spend):
    mode = spend.get("mode")
    requested, maximum = spend.get("requested_amount"), spend.get("max_spend")
    if mode == "up_to":
        # The two source formats name the upper bound differently only for up_to.
        if maximum is not None and requested is not None and maximum != requested:
            return None
        return {"max_spend": maximum if maximum is not None else requested}
    if mode == "fixed" and maximum is None:
        return {"requested_amount": requested}
    if mode == "all" and maximum is None and requested is None:
        return {}
    return None


def _source_pays(spend):
    spender = spend.get("spender")
    return spender == "source_unit" or spender is None and spend.get("recipient") == "self"


def _stock_operation(row, recipient, dictionary):
    effect = row["effect"]
    spend = next((item for item in effect["conditions"] if item["condition_type"] == "resource_spend"), None)
    if spend:
        mechanic = _resource_id(dictionary, spend, effect["source_snapshot_sha256"])
        unit = spend.get("unit")
        bearer = row["identity"]["id_code"] if _source_pays(spend) else None
    else:
        mechanic = row["mechanic_definition_id"]
        values = _units(effect)
        unit = next(iter(values), None) if len(values) == 1 and effect["effect_type"] in {"gain", "apply"} else None
        if effect["effect_type"] in {"gain", "apply"}:
            scale = next((item for item in effect["conditions"] if item["condition_type"] == "parameter_scaling"), None)
            if scale:
                unit = scale.get("output_unit")
        bearer = recipient
    return spend, mechanic, unit, _pool_key(dictionary, mechanic, unit, bearer)


def _stock_input(dictionary, states):
    stocks = {}
    for entry in states:
        key = _pool_key(dictionary, entry["resource_id"], entry["unit"], entry.get("owner_id"))
        amount = entry.get("amount")
        if key is None or key in stocks or type(amount) is not int or amount < 0:
            raise ValueError("Expected one known nonnegative amount per scoped resource stock")
        stocks[key] = {"resource_id": key[0], "owner_id": key[2], "initial_amount": amount, "amount": amount,
                       "handled_change_ids": []}
    return stocks


def _known_status(facts, recipient, mechanic, unit):
    if recipient not in {"self", "target", "main_target"}:
        return None
    status = facts.get("statuses_by_recipient", {}).get(recipient, {}).get(mechanic)
    value = status.get(unit) if isinstance(status, dict) else None
    return value if type(value) is int and value >= 0 else None


def _scaled_value(scale, effect, facts, spent, linked, dictionary):
    amounts = []
    for operand in scale["operands"]:
        kind = operand["parameter"]
        if kind == "resource_spent" and operand.get("measurement") in {"actual_spent", "actual_spend"}:
            if operand.get("spend_effect_id"):
                amounts.append(linked["amount"] if linked else None)
            elif operand.get("linked_spend") == "same_clause" and spent and (
                spent["resource_id"], spent["unit"]
            ) == (_resource_id(dictionary, operand, effect["source_snapshot_sha256"]), operand.get("unit")):
                amounts.append(spent["amount"])
            else:
                return None
        elif kind == "status" and operand.get("measurement") in {None, "current_stock"}:
            definition = dictionary.resolve(operand.get("mechanic"), effect["source_snapshot_sha256"])
            amounts.append(_known_status(facts, operand.get("recipient"), definition["mechanic_id"], operand.get("unit"))
                           if definition else None)
        else:
            return None
    step, bonus, cap = (scale.get(key) for key in ("step", "bonus_per_step", "max_bonus"))
    if (not amounts or any(amount is None for amount in amounts) or not scale.get("output_unit")
            or len(amounts) != 1 or type(step) is not int or step <= 0 or type(bonus) is not int or bonus < 0):
        return None
    steps, remainder = divmod(amounts[0], step)
    value = steps * bonus
    # For an inexact ratio, a known cap can make both adjacent outcomes equal.
    if remainder and not (type(cap) is int and bonus > 0 and value >= cap):
        return None
    return {scale["output_unit"]: min(value, cap) if type(cap) is int else value}


def _action_scope(row, event):
    execution = event.get("execution_id")
    if not isinstance(execution, str) or not execution:
        return None
    coin = event.get("coin_index")
    resolution = event.get("resolution_id", coin if coin is not None else execution)
    if type(resolution) not in {str, int} or (coin is not None and type(coin) is not int):
        return None
    effect = row["effect"]
    return (row["identity"]["id_code"], effect["source_component_key"], effect["source_snapshot_sha256"],
            execution, coin, resolution)


def _linked_debit(scale, effect, event, prior, dictionary):
    if not scale or len(scale["operands"]) != 1:
        return None
    operand = scale["operands"][0]
    if operand.get("parameter") != "resource_spent" or operand.get("measurement") not in {"actual_spent", "actual_spend"}:
        return None
    if operand.get("recipient") != "self":
        return None
    predecessor = prior.get(operand.get("spend_effect_id"), {})
    receipt = predecessor.get("debit")
    if not receipt or receipt["action"] != "consume":
        return None
    if (receipt["resource_id"], receipt["unit"]) != (
        _resource_id(dictionary, operand, effect["source_snapshot_sha256"]), operand.get("unit")
    ) or receipt["event"] != operand.get("event", event.get("event")):
        return None
    if receipt["event"] in {"on_hit", "on_crit", "heads_hit", "tails_hit", "tremor_burst"} and (
        not event.get("target_id") or event["target_id"] != predecessor.get("target_id")
    ):
        return None
    return receipt


def _project_tremor(effect, event, facts, dictionary):
    instruction = next((item for item in effect["conditions"] if item["condition_type"] == "tremor_event"), None)
    if not instruction or not event.get("target_id"):
        return None, None
    definition = dictionary.resolve(instruction.get("mechanic"), effect["source_snapshot_sha256"])
    mechanic = definition["mechanic_id"] if definition else None
    scoped = facts.get("statuses_by_recipient", {}).get("target", {})
    if any(key != mechanic and dictionary._is_tremor_variant(key, allow_superposition=True) for key in scoped):
        return None, None
    count = _known_status(facts, "target", mechanic, "count")
    if count is None:
        return None, None
    if not count:
        return {}, None
    if instruction.get("operation") == "reduce_count":
        delta = effect["other_value"]
        if effect["other_value_unit"] == "count" and type(delta) is int and delta < 0:
            before, after = count, max(0, count + delta)
            return {"count": after - before}, {"mechanic_id": mechanic, "unit": "count", "before": before,
                                                "requested_delta": delta, "after": after}
    if instruction.get("operation") == "trigger_tremor_burst":
        potency = _known_status(facts, "target", mechanic, "potency")
        projected = dictionary.project_status(mechanic, event="tremor_burst_from_skill",
                                               state={"count": count, "potency": potency})
        thresholds = [row["result"]["amount"] for row in projected or () if row["result"]
                      and row["result"]["status"] == "applicable" and row["rule"] == "raise_stagger_threshold"]
        if len(thresholds) == 1:
            return {"stagger_threshold_raise": thresholds[0]}, None
    return None, None


def _project_event(row, event, recipient, operation, stocks, dictionary, prior, scope):
    effect, owner = row["effect"], row["identity"]["id_code"]
    if event.get("owner_id", owner) != owner:
        return {"status": "ineligible", "reason": "wrong_owner"}
    if recipient is None and effect["recipient"] != "self":
        return {"status": "unknown", "reason": "recipient_unresolved"}
    facts = {**event.get("facts", {}), "coin_index": event.get("coin_index")}
    scale = next((item for item in effect["conditions"] if item["condition_type"] == "parameter_scaling"), None)
    linked = _linked_debit(scale, effect, event, prior, dictionary)
    if scope:
        facts.update(source_action_owner_id=owner, source_action_execution_id=event["execution_id"],
                     source_action_resolution_id=scope[-1], skill_execution_id=event["execution_id"], skill_owner_id=owner)
        # Keep the actual outcomes in this resolution. A caller cannot replace one with a different receipt.
        outcomes = {key: action["outcome"] for key, action in prior.items()
                    if action["target_id"] == event.get("target_id")}
        facts["source_action_outcomes"] = outcomes
    if scale and any(operand.get("spend_effect_id") for operand in scale["operands"]):
        facts.pop("skill_resource_spend", None)
        if linked:
            facts["skill_resource_spend"] = linked
    statuses = {key: dict(value) for key, value in facts.get("statuses_by_recipient", {}).items()}
    if not event.get("target_id"):
        for scope in ("target", "main_target"):
            statuses.pop(scope, None)
    # A known ledger amount is the current amount at this point in the explicit sequence.
    for (mechanic, unit, bearer), stock in stocks.items():
        if bearer == owner:
            personal = statuses.setdefault("self", {})
            known = personal.get(mechanic)
            if stock["amount"] is None:
                if isinstance(known, dict):
                    personal[mechanic] = {key: value for key, value in known.items() if key != unit}
                continue
            if isinstance(known, dict) and unit in known and known[unit] != stock["amount"]:
                return {"status": "unknown", "reason": "conflicting_stock_facts"}
            personal[mechanic] = {**(known if isinstance(known, dict) else {}), unit: stock["amount"]}
    facts["statuses_by_recipient"] = statuses
    eligibility = _event_eligibility(row, event, facts, dictionary)
    if eligibility is not True:
        return {"status": "ineligible" if eligibility is False else "unknown", "reason": "event_or_conditions",
                "condition_status": "not_met" if eligibility is False else "unknown"}

    values, stock_result, status_change = _units(effect), None, None
    spend, mechanic, unit, pool = operation
    if spend and not _source_pays(spend):
        return {"status": "unknown", "condition_status": "met", "reason": "unresolved_spender"}
    if not spend and scale:
        values = _scaled_value(scale, effect, facts, None, linked, dictionary)
    if pool and not spend and not values:
        return {"status": "unknown", "condition_status": "met", "reason": "stock_gain_unresolved"}
    if spend or pool:
        if pool not in stocks or stocks[pool]["amount"] is None:
            return {"status": "unknown", "condition_status": "met", "reason": "stock_unavailable"}
        bound = _spend_bound(spend) if spend else None
        if spend and bound is None:
            return {"status": "unknown", "condition_status": "met", "reason": "spend_bound_unresolved"}
        previous = stocks[pool]
        instruction = {
            "action": "consume" if spend else "gain", "unit": unit, "owner_id": owner,
            "change_id": event["change_id"], "execution_id": event.get("execution_id"), "coin_index": event.get("coin_index"),
            **({"mode": spend["mode"], **bound}
               if spend else {"amount": values[unit], "owner_id": recipient}),
        }
        result = dictionary.project_stock(mechanic, stock=previous, instruction=instruction,
                                          facts={**facts, "source_component_can_use_pool": True})
        if result is None:
            return {"status": "unknown", "condition_status": "met", "reason": "stock_operation_unresolved"}
        stocks[pool] = result["state"]
        stock_result = {**result, "before": previous["amount"], "after": result["state"]["amount"],
                        "resource_id": mechanic, "unit": unit}
        zero_debit = spend and spend["mode"] in {"all", "up_to"} and result["status"] == "empty" and "receipt" in result
        if result["status"] != "applied" and not zero_debit:
            return {"status": "ineligible", "condition_status": "not_met", "reason": result["status"], "stock": stock_result}
    if scale and spend:
        values = _scaled_value(scale, effect, facts, stock_result.get("receipt"), linked, dictionary)
    elif spend and effect["effect_type"] == "consume":
        values = {unit: stock_result["actual_spent"]}
    elif not scale and any(item["condition_type"] == "tremor_event" for item in effect["conditions"]):
        values, status_change = _project_tremor(effect, event, facts, dictionary)
        if values == {}:
            return {"status": "ineligible", "condition_status": "not_met", "reason": "no_tremor_count"}
    elif not scale and effect["effect_type"] not in {"gain", "apply", "modify_count", "modify_power", "modify_damage", "consume"}:
        values = None
    return {"status": "projected" if values or stock_result else "unknown", "recipient_id": recipient,
            "condition_status": "met", "value_status": "projected" if values else "unknown", "values": values or None,
            **({"stock": stock_result} if stock_result else {}),
            **({"status_change": status_change} if status_change else {})}


def _ego_budget(report, context):
    stock = {sin.casefold(): amount for sin, amount in context.get("sin_stock", {}).items()}
    if not stock.keys() <= {sin.casefold() for sin in SINS}:
        raise ValueError("Unknown Sin in shared stock")
    modes = context.get("ego_modes", {})
    equipment = {row["ego_id"]: row for row in report["ego"]["equipment"]["assignments"]}
    cards = {row["source_slug"]: row for row in report["catalog_components"]["entities"] if row["kind"] == "ego"}
    costs = {row["source_slug"]: row for row in report["catalog_components"].get("ego_costs", ())}
    requests, sum_costs, claimants = {}, Counter(), Counter()
    for slug, mode in modes.items():
        card, cost, assignment = cards.get(slug), costs.get(slug), equipment.get(slug, {})
        sp = ((cost or {}).get("sp_by_mode") or {}).get(mode, {})
        priced = (mode in {"awakening", "corrosion"} and card and card["target_standard_verified"]
                  and not card["tier_exception"] and assignment.get("status") == "valid" and cost
                  and sp.get("status") in {"source_mode", "confirmed"}
                  and not any(part["source_component_key"].split(":")[-2] == mode
                              for part in cost["conditional_adjustments"]))
        sin = cost["sin"] if priced else None
        if sin:
            sum_costs.update(sin)
            claimants.update(sin.keys())
        requests[slug] = {"mode": mode, "sin_cost": sin, "sp_evidence": sp,
                          "source": {key: card[key] for key in ("source_url", "source_snapshot_sha256")}
                          if card else None, "actual_use": "unknown"}

    complete = bool(requests) and all(row["sin_cost"] for row in requests.values())
    deficits = {sin: amount - stock[sin] for sin, amount in sum_costs.items()
                if type(stock.get(sin)) is int and 0 <= stock[sin] < amount}
    known = complete and all(type(stock.get(sin)) is int and stock[sin] >= 0 for sin in sum_costs)
    return {"stock": stock or None, "requests": requests, "requested_sin": dict(sum_costs) if complete else None,
            "sin_status": "insufficient" if complete and deficits else "sufficient" if known else "unknown",
            "deficits": deficits if complete else None,
            "competing_affinities": [sin for sin in sorted(deficits) if claimants[sin] > 1] if complete else [],
            "scope": "same_stock_no_intervening_generation"}


def _status_check(dictionary, check):
    definition = dictionary.resolve(check["mechanic_id"])
    if definition is None:
        return {**check, "projections": None}
    projections = dictionary.project_status(definition["mechanic_id"], event=check["event"],
                                            state=check["state"], skill=check.get("skill"))
    rules = [rule for rule in definition["rules"] if rule.get("implementation") ==
             "src.mechanics.resource_rules.project_status_rule"]
    return {**check, "projections": [
        {**row, "source": rule.get("source"), "source_text": rule.get("source_text")}
        for row, rule in zip(projections, rules, strict=True) if rule["event"] == check["event"]
    ]}


def _json_projection(value):
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else {"numerator": value.numerator, "denominator": value.denominator}
    if isinstance(value, dict):
        return {key: _json_projection(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_projection(item) for item in value]
    return value


def _skill_view(part):
    power_fields = ("base_power", "coin_power", "coin_count")
    fields = (*power_fields, "sin", "defense_level", "offense_level", "attack_weight")
    numbers = {field: part["numbers"][field] if part["target_standard_verified"] and usable_component_number(part, field)
               else None for field in fields}
    return {
        "identity_id": part["identity_id"], "kind": part["kind"], "group": part["group"],
        "source_url": part["source_url"], "source_snapshot_sha256": part["source_snapshot_sha256"],
        "target_standard_verified": part["target_standard_verified"], **numbers,
        "nominal_all_heads": nominal_all_heads(*(numbers[field] for field in power_fields)),
        "readiness": part["readiness"]["critical_groups"].get("skill_power"),
    }


def project_team_interactions(report, dictionary, context, *, manifest_sha256):
    """Expose candidate dependencies and only the effects of explicitly supplied events."""
    catalog = report["catalog_components"]
    rows = {row["effect"]["effect_id"]: row for row in report["catalog_status_evidence"]["effects"]}
    stocks = _stock_input(dictionary, context.get("resource_stocks", ()))
    events = context.get("effect_events", ())
    linked_producers = {
        operand["spend_effect_id"] for row in rows.values()
        for condition in row["effect"]["conditions"] if condition["condition_type"] == "parameter_scaling"
        for operand in condition["operands"] if operand.get("spend_effect_id")
    } if events else set()
    projections, actions, completed_resolutions = {}, {}, {}
    for event in events:
        change = event["change_id"]
        if not isinstance(change, str) or not change or change in projections:
            raise ValueError("Effect events require distinct change IDs")
        effect_id = event["effect_id"]
        result = {"status": "unknown", "reason": "effect_not_in_roster"}
        if effect_id in rows:
            row = rows[effect_id]
            scope = _action_scope(row, event)
            prior = actions.setdefault(scope, {}) if scope is not None else {}
            occurrence = (*scope[:-1], effect_id) if scope is not None else None
            resolutions = completed_resolutions.get(occurrence, {})
            explicit_resolution = event.get("resolution_id") is not None
            recipient = _recipient(row, event)
            operation = _stock_operation(row, recipient, dictionary)
            if prior.get(effect_id, {}).get("outcome", {}).get("executed") is True:
                result = {"status": "ineligible", "reason": "duplicate_action"}
            elif resolutions and (not explicit_resolution or not all(resolutions.values())):
                result = {"status": "unknown", "reason": "ambiguous_action_resolution"}
            elif scope is None and effect_id in linked_producers:
                result = {"status": "unknown", "reason": "linked_action_scope_unresolved"}
            else:
                result = _project_event(row, event, recipient, operation, stocks, dictionary, prior, scope)
                if scope is not None and event.get("event") == row["effect"]["trigger"] and result.get("reason") != "wrong_owner":
                    status = result["status"]
                    if status != "unknown":
                        outcome = {"owner_id": scope[0], "execution_id": event["execution_id"],
                                   "resolution_id": scope[-1], "executed": status == "projected"}
                        debit = result.get("stock", {}).get("receipt") if outcome["executed"] else None
                        prior[effect_id] = {"outcome": outcome, "target_id": event.get("target_id"),
                                            "debit": {**debit, "event": event["event"]} if debit else None}
                        if outcome["executed"]:
                            completed_resolutions.setdefault(occurrence, {})[scope[-1]] = explicit_resolution
            if result["status"] == "unknown" and "stock" not in result:
                _, mechanic, unit, pool = operation
                # A later event cannot use a stock whose earlier change was unresolved.
                for key, stock in stocks.items():
                    if key == pool or pool is None and key[:2] == (mechanic, unit) and recipient is None:
                        stocks[key] = {**stock, "amount": None}
        projections[change] = {"effect_id": effect_id, **result}
    skills = {part["source_component_key"]: _skill_view(part) for part in catalog["components"] if not part["passive"]}
    context_key = hashlib.sha256(json.dumps(context, sort_keys=True, allow_nan=False).encode()).hexdigest()
    status_checks = [_json_projection(_status_check(dictionary, check)) for check in context.get("status_checks", ())]
    return {"schema_version": SCHEMA, "component_run": catalog["run"], "component_manifest_sha256": manifest_sha256,
            "context_sha256": context_key,
            "effects": {key: _effect_view(row) for key, row in rows.items()}, "event_projections": projections,
            "equipped_ego_requirements": {entry["report"]["ego"]["slug"]: {
                "cost": entry["report"]["ego"]["resource_cost"], "affinity_coverage": entry["report"]["required_sin_coverage"],
                "verified_affinity_coverage": entry["report"]["verified_affinity_for_displayed_cost"],
            } for entry in report["ego"]["resource_coverage"]},
            "status_checks": status_checks, "skills": skills, "ego_budget": _ego_budget(report, context),
            "resource_stocks": [{"unit": key[1], **state} for key, state in stocks.items()],
            "skill_form_projections": catalog.get("skill_form_projections", {}),
            "execution_effects": catalog.get("execution_effects", []),
            "coverage": catalog.get("critical_group_coverage", {}), "missing_entity_sources": catalog["missing_entity_sources"],
            "sin_supply": {"verified": report["sin"]["verified_target_affinity_coverage"],
                           "scope": "affinity_coverage", "per_turn": None},
            "structure": report["structure"]}
