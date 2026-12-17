"""Shared rules used by records in the existing status dictionary."""

from fractions import Fraction
from numbers import Real
from operator import ge, gt, le, lt
import re


_UNIQUE_AMMO = re.compile(r"^Unique Ammo(?:$|\b)", re.I)
_CAPACITY = re.compile(r"^(?P<bound>Min|Max)(?: (?P<unit>Capacity|Stack|Value|Count))?\s*:\s*(?P<amount>\d+)$", re.I)
_STAT_CHANGE = re.compile(r"^(?P<event>Before Attack: )?(?P<verb>gain|lose) [+-]?(?P<number>\d+) (?P<stat>Atk Weight|Clash Power|Offense Level|Defense Level|(?:Max |Min )?Speed)$", re.I)
_DAMAGE = re.compile(r"^Deal[s]? \+(?P<amount>\d+)% damage$", re.I)
_STACK_MUTATION = re.compile(r"^(?P<event>Turn Start|Turn End|Combat Start|Attack End): (?P<verb>lose|reduce|gain|increase) (?P<amount>\d+) (?P<unit>Stack|Count|Value|Potency)\.?$", re.I)
_STACK_RESET = re.compile(r"^(?P<event>Turn Start|Turn End|Combat Start|Attack End): (?:remove all stacks|reset (?:the )?(?P<unit>Stack|Count|Value) to 0)\.?$", re.I)
_ROLE = re.compile(r"^Identities that have Base Attack Skills\b", re.I)
_SKILL_SPEND = re.compile(r"^(?:Spent|Consumed) (?:by|when(?: using)?|for) certain Skills\b", re.I)

_RELATED_AMMO = {"ArrowInTheEyeFau", "FreischutzShotCount", "ReloadLament", "FullReload", "MeursaultSporeBulletReloading"}
_FIXED_POOLS = {"Bullet", "ArrowShiFau", "BulletLament"}
FORM_RESOURCE_IDS = {"status:ThePowerOfLoveAndHate": "Love-Hate Count", "status:BlackTearsAlly": "Deep Tears"}
_RELOAD_TARGETS = {
    "FullReload": (), "ReloadLament": ("BulletLament",),
    "MeursaultSporeBulletReloading": ("MeursaultSporeBulletLong", "MeursaultSporeBulletShort"),
}
_AMMO_ALIASES = {
    "ReloadLament": ("Reload (Solemn Lament)",), "MeursaultSporeBulletReloading": ("Reload -Germination-",),
    "MeursaultSporeBulletLong": ("Spore Round -Base-",), "MeursaultSporeBulletShort": ("Spore Round -Buckshot-",),
    "BulletPropellantAlly": ("Tigermark Rounds",), "BulletPropellantSpecialAlly": ("Savage Tigermark Rounds",),
}


def _ids(*tags):
    return [f"status:{tag}" for tag in tags]


def _rule(action, text, *, event=None, **fields):
    return {"action": action, "event": event, "source_text": text, **fields}


def _pool(record):
    return record["source_key"] in _FIXED_POOLS or any(_UNIQUE_AMMO.match(line) for line in record.get("clauses", ()))


def _ammo_rules(tag, lines, text):
    if tag in _RELOAD_TARGETS:
        fields = {"resources": _ids(*_RELOAD_TARGETS[tag]), "operation": "reset_then_refill", "target_stock": "maximum"}
        if tag == "FullReload":
            fields["resource_selector"] = "currently_owned_ammo"
        elif tag == "ReloadLament":
            fields.update(cost={"mechanic_id": "combat:sp", "formula": "(30 - (The Living + The Departed)) / 2",
                                "rounding": "down"}, split="passive_probabilities", minimum_each=1)
        elif tag == "MeursaultSporeBulletReloading":
            fields.update(cost={"mechanic_id": "combat:sp", "formula": "(16 - sum of Spore Round) / 2", "rounding": "down"})
        yield _rule("reload", text, **fields)
    elif tag == "BulletLament":
        yield _rule("shared_capacity", lines[1], units=["potency", "count"], upper=20, scope="same_bearer")
        yield _rule("spend_selection", lines[3], event="shot", selection="random", units=["potency", "count"])
    elif tag in {"BulletPropellantAlly", "BulletPropellantSpecialAlly"}:
        yield _rule("cumulative_spend_requirement", next(line for line in lines if line.startswith("At 8+")),
                    resources=_ids("BulletPropellantAlly", "BulletPropellantSpecialAlly"), minimum=8,
                    outcome="replace_passive_grant", separate_stocks=True)
    elif tag == "ArrowInTheEyeFau":
        yield _rule("return_resource", next(line for line in lines if line.startswith("Expires on:")), event="expiry",
                    resource_id="status:ArrowShiFau", recipient="Shi East Section 3 Faust", based_on="stack")
        yield _rule("generate", next(line for line in lines if line.startswith("Turn Start:")), event="turn_start",
                    mechanic_id="status:Laceration", unit="potency", recipient="bearer", based_on="stack")
    elif tag == "FreischutzShotCount":
        yield _rule("counter_changes_by_skill", text, maximum=7, unit="value",
                    modifies=["combat:base_power", "combat:coin_power"], scope="Magic Bullet Outis Skill 3")
    for line in lines:
        if "cannot be gained or" in line and "external effects" in line:
            exceptions = ["Hollow"] if 'excluding the "Hollow"' in line else []
            yield _rule("restrict_external_change", line, exceptions=exceptions)
        if "Some attacks cancel" in line:
            yield _rule("missing_resource", line, outcome="some_attacks_cancel", scope="unspecified_actions")
        if match := re.fullmatch(r"When spent, inflict (\d+) Spore on target On Hit", line):
            yield _rule("inflict_after_spend", line, event="on_hit", amount=int(match[1]), mechanic="Spore", recipient="target")


