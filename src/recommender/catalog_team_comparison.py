"""Compare observed effect dependencies in the same deployment and loadout."""

import json

from src.recommender.support_activation import evaluate_support_activation
from src.recommender.team_sin_profile import sinner_name_key


def _changes(first, second):
    return {"gained": {key: second[key] for key in sorted(second.keys() - first.keys())},
            "lost": {key: first[key] for key in sorted(first.keys() - second.keys())},
            "changed": {key: {"before": first[key], "after": second[key]}
                        for key in sorted(first.keys() & second.keys()) if first[key] != second[key]}}


def compare_team_mechanics(first, second):
    """Compare two structured team_mechanics blocks, including uncertainty and evidence coverage."""
    if (first["schema_version"] != second["schema_version"]
            or first["component_manifest_sha256"] != second["component_manifest_sha256"]):
        raise ValueError("Team mechanics comparison requires the same schema and component run")
    if first["context_sha256"] != second["context_sha256"]:
        raise ValueError("Team mechanics comparison requires the same battle context")
    if any(result["structure"]["ego_equipment_status"] == "invalid" for result in (first, second)):
        raise ValueError("Team mechanics comparison requires compatible E.G.O equipment")
    return {key: _changes(first[key], second[key]) for key in (
        "effects", "skills", "event_projections", "ego_budget", "equipped_ego_requirements", "coverage",
    )}


def _usable(row):
    return (row["activation"] != "ineligible" and row["passive_activation"] != "inactive"
            and row["definition_match_status"] != "definition_conflict" and row["trigger"] and row["recipient"] != "unknown"
            and row["target_standard_verified"] and bool(row["source"]["source_snapshot_sha256"]))


def _dependency_operands(row):
    for key in ("scaling_operands", "source_application_dependencies"):
        for item in row.get(key, ()):
            operand = item.get("operand", item)
            unit = operand.get("unit")
            if not unit and len(axes := ((operand.get("source_action") or {}).get("axes") or ())) == 1:
                unit = axes[0]
            if unit:
                yield unit, item.get("requires_same_target", operand.get("recipient") == "target"), item["partners"]
    for item in row.get("definition_dependencies", ()):
        yield item["requirement"]["unit"], item["requires_same_target"], [
            {**item["supplier"], "effect_id": item["source_effect_id"], "via_definition": True},
        ]
    if row["operation"] == "prevent_count_loss":
        yield "count", True, row["partners"]
    for condition in row["conditions"]:
        if condition["condition_type"] == "target_status_at_least" and condition.get("unit") and row["requires_same_target"]:
            yield condition["unit"], True, row["partners"]


def team_capabilities(team):
    """Group compatible producer/consumer paths by meaning rather than by their multiplicity."""
    rows = team["effects"]
    capabilities = {}
    for effect_id, consumer in rows.items():
        if not _usable(consumer):
            continue
        for unit, same_target, partners in _dependency_operands(consumer):
            for partner in partners:
                supplier = rows.get(partner.get("effect_id"))
                if (not supplier or not _usable(supplier) or supplier["identity_id"] == consumer["identity_id"]
                        or supplier["operation"] not in {"gain", "apply"}):
                    continue
                quantity = supplier["values"].get(unit)
                if not partner.get("via_definition") and (quantity is None or quantity <= 0):
                    continue
                if same_target and supplier["recipient"] not in {"enemy", "target", "main_target"}:
                    continue
                if not same_target and supplier["recipient"] not in {"ally", "all_allies"}:
                    continue
                mechanic = consumer["mechanic_id"] or supplier["mechanic_id"]
                if not mechanic:
                    continue
                scale = next((item for item in consumer["conditions"] if item["condition_type"] in {
                    "parameter_scaling", "status_sum_scaling", "fixed_power_modifier",
                }), {})
                output = scale.get("output_unit") or tuple(sorted(consumer["values"])) or consumer["operation"]
                key = (mechanic, unit, consumer["operation"], str(output), same_target,
                       supplier["source"]["source_entity_type"], consumer["source"]["source_entity_type"])
                strength = "verified_source" if supplier["mechanics_verified"] and consumer["mechanics_verified"] else "source_candidate"
                witness = {
                    "mechanic_id": mechanic, "unit": unit, "consequence": consumer["operation"], "output": output,
                    "requires_same_target": same_target, "evidence": strength, "activation": "unknown",
                    "supplier": {"effect_id": partner["effect_id"], **_effect_witness(supplier)},
                    "consumer": {"effect_id": effect_id, **_effect_witness(consumer)},
                }
                if key not in capabilities or (strength == "verified_source" and capabilities[key]["evidence"] != strength):
                    capabilities[key] = witness
    return capabilities