def _cross_status_rules(tag, lines, text, source):
    executable = f"{__name__}.project_status_rule"
    if tag == "Switch_Vibration":
        yield _rule("convert_status", text, event="amplitude_conversion", recipient="target", family="Tremor", preserve=["potency", "count"],
                    source=source, covered_clauses=lines, implementation=executable, variant_inputs=["current_variant", "incoming_variant"],
                    distinct_variants=True,
                    excluded_state={"current_variant": ["derived:tremor_superposition"]},
                    runtime_inputs=["current_variant", "incoming_variant", "potency", "count"])
    elif tag == "FusionVibration":
        yield _rule("fuse_status_behavior", lines[0], event="amplitude_entanglement", recipient="target", output="Tremor - Superposition",
                    output_id="derived:tremor_superposition", preserve=["potency", "count"], source_units_text=lines[1], source=source,
                    covered_clauses=lines[:2], implementation=executable, variant_inputs=["current_variant", "incoming_variant"],
                    runtime_inputs=["current_variant", "incoming_variant", "potency", "count"],
                    blocked_fields=["member_merge_order_and_duplicate_behavior"])
        yield _rule("redirect_conversion", lines[2], event="amplitude_conversion", from_status="Tremor - Superposition",
                    operation="fuse_status_behavior", requires={"current_variant": "derived:tremor_superposition"},
                    output_id="status:FusionVibration", source=source, covered_clauses=[lines[2]], implementation=executable,
                    runtime_inputs=["current_variant"])
        yield _rule("convert_status", lines[3], event="turn_end", recipient="target", output_id="status:Vibration", source=source,
                    covered_clauses=[lines[3]], implementation=executable, blocked_fields=["turn_end_conversion_axis_values"],
                    output_axes={"potency": None, "count": None},
                    requires={"current_variant": "derived:tremor_superposition"}, runtime_inputs=["current_variant"])
    elif tag == "VibrationEcho":
        yield _rule("damage_on_burst", lines[0], event="tremor_burst", damage_affinity="sloth", affinity="sloth", based_on="potency",
                    source=source, unit="hp", recipient="bearer", implementation=executable, runtime_inputs=["potency"],
                    amount_scope="status_damage_request_before_affinity_resolution", covered_clauses=[lines[0]])
    elif tag in {"VibrationBleeding", "VibrationIgnition"}:
        other, affinity = ("Laceration", "lust") if tag == "VibrationBleeding" else ("Combustion", "wrath")
        yield _rule("damage_on_burst", lines[0], event="tremor_burst", damage_affinity=affinity, source=source,
                    inputs=_ids("Vibration", other), other_status_count_delta=-1, arithmetic_scope="source_text",
                    related_status_change={"mechanic_id": f"status:{other}", "unit": "count", "delta": -1},
                    blocked_fields=["mixed_status_damage_grouping_and_rounding", "ordering_between_damage_and_count_change"])
    elif tag == "VibrationContinue":
        for line, unit in zip(lines[:2], ("potency", "count"), strict=True):
            yield _rule("extra_burst_chance", line, event="tremor_burst_from_skill_or_coin", based_on=unit, max_percent=50)
    elif tag in {"BloodDinner_Accumulation", "BloodDinner_Common_Accumulation"}:
        shared = tag.endswith("Common_Accumulation")
        operand = "team_spent_in_encounter" if shared else "bearer_spent_in_encounter"
        yield _rule("track_spend", lines[-1], event="counter_query", resource_id="status:BloodDinner", period="encounter",
                    scope="shared" if shared else "bearer", recipient="team" if shared else "bearer", unit="value",
                    based_on=operand, source=source, covered_clauses=[lines[-1]], implementation=executable, runtime_inputs=[operand],
                    **({"maximum_amount": 999} if not shared and lines[0] == "Max Value: 999" else {}))
    elif tag == "SuperCoin":
        yield _rule("preserve_coin", lines[0], event="clash_lose")
        yield _rule("set_coin_power", lines[-1], event="clash_lose", amount=1)
    elif tag == "CoverAttack":
        yield _rule("trigger_follow_up", lines[0], event="source_attack_end", skill_slot=1, same_target=True,
                    affects_upcoming_skills=False)


def _general_rules(record):
    for clause in record.get("clauses", ()):
        if match := _STACK_MUTATION.fullmatch(clause):
            action = "decrease" if match["verb"].lower() in {"lose", "reduce"} else "increase"
            # The existing dictionary already captures these decreases.
            if any(rule["action"] == action and rule["event"] == match["event"].lower().replace(" ", "_")
                   and rule.get("amount") == int(match["amount"]) and rule.get("unit") == match["unit"].lower()
                   for rule in record["rules"]):
                continue
            yield _rule(action, clause, event=match["event"].lower().replace(" ", "_"),
                        amount=int(match["amount"]), unit=match["unit"].lower(), conditions=None)
        elif match := _STACK_RESET.fullmatch(clause):
            yield _rule("reset", clause, event=match["event"].lower().replace(" ", "_"), unit=(match["unit"] or "stack").lower())
        elif match := _STAT_CHANGE.fullmatch(clause):
            yield _rule("modify_stat", clause, event="before_attack" if match["event"] else None,
                        parameter=match["stat"].lower().replace(" ", "_"),
                        amount=int(match["number"]) * (-1 if match["verb"].lower() == "lose" else 1))
        elif match := _DAMAGE.fullmatch(clause):
            yield _rule("modify_damage", clause, unit="damage_percent", amount=int(match["amount"]))


def enrich_definition(record, core_ids):
    tag, name, text = record["source_key"], record["name"], record["source_text"] or ""
    lines = record.get("clauses", [])
    families = []
    if _pool(record) or tag in _RELATED_AMMO or tag and tag.startswith("FreishutzOutisEgoBullet_"):
        families.append("ammunition")
    if record["mechanic_id"] in core_ids:
        families.append("core_status")
    if record["related"] or tag and tag.startswith("Vibration") and tag not in {"Vibration", "VibrationExplosion"}:
        families.append("derived_status")
    if _pool(record) or tag in {"Charge", "BloodDinner", "DinnerField"} or any("Resource used by certain" in line for line in lines):
        families.append("resource")
    if tag in {"FreischutzShotCount", "BloodDinner_Accumulation", "BloodDinner_Common_Accumulation"} or tag and any(
        limit["unit"] in {"stack", "value"} for limit in record["limits"]
    ):
        families.append("counter")
    if re.search(r"\b(?:Base|Coin|Clash|Final|Attack|Defense) Power\b", name, re.I):
        families.append("power_modifier")
    if re.search(r"\b(?:Damage (?:Up|Down)|Fragility|Fragile|Protection|Resist(?:ance)?)\b", name, re.I):
        families.append("damage_modifier")
    if re.search(r"\b(?:Level|Speed|Haste|Bind|Attack Weight|Atk Weight)\b", name, re.I):
        families.append("combat_stat_modifier")
    if re.search(r"\b(?:Sanity|SP|Panic|Morale)\b", name, re.I):
        families.append("sanity")
    if re.search(r"\b(?:Shield|Guard|Stagger|Protection|Evade|Defense Power)\b", name, re.I):
        families.append("defense")
    if tag in {"VibrationExplosion", "Switch_Vibration", "FusionVibration", "SuperCoin", "CoverAttack", *_RELOAD_TARGETS} or _ROLE.match(text):
        families.append("combat_event_or_condition")
    if re.search(r"\b(?:affiliated with|of the faction|W Corp\. employee|Kindred|Blade Lineage allies)\b", text, re.I):
        families.append("faction_effect")
    record["families"] = families or ["unique_effect"]
    if "ammunition" in families:
        record["aliases"].extend(_AMMO_ALIASES.get(tag, ()))
        if _pool(record):
            capacity = next((int(match["amount"]) for line in lines if (match := _CAPACITY.fullmatch(line))
                             and match["bound"].lower() == "max"), None)
            unit = ("arrow" if tag == "ArrowShiFau" else "value" if tag == "BulletLament" else
                    "stack" if "stack" in record["units"] else "round")
            record["resource_profile"] = {"unit": unit, "scope": "bearer", "initial_stock": None, "current_stock": None,
                                          "capacity": 20 if tag == "BulletLament" else capacity, "carryover": "unknown",
                                          "automatic_refill": "unknown", "external_refill": "unknown"}
            record["units"] = sorted({*record["units"], unit})
            spend_clause = next((line for line in lines if _SKILL_SPEND.match(line) or line.startswith("Arrows spent")), None)
            if spend_clause and not any(rule["action"] == "spend" for rule in record["rules"]):
                record["rules"].append(_rule("spend", spend_clause, event="skill_specific", amount=None))
        else:
            record["resource_profile"] = {"stock": "not_applicable"}
        record["rules"].extend(_ammo_rules(tag, lines, text))
        if restriction := next((rule for rule in record["rules"] if rule["action"] == "restrict_external_change"), None):
            record["resource_profile"]["external_refill"] = "named_exceptions" if restriction["exceptions"] else "prohibited"
    elif "resource" in families:
        units = record["units"]
        shared = tag in {"BloodDinner", "DinnerField"}
        record["resource_profile"] = {"units": units, "scope": "shared" if shared else
                                      "bearer" if tag in {"Charge", "ThePowerOfLoveAndHate", "BlackTearsAlly"} else "unknown", "initial_stock": None,
                                      "current_stock": None, "capacity_by_unit": {
                                          limit["unit"]: limit["value"] for limit in record["limits"] if limit["kind"] == "max"
                                      }, "carryover": "reset_on_zone_change" if shared else "unknown"}
        if tag == "BloodDinner":
            record["resource_profile"]["spend_counters"] = {"period": "encounter"}
        if tag == "Charge":
            record["resource_profile"]["capacity_by_unit"]["count"] = 20
        if tag == "ThePowerOfLoveAndHate":
            record["aliases"].append("Love-Hate Count")
    elif tag in {"BloodDinner_Accumulation", "BloodDinner_Common_Accumulation"}:
        record["resource_profile"] = {"stock": "not_applicable", "measurement": "cumulative_spend"}
    record["rules"].extend(_cross_status_rules(tag, lines, text, record["source"]))
    record["rules"].extend(_general_rules(record))
    if tag in {"Switch_Vibration", "FusionVibration", "VibrationExplosion"} or any(
        rule.get("mechanic_id") or rule.get("resource_id") or rule.get("inputs") or rule.get("resources")
        for rule in record["rules"]
    ):
        record["families"].append("mechanic_interaction")
    if record["rules"]:
        record["readiness"] = "partial"
        if record["source_rule_status"] == "described":
            record["source_rule_status"] = "structured_from_text"
            record["remaining"] = ["unmodeled_clauses_and_edge_cases"]
    elif _ROLE.match(text):
        record["readiness"] = "role_only"
    else:
        record["readiness"] = "text_only" if text or record["kind"] == "combat" else "insufficient_description"


def resource_bound(text):
    if text.casefold() == "max":
        return {"operator": "eq_capacity", "amount": None}
    number = int(re.search(r"\d+", text)[0])
    operator = "ge" if text.endswith("+") else "lt" if text.casefold().startswith("less than") else "le"
    return {"operator": operator, "amount": number}


def _assess_bound(bound, amount, capacity):
    if amount is None or bound is None:
        return None
    value = bound["amount"]
    match bound["operator"]:
        case "ge":
            return amount >= value
        case "le":
            return amount <= value
        case "lt":
            return amount < value
        case "eq_capacity":
            return amount == capacity if type(capacity) is int else None


_NUMERIC_PREDICATES = {"ge": ge, "gt": gt, "le": le, "lt": lt}


def _resolved_resource_change(operand, facts):
    receipt = facts.get(operand["fact"])
    if not isinstance(receipt, dict):
        return None, None
    expected = operand["matches"]
    missing = False
    for field, value in expected.items():
        actual = receipt.get(field)
        if actual is None:
            missing = True
            continue
        candidates = value if isinstance(value, (list, tuple)) else (value,)
        if actual not in candidates:
            return False, None
    for option, field in (("owner_fact", "owner_id"), ("execution_fact", "execution_id"), ("coin_fact", "coin_index")):
        if option not in operand:
            continue
        expected_value, actual = facts.get(operand[option]), receipt.get(field)
        if expected_value is None or actual is None:
            missing = True
        elif expected_value != actual:
            return False, None
    amount, event_id = receipt.get("amount"), receipt.get("change_id")
    if missing or type(amount) is not int or amount < 0 or not isinstance(event_id, str) or not event_id:
        return None, None
    if event_id in (facts.get("handled_resource_change_ids_for_projection") or ()):
        return False, None
    return True, receipt


def project_stock_change(resource_id, profile, state, instruction, *, eligible=None):
    """Project one ordered change against a supplied stock. Pass its result state to the next event."""
    action, unit = instruction["action"], instruction["unit"]
    scope = profile.get("scope")
    if (scope not in {"shared", "bearer"} or state.get("resource_id") != resource_id
            or unit not in profile.get("units", ())):
        return None
    before, change_id = state.get("amount"), instruction.get("change_id")
    capacity = profile.get("capacity_by_unit", {}).get(unit)
    if type(before) is not int or before < 0 or (capacity is not None and before > capacity):
        return None
    if not isinstance(change_id, str) or not change_id:
        return None
    handled = state.get("handled_change_ids")
    if not isinstance(handled, (list, tuple)):
        return None
    if change_id in handled:
        return {"status": "duplicate", "state": state}
    owner = instruction.get("owner_id")
    if scope == "bearer" and (not owner or state.get("owner_id") != owner):
        return None
    mode = instruction.get("mode")
    amount = instruction.get("amount")
    if action == "consume":
        if mode == "fixed":
            amount = instruction.get("requested_amount", amount)
        elif mode == "up_to":
            amount = instruction.get("max_spend", amount)
    if (action != "consume" or mode != "all") and (type(amount) is not int or amount < 0):
        return None
    if action == "consume":
        if eligible is False:
            return {"status": "ineligible", "actual_spent": 0, "state": state}
        if eligible is not True or not owner:
            return None
        if mode not in {"fixed", "up_to", "all"}:
            return None
        if mode == "fixed" and amount > before:
            return {"status": "empty" if before == 0 else "insufficient", "requested_amount": amount,
                    "actual_spent": 0, "state": state}
        actual = before if mode == "all" else min(before, amount)
        after = before - actual
    elif action == "gain" and capacity is not None:
        actual = min(capacity - before, amount)
        after = before + actual
    elif action == "reset" and profile.get("carryover") == "reset_on_zone_change" and capacity is not None and amount <= capacity:
        actual, after = 0, amount
    else:
        return None
    next_state = {**state, "amount": after, "handled_change_ids": [*handled, change_id]}
    if action == "consume" and actual and profile.get("spend_counters"):
        individual, total = state.get("spent_by_owner"), state.get("spent_total")
        if isinstance(individual, dict):
            previous = individual.get(owner)
            next_state["spent_by_owner"] = {**individual, owner: previous + actual
                                            if type(previous) is int and previous >= 0 else None}
        by_team = state.get("spent_by_team")
        if isinstance(by_team, dict):
            team = instruction.get("owner_team_id")
            if isinstance(team, str) and team:
                previous_team = by_team.get(team)
                next_state["spent_by_team"] = {**by_team, team: previous_team + actual
                                               if type(previous_team) is int and previous_team >= 0 else None}
            else:
                next_state["spent_by_team"] = {key: None for key in by_team}
        next_state["spent_total"] = total + actual if type(total) is int and total >= 0 else None
    receipt = {"resource_id": resource_id, "unit": unit, "action": action, "amount": actual, "change_id": change_id}
    receipt.update({field: instruction[field] for field in ("owner_id", "owner_team_id", "execution_id", "coin_index", "origin")
                    if instruction.get(field) is not None})
    return {"status": "empty" if action == "consume" and not before else "applied",
            "requested_amount": None if action == "consume" and mode == "all" else amount,
            "actual_spent": actual if action == "consume" else None, "receipt": receipt, "state": next_state}