def _effect_witness(row):
    return {key: row[key] for key in ("identity_id", "role", "source", "mechanic_id", "operation", "trigger",
                                     "recipient", "values", "conditions", "passive_activation")}


def _verified(effect):
    return (effect["mechanics_verified"] and effect["target_standard_verified"]
            and effect["source_snapshot_sha256"] and effect["source_url"])


def _verified_threshold_link(consumer, supplier, threshold, interaction):
    target, source = consumer["effect"], supplier["effect"]
    unit = threshold.get("unit")
    return (
        unit in {"count", "potency"} and type(threshold.get("amount")) is int and threshold["amount"] > 0
        and threshold.get("mechanic") == target["mechanic"] == source["mechanic"]
        and interaction["requires_same_target"] and interaction["activation"] == "unknown"
        and _verified(target) and _verified(source)
        and consumer["identity"]["role"] == supplier["identity"]["role"] == "active"
        and consumer["identity"]["id_code"] != supplier["identity"]["id_code"]
        and target["source_entity_type"] == source["source_entity_type"] == "identity_skill"
        and target["source_group"] == source["source_group"] == "skills"
        and target["effect_type"] == "conditional_benefit" and target["recipient"] == "self"
        and target["conditions_status"] == "verified" and target["conditions"] == [threshold]
        and target["trigger"] == "on_use" and target["recipient_selector"] is None
        and source["effect_type"] == "apply" and source["recipient"] in {"enemy", "target"}
        and source["conditions_status"] == "unconditional_verified" and not source["conditions"]
        and source["trigger"] in {"on_use", "on_hit"} and source["recipient_selector"] is None
        and source[f"{unit}_delta"] is not None and source[f"{unit}_delta"] > 0
    )


def _clause(row):
    effect = row["effect"]
    return {"identity_id": row["identity"]["id_code"], "role": row["identity"]["role"],
            "sinner": row["identity"]["sinner"],
            **{key: effect[key] for key in (
                "effect_id", "source_component_key", "source_entity_type", "source_url", "source_text",
                "source_snapshot_sha256", "effect_type", "mechanic", "trigger", "recipient", "recipient_selector",
                "conditions", "conditions_status", "count_delta", "potency_delta", "other_value", "other_value_unit",
                "source_clause_index", "mechanics_verified", "target_standard_verified",
            )}}


def _observed(report):
    rows = report["comparison_status_evidence"]["effects"]
    by_id = {(row["identity"]["id_code"], row["effect"]["effect_id"]): row for row in rows}
    facts = {}
    for key, row in by_id.items():
        effect, link = row["effect"], row["interaction"]
        known = effect["trigger"] and effect["recipient"] != "unknown"
        facts[key] = {**_clause(row), "status": "candidate" if known else "unknown", "activation": "unknown"}
        threshold = next((condition for condition in effect["conditions"]
                          if condition["condition_type"] == "target_status_at_least"), None)
        operands = link.get("scaling_operands", [])
        if not operands and (threshold or effect["effect_type"] in {
            "prevent_count_loss", "amplify_application", "conditional_benefit", "consume",
        }):
            operands = [{"operand": threshold, "partners": link["partners"],
                         "requires_same_target": link["requires_same_target"]}]
        for index, dependency in enumerate(operands):
            for partner in dependency["partners"] + dependency.get("recipient_selection_pending", []):
                source_key = partner["identity_id"], partner["effect_id"]
                source = by_id[source_key]
                confirmed = threshold and not link.get("scaling_operands") and _verified_threshold_link(
                    row, source, threshold, link,
                )
                facts[(*key, index, *source_key)] = {
                    **_clause(row), "supplier": _clause(source), "operand": dependency["operand"],
                    "requires_same_target": dependency["requires_same_target"], "activation": "unknown",
                    "status": "confirmed" if confirmed else "unknown" if partner.get("eligibility") == "unknown"
                    else "candidate",
                }
    return {_capability_key(fact): fact for fact in facts.values()}


def _capability_key(fact):
    fields = {key: value for key, value in fact.items()
              if key not in {"identity_id", "effect_id", "source_url", "source_snapshot_sha256", "supplier"}}
    fields["sinner"] = sinner_name_key(fact["sinner"])
    if fact["source_entity_type"].startswith("identity_"):
        fields["source_component_key"] = fact["source_component_key"].partition(":")[2]
    if "supplier" in fact:
        fields["supplier"] = _capability_key(fact["supplier"])
    return json.dumps(fields, sort_keys=True, ensure_ascii=False)