def evaluate_status_condition(condition, facts):
    """Evaluate an explicit condition tree with three-valued battle facts."""
    if "all" in condition or "any" in condition:
        conjunction = "all" in condition
        children = condition["all" if conjunction else "any"]
        decisive = not conjunction
        unknown = False
        for child in children:
            result = evaluate_status_condition(child, facts)
            if result is decisive:
                return decisive
            unknown |= result is None
        return None if unknown else conjunction
    if "not" in condition:
        result = evaluate_status_condition(condition["not"], facts)
        return None if result is None else not result
    if operand := condition.get("resolved_resource_change"):
        agrees, receipt = _resolved_resource_change(operand, facts)
        if agrees is not True:
            return agrees
        maximum = facts.get(operand["maximum_amount_fact"]) if "maximum_amount_fact" in operand else operand.get("maximum_amount", float("inf"))
        if maximum is None:
            return None
        return operand.get("minimum_amount", 1) <= receipt["amount"] <= maximum
    if operand := condition.get("source_action_outcome"):
        agrees, _ = source_action_outcome(operand, facts)
        return agrees
    if operand := condition.get("recipient_stock"):
        statuses = facts.get("status_stocks")
        stock = statuses.get(operand["id"]) if isinstance(statuses, dict) else None
        if not isinstance(stock, dict):
            present = facts.get("status_ids")
            return False if isinstance(present, (list, tuple, set, frozenset)) and operand["id"] not in present else None
        amount = stock.get(operand["axis"])
        return amount >= operand["minimum"] if type(amount) is int and amount >= 0 else None
    if operand := condition.get("recipient_hp_ratio"):
        hp, maximum = facts.get("hp"), facts.get("max_hp")
        if type(hp) is not int or type(maximum) is not int or maximum <= 0 or not 0 <= hp <= maximum:
            return None
        return _NUMERIC_PREDICATES[operand["op"]](100 * hp, operand["percent"] * maximum)
    if operand := condition.get("stock_bound"):
        stocks = facts.get("ammo_stocks")
        row = stocks.get(operand["resource_id"]) if isinstance(stocks, dict) else None
        value = row.get(operand["axis"]) if isinstance(row, dict) else None
        if type(value) is not int or value < 0:
            return None
        return operand.get("minimum", 0) <= value <= operand.get("maximum", float("inf"))
    if operand := condition.get("status_axis_sum"):
        total = _sum_status_axis(operand, facts)
        return None if total is None else total >= operand["minimum_amount"]
    if operand := condition.get("faction_count"):
        key = "encounter_other_faction_counts" if operand["exclude_bearer"] else "encounter_faction_counts"
        counts = facts.get(key)
        count = counts.get(operand["faction"]) if isinstance(counts, dict) else None
        return count >= operand["minimum"] if type(count) is int and count >= 0 else None
    if operand := condition.get("status_at_recipient"):
        statuses = (facts.get("statuses_by_recipient") or {}).get(operand["recipient"])
        if not isinstance(statuses, dict):
            return None
        status = statuses.get(operand["mechanic_id"])
        if isinstance(status, bool):
            return status if "unit" not in operand else None
        if not isinstance(status, dict):
            return None
        if "unit" not in operand:
            return status.get("present")
        amount = status.get(operand["unit"])
        if not isinstance(amount, Real) or isinstance(amount, bool):
            return None
        return operand.get("minimum", -float("inf")) <= amount <= operand.get("maximum", float("inf"))
    if operand := condition.get("difference_at_least"):
        first, second = (facts.get(name) for name in operand["facts"])
        if not all(isinstance(value, Real) and not isinstance(value, bool) for value in (first, second)):
            return None
        return first - second >= operand["amount"]
    if match := condition.get("mechanic_action"):
        rows = facts.get(match["fact"])
        if rows is None:
            return None
        unknown = False
        for row in rows:
            mechanic, action = row.get("mechanic_id"), row.get("action")
            if (mechanic is not None and mechanic not in match["mechanic_ids"]
                    or action is not None and action not in match["actions"]):
                continue
            axes = match.get("axes")
            if mechanic is not None and action is not None and (axes is None or row.get("unit") in axes):
                return True
            unknown |= (axes is None or row.get("unit") in axes or row.get("unit") is None)
        return None if unknown else False
    actual = facts.get(condition["fact"])
    if actual is None:
        return None
    expected = condition["value"]
    operation = condition.get("op", "eq")
    if operation in {"same_as", "ge_fact", "gt_fact", "le_fact", "lt_fact"}:
        other = facts.get(expected)
        if other is None:
            return None
        if operation == "same_as":
            return actual == other
        if not all(isinstance(value, Real) and not isinstance(value, bool) for value in (actual, other)):
            return None
        return _NUMERIC_PREDICATES[operation.removesuffix("_fact")](actual, other)
    if operation == "eq":
        if isinstance(actual, bool) != isinstance(expected, bool):
            return None
        return actual == expected
    if operation == "in":
        return actual in expected
    if operation == "contains":
        return expected in actual if isinstance(actual, (list, tuple, set, frozenset)) else None
    if operation in _NUMERIC_PREDICATES and isinstance(actual, Real) and not isinstance(actual, bool):
        return _NUMERIC_PREDICATES[operation](actual, expected)
    return None


def source_action_outcome(operand, facts):
    """Validate a scoped receipt for one prior action, including an explicit failure."""
    outcomes = facts.get("source_action_outcomes")
    receipt = outcomes.get(operand["effect_id"]) if isinstance(outcomes, dict) else None
    if not isinstance(receipt, dict):
        return None, None
    for field in ("execution_id", "owner_id", "resolution_id"):
        expected, actual = facts.get(f"source_action_{field}"), receipt.get(field)
        if expected is None or actual is None:
            return None, None
        if expected != actual:
            return False, None
    if type(receipt.get("executed")) is not bool:
        return None, None
    return receipt["executed"], receipt


def project_dependent_operation(rule, facts):
    if rule["operation"] == "sum_spend":
        total = _distinct_source_spend(rule, facts)
        return {"state": "unknown" if total is None else "met" if total else "not_met",
                "projected_value": None if total is None else min(rule["maximum"], total)}
    state = evaluate_status_condition(rule["condition_tree"], facts)
    result = {"state": {True: "met", False: "not_met", None: "unknown"}[state], "projected_value": None}
    if state is True and rule["operation"] == "repeat":
        capacity = facts.get("source_action_remaining_activations") or {}
        remaining = [capacity.get(item["effect_id"]) for item in rule.get("inherited_limits", ())]
        if any(type(value) is not int or value < 0 for value in remaining):
            return {**result, "state": "unknown"}
        repetitions = min([rule["additional_repeats"], *remaining])
        return {**result, "state": "met" if repetitions else "not_met", "projected_value": repetitions}
    if state is not True or rule["operation"] != "scale_amount":
        return result
    _, receipt = source_action_outcome({"effect_id": rule["source_effect_ids"][0]}, facts)
    if (receipt and (not rule.get("amount_stage") or receipt.get("amount_stage") == rule["amount_stage"])
            and type(receipt.get("amount")) is int and receipt["amount"] >= 0 and receipt.get("unit") == rule["unit"]):
        numerator, denominator = rule["factor"]
        result["projected_value"] = receipt["amount"] * numerator // denominator
    return result


def _distinct_source_spend(rule, facts):
    """Sum distinct, actually paid changes for a single recipient and documented period."""
    scope = facts.get("source_spend_scope")
    owner = facts.get("unit_id")
    if not isinstance(scope, dict) or owner is None or scope.get("owner_id") != owner or scope.get("period") != rule["period"]:
        return None
    period = scope.get("period_id")
    if period is None or scope.get("complete") is not True or not isinstance(scope.get("changes"), list):
        return None
    totals = {}
    for row in scope["changes"]:
        if not isinstance(row, dict) or any(key not in row for key in ("owner_id", "period_id", "resource_id", "unit", "action", "skill_kind")):
            return None
        key = row["resource_id"], row["unit"]
        if row["owner_id"] != owner or row["period_id"] != period or row["action"] != "consume" or row["skill_kind"] != rule["skill_kind"]:
            continue
        if list(key) not in rule["accepted_stocks"]:
            continue
        change, amount = row.get("change_id"), row.get("amount")
        if not isinstance(change, str) or not change or type(amount) is not int or amount < 0:
            return None
        value = (*key, amount)
        if change in totals and totals[change] != value:
            return None
        totals[change] = value
    return sum(amount for _, _, amount in totals.values())


def source_condition_operands(tree, *, include_negated=False, path=()):
    """Expose status operands with their Boolean branch context."""
    for key in ("all", "any"):
        if key in tree:
            for index, child in enumerate(tree[key]):
                yield from source_condition_operands(child, include_negated=include_negated, path=(*path, (key, index)))
            return
    if "not" in tree:
        if include_negated:
            yield from source_condition_operands(tree["not"], include_negated=True, path=(*path, ("not", 0)))
        return
    if operand := tree.get("status_at_recipient"):
        yield {**operand, "logic_path": [{"operator": operator, "branch": index} for operator, index in path]}
    if action := tree.get("mechanic_action"):
        for mechanic_id in action["mechanic_ids"]:
            yield {"mechanic_id": mechanic_id, "source_action": action,
                   "logic_path": [{"operator": operator, "branch": index} for operator, index in path]}


_ALLY_RANK = re.compile(
    r"\b(?:(?P<count>\d+) (?P<other>other )?all(?:y|ies)|(?:the|its) ally) "
    r"(?:with|that ha(?:s|ve)) the (?P<direction>lowest|highest|least|most|fastest|slowest|earliest|lattermost)"
    r" (?P<metric>current HP percentage|HP percentage|current HP|max HP|HP|SP|Speed|Deployment order|Poise Potency|Poise Count|Charge Count|Bleed Potency)\b",
    re.I,
)
_RECIPIENT_AXES = {"poise potency": ("status:Breath", "potency"), "poise count": ("status:Breath", "count"),
                   "bleed potency": ("status:Laceration", "potency"),
                   "charge count": ("status:Charge", "count")}
_RECIPIENT_METRICS = {"hp percentage": "hp_ratio", "current hp percentage": "hp_ratio", "current hp": "hp",
                      "max hp": "max_hp", "deployment order": "deployment_order"}
_MULTI_ALLY = re.compile(
    r"this unit, 1 other ally with the earliest Deployment Order \(prioritizes Charge (?:IDs|Identit(?:y|ies))\s*\), "
    r"and 1 ally with the lowest current HP percentage",
    re.I,
)
_BEARER_AND_OTHERS = re.compile(r"\b(?:this unit|self) and\s*$", re.I)
_FACTION_ALLIES = re.compile(r'(all|[1-9]\d*) (other )?"([^"\n]+)" allied Identit(?:y|ies)', re.I)
_FILTERED_RANK = re.compile(r'(?P<rank>.+?) and (?P<bound>less than|at least) (?P<percent>\d+)% of Max HP', re.I)
_LOW_POISE = re.compile(r'(?P<count>\d+) (?P<other>other )?(?:(?P<faction>"[^"]+"|Blade Lineage) )?all(?:y|ies) '
                        r'that (?:either )?ha(?:s|ve) no Poise or ha(?:s|ve) the least Poise (?P<axis>Potency|Count)', re.I)
_CHARGE_RANK = re.compile(r'(?:the )?Charge[- ]possessing (?P<rank>ally .+)', re.I)


def source_ally_selection(source_text):
    """Interpret explicit whole or combined ally selections from a source clause."""
    text = source_text.strip()
    if (match := _FILTERED_RANK.fullmatch(text)) and (rank := source_ally_selection(match["rank"])) and (
        rank.get("source_fragment") == match["rank"] and "priorities" in rank
    ):
        gate = {"recipient_hp_ratio": {"op": "lt" if match["bound"].casefold() == "less than" else "ge",
                                        "percent": int(match["percent"])}}
        return restrict_recipient_selection(rank, gate, text)
    if match := _LOW_POISE.fullmatch(text):
        selection = {"scope": "ally", "bearer": "exclude" if match["other"] else "include", "limit": int(match["count"]),
                     "priorities": [{"predicate": {"fact": "status_ids", "op": "contains", "value": "status:Breath"}, "direction": "asc"},
                                    {"status_axis": {"id": "status:Breath", "axis": match["axis"].casefold()}, "direction": "asc"}],
                     "source_fragment": text}
        return restrict_recipient_selection(selection, {"fact": "factions", "op": "contains", "value": match["faction"].strip('"')}, text) if match["faction"] else selection
    if (match := _CHARGE_RANK.fullmatch(text)) and (rank := source_ally_selection("the " + match["rank"])) and (
        rank.get("source_fragment") == "the " + match["rank"]
    ):
        return restrict_recipient_selection(rank, {"recipient_stock": {"id": "status:Charge", "axis": "count", "minimum": 1}}, text)
    if faction := _FACTION_ALLIES.fullmatch(source_text.strip()):
        cap, other, name = faction.groups()
        return {"scope": "ally", "bearer": "exclude" if other else "include", "source_fragment": faction[0],
                "limit": None if cap.casefold() == "all" else int(cap),
                "eligibility": {"fact": "factions", "op": "contains", "value": name}}
    bearer = {"scope": "ally", "bearer": "only"}
    if match := _MULTI_ALLY.search(source_text):
        charge_role = {"fact": "mechanic_roles", "op": "contains", "value": "status:PersonalityCharge"}
        return {"include_selections": [bearer,
                {"scope": "ally", "bearer": "exclude", "limit": 1, "priorities": [
                    {"predicate": charge_role, "direction": "desc"}, {"field": "deployment_order", "direction": "asc"},
                ]},
                {"scope": "ally", "bearer": "include", "limit": 1, "priorities": [{"field": "hp_ratio", "direction": "asc"}]}],
                "source_fragment": match[0], "coincident_application_count": None}
    matches = list(_ALLY_RANK.finditer(source_text))
    if len(matches) != 1:
        return None
    match = matches[0]
    before, after = source_text[:match.start()], source_text[match.end():]
    if re.search(r"\b(?:or|excluding|except)\s*$", before, re.I) or re.match(
        r"\s+(?:and|or|among|that|who|except|excluding|without|below|above|under|at|percentage)\b", after, re.I
    ):
        return None
    metric = match["metric"].lower()
    direction = "asc" if match["direction"].lower() in {"lowest", "least", "slowest", "earliest"} else "desc"
    if operand := _RECIPIENT_AXES.get(metric):
        priority = {"status_axis": {"id": operand[0], "axis": operand[1]}, "direction": direction}
    else:
        priority = {"field": _RECIPIENT_METRICS.get(metric, metric), "direction": direction}
    allies = {"scope": "ally", "bearer": "exclude" if match["other"] else "include",
              "limit": int(match["count"] or 1), "priorities": [priority], "source_fragment": match[0]}
    if own := _BEARER_AND_OTHERS.search(before):
        return {"include_selections": [bearer, allies],
                "source_fragment": source_text[own.start():match.end()], "coincident_application_count": None}
    return allies


def restrict_recipient_selection(selection, predicate, source):
    eligibility = {"all": [selection["eligibility"], predicate]} if "eligibility" in selection else predicate
    return {**selection, "eligibility": eligibility, "source_fragment": source}


def _recipient_rank(priority, unit):
    if priority.get("when"):
        eligible = evaluate_status_condition(priority["when"], unit)
        if eligible is not True:
            return 0 if eligible is False else None
    if predicate := priority.get("predicate"):
        value = evaluate_status_condition(predicate, unit)
    elif operand := priority.get("status_axis"):
        stock = (unit.get("status_stocks") or {}).get(operand["id"]) or {}
        value = stock.get(operand["axis"])
        if value is None and unit.get("status_ids") is not None and operand["id"] not in unit["status_ids"]:
            value = 0
    elif priority["field"] == "hp_ratio":
        hp, maximum = unit.get("hp"), unit.get("max_hp")
        value = Fraction(hp, maximum) if type(hp) is int and type(maximum) is int and maximum > 0 else None
    else:
        value = unit.get(priority["field"])
    if isinstance(value, Real) and value == value and value not in (float("inf"), -float("inf")):
        return value if priority["direction"] == "asc" else -value
    return None


def _rank_recipient_pool(pool, priorities, limit):
    if limit >= len(pool):
        return pool, pool
    if not priorities:
        return [], pool
    by_rank = {}
    for unit in pool:
        rank = _recipient_rank(priorities[0], unit)
        if rank is None:
            return [], pool
        by_rank.setdefault(rank, []).append(unit)
    selected = []
    for rank in sorted(by_rank):
        group = by_rank[rank]
        remaining = limit - len(selected)
        if len(group) > remaining:
            certain, possible = _rank_recipient_pool(group, priorities[1:], remaining)
            return [*selected, *certain], [*selected, *possible]
        selected.extend(group)
        if len(selected) == limit:
            break
    return selected, selected