def _resources(report, stock):
    support = []
    for row in report["support_passives"]:
        if row["role"] != "support":
            continue
        requirement = row["verified_requirement"]
        gate = row["resource_activation"]
        if requirement and requirement["sin"] in stock:
            gate = evaluate_support_activation([requirement], requirement["activation_type"], "single", stock)
        support.append({**row, "resource_activation": gate})

    ego = []
    for equipment, entry in zip(report["ego"]["equipment"]["assignments"], report["ego"]["resource_coverage"], strict=True):
        resources = entry["report"]
        slug = resources["ego"]["slug"]
        verified = report["ego"]["threadspin_evidence"][slug]["verified_iv_fields"]
        cost = {key.split(".", 1)[1]: value for key, value in verified.items()
                if key.startswith("resource_cost.") and type(value) is int and value > 0}
        deficits = {sin: amount - stock[sin.title()] for sin, amount in cost.items()
                    if sin.title() in stock and stock[sin.title()] < amount}
        ego.append({"ego_id": slug, "equipment_status": equipment["status"], "owner": equipment["assigned_sinner"],
                    "slot": equipment["slot"], "candidate_cost": resources["ego"]["resource_cost"],
                    "verified_threadspin_iv_cost_fields": cost, "known_stock_deficits": deficits,
                    "verified_threadspin_iv_effect_fields": {key: value for key, value in verified.items()
                                                            if ".effects." in key},
                    "candidate_affinity_coverage": resources["required_sin_coverage"],
                    "verified_affinity_coverage": resources["verified_affinity_for_displayed_cost"],
                    "payment_status": "insufficient" if deficits else resources["resource_payment"]["status"],
                    "actual_use": resources["actual_use"]["status"]})
    return {"owned_stock": stock or None, "support_passives": support, "ego": ego}


def _loses_required_affinity(first, second):
    after = {row["ego_id"]: row for row in second["ego"]}
    return any(
        coverage == "present" and (after[row["ego_id"]][field] or {}).get(sin) != "present"
        for row in first["ego"] for field in ("verified_affinity_coverage", "candidate_affinity_coverage")
        for sin, coverage in (row[field] or {}).items()
    )


def _spends(fact):
    return (fact["effect_type"] == "consume" or fact["other_value_unit"] == "loss"
            or any(condition["condition_type"] == "resource_spend" for condition in fact["conditions"]))


def compare_dependencies(first, second, *, shared_context, poise_diff, identities, stock):
    """A strict gain in verified dependencies permits only a scoped local preference."""
    a, b = _observed(first), _observed(second)
    lost = [fact for key, fact in a.items() if key not in b]
    gained = [fact for key, fact in b.items() if key not in a]
    resources = [_resources(report, stock or {}) for report in (first, second)]
    missing = [identity["id_code"] for report, identity in zip((first, second), identities, strict=True)
               if not report["evidence"]["identities"][identity["source_slug"]]["source_snapshot"]]
    poise = poise_diff["potential_links"]
    reasons = []
    preference = None
    if not shared_context:
        reasons.append("equipment_context_unresolved_or_different")
    if missing:
        reasons.append("replacement_snapshot_unavailable")
    if not any(fact["status"] == "confirmed" for fact in lost + gained):
        reasons.append("no_distinct_verified_dependency")

    for side, losses, gains, index, poise_losses in (
        ("first", gained, lost, 1, poise["added"]), ("second", lost, gained, 0, poise["removed"]),
    ):
        if not any(fact["status"] == "confirmed" for fact in gains):
            continue
        if losses or poise_losses or (shared_context and _loses_required_affinity(resources[index], resources[1 - index])):
            reasons.append(f"{side}_loses_observed_capabilities")
        elif any(map(_spends, gains)):
            reasons.append(f"{side}_introduces_resource_tradeoff")
        elif not reasons:
            preference = side

    return {"status": "local_preference" if preference else "insufficient_evidence", "preferred": preference,
            "scope": "verified_same_target_status_threshold_dependencies",
            "gained": gained, "lost": lost,
            "retained_confirmed": [fact for key, fact in a.items() if fact["status"] == "confirmed" and key in b],
            "poise_potential_links": {"gained": poise["added"], "lost": poise["removed"]},
            "reasons": reasons or ["additional_verified_dependency_with_observed_capabilities_retained"],
            "resources": {"first": resources[0], "second": resources[1]}, "missing_identity_snapshots": missing}