def _recipient_outcome(selector, state, result):
    """Test a recipient's action after selection, preserving the original ranking."""
    condition = selector.get("outcome_condition")
    if not condition or result["candidate_ids"] is None:
        return result
    units = {row["unit_id"]: row for row in state.get("recipient_pool", ())}
    decisions = {unit_id: evaluate_status_condition(condition, units[unit_id]) for unit_id in result["candidate_ids"]}
    possible = [unit_id for unit_id in result["candidate_ids"] if decisions[unit_id] is not False]
    certain = [unit_id for unit_id in result["selected_ids"] if decisions[unit_id] is True]
    return {"status": "resolved" if certain == possible else "conditional",
            "selected_ids": certain, "candidate_ids": possible}


def project_recipient_selection(selector, state):
    """Resolve eligible recipients from supplied battle facts without breaking ties or sampling."""
    if branches := selector.get("include_selections"):
        projected = [project_recipient_selection(branch, state) for branch in branches]
        certain = list(dict.fromkeys(unit for result in projected for unit in result["selected_ids"]))
        known_pool = all(result["candidate_ids"] is not None for result in projected)
        possible = list(dict.fromkeys(unit for result in projected for unit in result["candidate_ids"])) if known_pool else None
        status = "unknown" if not known_pool and not certain else "resolved" if possible is not None and len(certain) == len(possible) else "conditional"
        return _recipient_outcome(selector, state, {"status": status, "selected_ids": certain, "candidate_ids": possible})
    limit = selector.get("limit")
    if axis := selector.get("limit_from"):
        limit = state.get(axis)
        if type(limit) is not int or limit < 0:
            return {"status": "unknown", "selected_ids": [], "candidate_ids": None}
        if scale := selector.get("limit_formula"):
            limit = max(0, scale["base"] + limit // scale["group_size"])
            if scale.get("maximum") is not None:
                limit = min(scale["maximum"], limit)
    if limit == 0:
        return {"status": "resolved", "selected_ids": [], "candidate_ids": []}
    pool = state.get("recipient_pool")
    bearer = state.get("bearer_id")
    excluded = state.get(selector["exclude_fact"]) if "exclude_fact" in selector else None
    if pool is None or (selector["bearer"] != "include" and bearer is None) or ("exclude_fact" in selector and excluded is None):
        return {"status": "unknown", "selected_ids": [], "candidate_ids": None}
    unique = {}
    for unit in pool:
        identifier = unit["unit_id"]
        if identifier in unique and unique[identifier] != unit:
            return {"status": "unknown", "selected_ids": [], "candidate_ids": None}
        unique[identifier] = unit
    eligible, uncertain = [], []
    chosen = state.get("chosen_recipient_id") if selector.get("manual") else None
    for unit in unique.values():
        identifier = unit["unit_id"]
        is_bearer = identifier == bearer
        if identifier == excluded or (selector["bearer"] == "exclude" and is_bearer):
            continue
        if selector["bearer"] == "only" and not is_bearer:
            continue
        role = unit.get("battle_role")
        roles = selector.get("battle_roles", ("active",))
        if role is not None and role not in roles:
            continue
        scope = selector["scope"]
        relation = unit.get("relation")
        if scope != "field" and relation != scope and not (scope == "ally" and is_bearer):
            if relation is not None:
                continue
            role = None
        permitted = evaluate_status_condition(selector["eligibility"], unit) if "eligibility" in selector else True
        if chosen is not None and identifier != chosen:
            continue
        if permitted is not False:
            (eligible if role in roles and permitted is True else uncertain).append(unit)
    if selector.get("manual") and chosen is None:
        certain, possible = [], [*eligible, *uncertain]
    elif limit is None or len(eligible) + len(uncertain) <= limit:
        certain, possible = eligible, [*eligible, *uncertain]
    elif uncertain or selector.get("random") or selector.get("manual"):
        certain, possible = [], [*eligible, *uncertain]
    else:
        certain, possible = _rank_recipient_pool(eligible, selector.get("priorities", ()), limit)
    status = "ineligible" if chosen is not None and not possible else "resolved" if len(certain) == len(possible) else "conditional"
    return _recipient_outcome(selector, state, {
        "status": status, "selected_ids": [unit["unit_id"] for unit in certain],
        "candidate_ids": [unit["unit_id"] for unit in possible],
    })


def _sum_status_axis(operand, state):
    stocks = state.get(operand["fact"])
    if not isinstance(stocks, dict):
        return None
    amounts = [stock.get(operand["axis"]) if isinstance(stock, dict) else None
               for key, stock in stocks.items() if key in operand["mechanic_ids"]]
    if any(type(amount) is not int or amount < 0 for amount in amounts):
        return None
    return sum(amounts)


def _reload_projection(spec, state, *, amount=None):
    """Describe a reset/refill or capped top-up of the explicitly selected Ammo axes."""
    stocks = state.get("ammo_stocks")
    if not isinstance(stocks, dict):
        return None
    axes = spec.get("axes")
    if axes is None:
        owned = state.get("owned_ammo_ids")
        compatible = state.get("full_reload_compatible_ids", ())
        if not isinstance(owned, (list, tuple)) or not isinstance(compatible, (list, tuple, set)) or any(
            key not in spec["eligible_ids"] or (key != "status:Bullet" and key not in compatible) for key in owned
        ):
            return None
        axes = [(key, *spec["eligible_ids"][key]) for key in dict.fromkeys(owned)]
    changes = []
    for key, axis, capacity in axes:
        row = stocks.get(key)
        if not isinstance(row, dict):
            return None
        current = row.get(axis)
        if capacity is None and not spec.get("split"):
            capacity = row.get("capacity")
        if type(current) is not int or current < 0:
            return None
        if not spec.get("split") and (type(capacity) is not int or current > capacity):
            return None
        if amount is None:
            changes.append({"resource_id": key, "unit": axis, "stock_before": current, "reset_to": 0,
                            "refill_amount": capacity, "stock_after": capacity, "net_change": None if capacity is None else capacity - current})
        else:
            restored = min(amount, capacity - current)
            changes.append({"resource_id": key, "unit": axis, "stock_before": current, "reset_to": None,
                            "refill_amount": restored, "stock_after": current + restored, "net_change": restored})
    total = sum(row["stock_before"] for row in changes)
    outcome = {"changes": changes, "total_before": total}
    if cost_capacity := spec.get("cost_capacity"):
        if total > (spec.get("shared_capacity") or cost_capacity):
            return None
        outcome["sp_cost"] = (cost_capacity - total) // 2
    elif "sp_cost" in spec:
        outcome["sp_cost"] = spec["sp_cost"]
    if spec.get("split"):
        capacity = spec["shared_capacity"]
        minimum = spec["minimum_each"]
        resolved = state.get("resolved_reload_split")
        if resolved is not None:
            if not isinstance(resolved, dict):
                return None
            amounts = [resolved.get(row["unit"]) for row in changes]
            if any(type(value) is not int or value < minimum for value in amounts) or sum(amounts) != capacity:
                return None
            for row, value in zip(changes, amounts, strict=True):
                row.update(refill_amount=value, stock_after=value, net_change=value - row["stock_before"])
        sp = state.get("sp_for_reload_distribution")
        living = None if type(sp) is not int else 30 if sp >= 0 else 70
        outcome.update(shared_capacity=capacity, minimum_each=minimum, range_each=[minimum, capacity - minimum],
                       raw_probability_percent={"potency": living, "count": None if living is None else 100 - living})
    return outcome


def _status_operation(operation, state):
    """Resolve the requested operation without mutating combat state."""
    result = {key: value for key, value in operation.items()
              if key in {"action", "unit", "parameter", "recipient", "mechanic_id", "resource_id", "affinity", "duration",
                         "at", "after", "period", "selector", "delivery_scope", "granted_by", "corresponding_skill",
                         "skill_slot", "skill_kind", "changes_upcoming_skills", "unopposed", "empowered", "limit", "limit_period",
                         "allowed_categories", "excludes", "keeps_skill_effects", "grants_sin", "preserves_upcoming_skills", "output_axes",
                         "count_decrement", "amount_basis", "duration_unit", "damage_source", "status_family",
                         "skill_flags", "conversion_stock", "activation_window", "effect_scope", "amount_range",
                         "requires_same_target", "requires_additional_application", "choice_options", "random", "destination_label",
                         "previous_stage", "output_stage", "stage_limits", "threshold", "new_state", "stock_capacity",
                         "credit_scope", "protection_scope", "successors", "probability_unit", "probability_percent",
                         "protected_identity", "protected_unit_fact", "copied_skill", "selection_scope", "resource_requirements",
                         "damage_layer", "damage_type", "counts_as_death", "coins_per_count", "prevents_stagger",
                         "minimum_remaining_hp"}}
    if selector := operation.get("recipient_selection"):
        result["recipient_selection"] = project_recipient_selection(selector, state)
    amount = operation.get("amount")
    if operation.get("coin_power_override"):
        from src.mechanics.combat_rules import effective_coin_power

        amount = effective_coin_power(state.get("signed_power"), cracked=state.get("cracked"),
                                      paralyzed=state.get("paralyzed"))
        if amount is None:
            return None
    if reload_spec := operation.get("reload_spec"):
        outcome = _reload_projection(reload_spec, state, amount=amount)
        if outcome is None:
            return None
        result["reload"] = outcome
    axis = operation.get("based_on")
    observed = operation.get("based_on_resolved_change")
    combined = operation.get("based_on_resolved_changes")
    total = operation.get("based_on_status_axis_sum")
    difference = operation.get("based_on_difference")
    parts = operation.get("based_on_sum")
    if axis or observed or combined or total or difference or parts:
        if observed or combined:
            changes = [_resolved_resource_change(operand, state) for operand in (combined or (observed,))]
            if any(agrees is not True for agrees, _ in changes):
                return None
            ids = [receipt["change_id"] for _, receipt in changes]
            if len(set(ids)) != len(ids):
                return None
            amount = sum(receipt["amount"] for _, receipt in changes)
            if combined:
                result["resolved_change_ids"] = ids
            else:
                result["resolved_change_id"] = ids[0]
        elif total:
            amount = _sum_status_axis(total, state)
        elif difference:
            minuend, subtrahend = (state.get(fact) for fact in difference)
            if not all(isinstance(value, Real) and not isinstance(value, bool) for value in (minuend, subtrahend)):
                return None
            amount = minuend - subtrahend
        elif parts:
            amount = 0
            for part in parts:
                value = state.get(part["fact"])
                if not isinstance(value, Real) or isinstance(value, bool) or value < 0:
                    return None
                amount += Fraction(str(value)) * part.get("multiplier", 1) / part.get("divisor", 1)
        else:
            amount = state.get(axis)
        if amount is None:
            return None
        if axis in {"stack", "count", "potency"} and (type(amount) is not int or amount < 0):
            return None
        if expression := operation.get("arithmetic"):
            if "max_input" in expression and amount > expression["max_input"]:
                return None
            multiplier = expression.get("multiplier", 1)
            if scale := expression.get("multiplier_formula"):
                operand = scale.get("sum_status_axis")
                value = _sum_status_axis(operand, state) if operand else state.get(scale["based_on"])
                if type(value) is not int or value < 0:
                    return None
                multiplier = value * scale["multiplier"] + scale.get("offset", 0)
                if "maximum" in scale:
                    multiplier = min(multiplier, scale["maximum"])
            amount = amount * multiplier + expression.get("offset", 0)
            if divisor := expression.get("floor_divisor"):
                amount //= divisor
            elif divisor := expression.get("ceiling_divisor"):
                amount = -(-amount // divisor)
            elif divisor := expression.get("exact_group_size"):
                if amount % divisor:
                    return None
                amount //= divisor
            elif divisor := expression.get("divisor"):
                amount = Fraction(amount) / divisor
            amount *= expression.get("group_amount", 1)
        if "minimum_amount" in operation:
            amount = max(operation["minimum_amount"], amount)
        if "maximum_amount" in operation:
            amount = min(operation["maximum_amount"], amount)
        if divisor := operation.get("post_cap_divisor"):
            amount = Fraction(amount) / divisor
    if cap := operation.get("remaining_cap"):
        used = state.get(cap["used_fact"])
        maximum = state.get(cap["maximum_fact"]) if "maximum_fact" in cap else cap["maximum"]
        if not all(isinstance(value, Real) and not isinstance(value, bool) and value >= 0 for value in (used, maximum)):
            return None
        amount = min(amount, max(0, maximum - used))
    if "amount_floor" in operation:
        amount = max(amount, operation["amount_floor"])
    if operation.get("direction") == "decrease":
        amount = -amount
    if floor := operation.get("hp_floor"):
        hp = state.get("current_hp")
        if (type(hp) is not int or hp < floor or type(amount) is not int or amount < 0
                or type(state.get("max_hp")) is not int or hp > state["max_hp"]):
            return None
        result["requested_hp"] = amount
        amount = min(hp - floor, amount)
        result.update({"hp_after": hp - amount, "prevents_stagger": True})
        if origin := operation.get("activation_receipt_origin"):
            keys = ("bearer_id", "skill_execution_id", "coin_index", "hp_activation_change_id")
            if all(state.get(key) is not None for key in keys):
                owner, execution, coin, change = (state[key] for key in keys)
                result["activation_receipt"] = {"action": "activate", "resource_id": operation["mechanic_id"], "unit": "hp",
                                                "amount": amount, "owner_id": owner, "execution_id": execution,
                                                "coin_index": coin, "change_id": change, "origin": origin}
    if spec := operation.get("stock_change"):
        stocks = state.get("shared_stocks")
        stock = stocks.get(operation["mechanic_id"]) if isinstance(stocks, dict) else None
        if stock is None and spec.get("required"):
            return None
        if stock is not None:
            change = project_stock_change(operation["mechanic_id"], spec["profile"], stock, {
                "action": spec["action"], "unit": operation["unit"], "amount": amount, "origin": spec["origin"],
                "change_id": state.get(spec["event_fact"]),
            })
            if change is None:
                return None
            result["stock_projection"] = change
    if fact := operation.get("divisor_fact"):
        divisor = state.get(fact)
        if type(divisor) is not int or divisor <= 0:
            return None
        amount = amount // divisor if operation.get("amount_basis") == "floor_quotient" else Fraction(amount) / divisor
        if "minimum_amount" in operation:
            amount = max(operation["minimum_amount"], amount)
    if preserve := operation.get("preserve"):
        if any(state.get(axis) is None for axis in preserve):
            return None
        result["preserved"] = {axis: state[axis] for axis in preserve}
    if inputs := operation.get("variant_inputs"):
        variants = {key: state.get(key) for key in inputs}
        if any(not isinstance(value, str) or not value for value in variants.values()):
            return None
        result["variants"] = variants
    if choice_fact := operation.get("choice_fact"):
        choice = state.get(choice_fact)
        if choice is None:
            result["selected_option"] = None
        elif choice in operation["choice_options"]:
            result["selected_option"] = choice
        else:
            return None
    if split_fact := operation.get("status_split_fact"):
        split = state.get(split_fact)
        axes = operation["output_axes"]
        if split is not None and (not isinstance(split, dict) or set(split) != set(axes)
                                  or any(type(value) is not int or value < 0 for value in split.values())
                                  or sum(split.values()) != amount):
            return None
        result["resolved_split"] = split
    if operation.get("selector") == "lowest_rank_base_skill":
        slots = state.get("eligible_base_skill_slots")
        result["candidate_slot_ids"] = None
        result["selected_slot_id"] = None
        if slots is not None:
            if not isinstance(slots, (list, tuple)) or any(
                not isinstance(slot, dict) or not isinstance(slot.get("slot_id"), str)
                or type(slot.get("rank")) is not int or slot["rank"] < 1 for slot in slots
            ) or len({slot["slot_id"] for slot in slots}) != len(slots):
                return None
            minimum = min((slot["rank"] for slot in slots), default=None)
            candidates = [slot["slot_id"] for slot in slots if slot["rank"] == minimum]
            result["candidate_slot_ids"] = candidates
            if len(candidates) == 1:
                result["selected_slot_id"] = candidates[0]
    if "output_id" in operation:
        result["output_id"] = operation["output_id"]
    if "maximum" in operation:
        result["maximum"] = operation["maximum"]
    if fact := operation.get("lowest_stock_fact"):
        stock = state.get(fact)
        if not isinstance(stock, dict) or not stock or any(type(value) is not int or value < 0 for value in stock.values()):
            result["resource_options"] = None
        else:
            minimum = min(stock.values())
            result["resource_options"] = sorted(key for key, value in stock.items() if value == minimum)
    if operation.get("account_count"):
        count = state.get(operation.get("count_axis", "count"))
        result["remaining_count"] = count - 1 if type(count) is int and count > 0 else None
    result["amount"] = amount
    return result


def project_status_rule(rule, *, event, state, skill=None):
    """Project one supported status rule against supplied facts, without applying it."""
    if rule.get("implementation") != "src.mechanics.resource_rules.project_status_rule" or event is None:
        return None
    if event != rule["event"]:
        return {"status": "inactive"}
    if rule.get("condition_tree"):
        eligible = evaluate_status_condition(rule["condition_tree"], state)
        if eligible is False:
            return {"status": "inactive"}
        if eligible is None:
            return None
    if rule.get("account_count") and state.get("count") is not None:
        count = state["count"]
        if type(count) is not int or count < 0:
            return None
        if count == 0:
            return {"status": "inactive"}
    for name, expected in rule.get("requires", {}).items():
        if state.get(name) is None:
            return None
        if state[name] != expected:
            return {"status": "inactive"}
    if any(state.get(name) in excluded for name, excluded in rule.get("excluded_state", {}).items()):
        return {"status": "inactive"}
    if rule.get("distinct_variants") and state.get("current_variant") == state.get("incoming_variant") is not None:
        return {"status": "inactive"}
    for name, bound in rule.get("bounds", {}).items():
        if state.get(name) is None:
            return None
        if not _assess_bound(bound, state[name], None):
            return {"status": "inactive"}
    selector = rule.get("skill_filter", {})
    axis = selector.get("axis")
    if axis:
        actual = (skill or {}).get(axis)
        if actual is None:
            return None
        if actual != selector["value"]:
            return {"status": "inactive"}
    if (operation := _status_operation(rule, state)) is None:
        return None
    if rule["action"] == "partial_refill_policy_unknown":
        return {"status": "unknown", "reason": "partial_payment_policy"}
    if operation.get("stock_projection", {}).get("status") == "duplicate":
        return {"status": "inactive", "reason": "already_projected"}
    result = {"status": "applicable", "action": rule["action"], "amount": operation["amount"], "unit": rule.get("unit"),
            "parameter": rule.get("parameter"), "recipient": rule.get("recipient"),
            "mechanic_id": rule.get("mechanic_id"), "then": rule.get("then"), "duration": rule.get("duration"),
            "affinity": rule.get("affinity")}
    if steps := rule.get("operations"):
        projected = []
        conditional_steps = any(step.get("condition_tree") for step in steps)
        for index, step in enumerate(steps):
            if gate := step.get("condition_tree"):
                eligible = evaluate_status_condition(gate, state)
                if eligible is False:
                    continue
                if eligible is None:
                    result.setdefault("pending_operation_indices", []).append(index)
                    continue
            operation_result = _status_operation(step, state)
            if operation_result is None:
                return None
            if conditional_steps:
                operation_result["operation_index"] = index
            projected.append(operation_result)
        result["operations"] = projected
    result.update({key: value for key, value in operation.items() if key not in result})
    return result


def project_sin_gate(mode, *, affinity, minimum, stock=None, selected_skills=None):
    """Check one Sin gate at its explicit time; actual activation has more conditions."""
    from itertools import groupby
    from src.recommender.sin_resource_estimator import SINS
    from src.recommender.support_activation import evaluate_support_activation

    if affinity not in SINS or type(minimum) is not int or minimum < 1:
        return None
    if mode == "owned":
        if stock is None or affinity not in stock:
            return None
        result = evaluate_support_activation([{"sin": affinity, "amount": minimum}], "owned", "single", stock)
        return {"active": True, "inactive": False}.get(result["status"])
    if selected_skills is None or any(sin not in SINS for sin in selected_skills):
        return None
    if mode == "resonance":
        return selected_skills.count(affinity) >= minimum
    if mode == "absolute_resonance":
        return any(sin == affinity and sum(1 for _ in run) >= minimum for sin, run in groupby(selected_skills))
    return None


def assess_resource_instruction(instruction, stock, *, missing_rule=None, event=None, buff_presence=None, capacity=None, facts=None):
    """Evaluate only one explicit instruction against one canonical pool."""
    resources = instruction.get("resources", ())
    key = instruction.get("resource_id") or (resources[0] if len(resources) == 1 else None)
    if key is None:
        return {"resource_id": None, "resource_ids": list(resources), "current_stock": None, "available": "unknown",
                "actual_spent": None, "outcome": "unknown"}
    amount = stock.get(key)
    if amount is not None and (type(amount) is not int or amount < 0):
        raise ValueError("Resource stock must be a non-negative integer or unknown")
    result = {"resource_id": key, "current_stock": amount, "available": "unknown",
              "actual_spent": None, "outcome": "unknown"}
    facts = facts or {}
    if form := instruction.get("required_form"):
        active_form = facts.get("active_skill_form")
        if active_form != form:
            if active_form is not None:
                result["available"] = "requirement_not_met"
            return result
    condition = instruction.get("condition_type")
    if condition in {"resource_stock_requirement", "resource_reload"}:
        if "presence_required" in instruction:
            presence = (buff_presence or {}).get(key)
            met = presence is instruction["presence_required"] if type(presence) is bool else None
        else:
            met = _assess_bound(instruction.get("stock_bound"), amount, capacity)
        if met is not None:
            result["available"] = "requirement_met" if met else "requirement_not_met"
        if met and condition == "resource_stock_requirement":
            result["outcome"] = instruction["outcome"]
        elif met and type(instruction.get("target_stock")) is int:
            result["projected_stock"] = instruction["target_stock"]
        return result
    if amount is None:
        return result
    if requirement := instruction.get("requirement"):
        met = _assess_bound(requirement.get("stock_bound"), stock.get(requirement["resource_id"]), capacity)
        if met is not True:
            if met is False:
                result["available"] = "requirement_not_met"
            return result
    mode = instruction.get("mode")
    if mode == "fixed":
        result["available"] = "sufficient" if amount >= instruction["requested_amount"] else "insufficient"
    elif mode in {"up_to", "all"}:
        result["available"] = "positive" if amount else "empty"
        result["available_upper_bound"] = min(amount, instruction["max_spend"]) if mode == "up_to" else amount
    source_slug = instruction.get("source_entity_slug")
    same_source = missing_rule and source_slug and missing_rule.get("source_entity_slug") == source_slug
    if amount == 0 and same_source and key in missing_rule.get("resources", ()) and (
        missing_rule.get("scope") == instruction.get("scope") or
        missing_rule.get("scope") == "subsequent_coins" and instruction.get("scope") == "coin"
        and event == missing_rule.get("event") and facts.get("pool_exhaustion_confirmed") is True
    ):
        result["outcome"] = missing_rule["outcome"]
    elif result["available"] in {"insufficient", "empty"}:
        result["outcome_reason"] = "unresolved_component_shortage_policy"
    return result
