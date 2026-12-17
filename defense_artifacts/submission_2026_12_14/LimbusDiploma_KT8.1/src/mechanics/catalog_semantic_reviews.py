"""Apply source-pinned interpretations to the existing component effect contract."""

import hashlib
from dataclasses import replace

from src.mechanics.catalog_components import RESIDUAL_ACTION_REASONS, normalized, refine_component_effect
from src.mechanics.effect_contract import MechanicEffect


def _action_signature(row):
    return (row.mechanic, row.effect_type, row.recipient, row.trigger, row.potency_delta,
            row.count_delta, row.other_value, row.other_value_unit,
            [item for item in row.conditions if item["condition_type"] == "damage_scope"],
            [item["condition_tree"] for item in row.conditions if item["condition_type"] == "source_condition_tree"])


def _branch_choice(row):
    return next((item["choice"] for item in row.conditions if item["condition_type"] == "exclusive_branch"), None)


def index_reviews(records):
    indexed = {}
    for record in records:
        key, _, ordinal = record["fragment_id"].rpartition("#")
        if not key or not ordinal.isdecimal() or record["fragment_id"] in indexed.setdefault(key, {}):
            raise ValueError(f"Invalid or duplicate semantic fragment: {record['fragment_id']}")
        indexed[key][record["fragment_id"]] = record
    return indexed


def reuse_exact_reviews(reviews, components):
    """Reuse an explicitly reviewed, standalone source instruction in the same component group."""
    parts = {component["source_component_key"]: component for component in components}
    reusable = {}
    for component_key, reviewed in reviews.items():
        for key, record in reviewed.items():
            if not record.get("repeat_exact"):
                continue
            component = parts[component_key]
            source = next(part for part in component["fragments"] if part["fragment_id"] == key)
            match = (component["kind"], component["group"], source["scope"], source["source_text"])
            if (record.get("remaining") or record.get("context_for") or record.get("duplicate_effects") or not record["actions"]
                    or any(action.get("refines") or action.get("branch") for action in record["actions"])):
                raise ValueError(f"Context-dependent semantic review cannot be reused: {key}")
            if match in reusable and reusable[match]["actions"] != record["actions"]:
                raise ValueError(f"Conflicting exact semantic templates: {key}")
            reusable[match] = record
    for component_key, component in parts.items():
        for part in component["fragments"]:
            if (part.get("effect_ids") or part.get("context_for_effect_ids")
                    or part.get("unresolved_reason") not in RESIDUAL_ACTION_REASONS):
                continue
            key = part["fragment_id"]
            rule = reusable.get((component["kind"], component["group"], part["scope"], part["source_text"]))
            if rule and key not in reviews.get(component_key, {}):
                reviews.setdefault(component_key, {})[key] = {
                    **rule, "fragment_id": key, "snapshot_sha256": component["source_snapshot_sha256"],
                    "reused_review_id": rule["fragment_id"],
                }


def apply_reviews(component, prior, reviews, dictionary):
    effects = {effect.effect_id: effect for effect in prior}
    parts = component["fragments"]
    fragments = {part["fragment_id"]: part for part in parts}
    previous = {part["fragment_id"]: header for header, part in zip(parts, parts[1:])}
    refined_ids = set()
    if reviews.keys() - fragments.keys():
        raise ValueError(f"Semantic fragment missing: {sorted(reviews.keys() - fragments.keys())}")
    for key, review in reviews.items():
        fragment = fragments[key]
        if (fragment["source_text"] != review["source_text"]
                or component["source_snapshot_sha256"] != review["snapshot_sha256"]):
            raise ValueError(f"Semantic source changed: {key}")
        actions = review.get("actions", [])
        links = review.get("context_for", [])
        duplicates = review.get("duplicate_effects", {})
        if not actions and not links:
            raise ValueError(f"Empty semantic review: {key}")
        for action in actions:
            original = action.get("refines")
            split_header = None
            if original:
                if original in refined_ids or original not in effects or effects[original].mechanics_verified:
                    raise ValueError(f"Cannot refine {original} at {key}")
                if original not in fragment.get("effect_ids", ()):
                    header = previous.get(key)
                    if (not header or key not in reviews.get(header["fragment_id"], {}).get("context_for", ())
                            or (header["scope"], header["coin_index"]) != (fragment["scope"], fragment["coin_index"])
                            or normalized(effects[original].source_text) != normalized(
                                f"{header['source_text']} {fragment['source_text']}"
                            ) or any(original in other.get("effect_ids", ()) for other in fragments.values())):
                        raise ValueError(f"Cannot refine {original} at {key}")
                    fragment.setdefault("effect_ids", []).append(original)
                    split_header = header
                refined_ids.add(original)
            effect_id = original or "catalog-semantic-" + hashlib.sha256(
                f"{key}\0{action['id']}".encode()).hexdigest()[:20]
            if not original and effect_id in effects:
                raise ValueError(f"Duplicate semantic action: {effect_id}")
            clarification = {"condition_type": "source_action_span", "fragment_id": key,
                             "scope": fragment["scope"], "coin_index": fragment["coin_index"],
                             "source_text": fragment["source_text"]}
            if original and effects[original].source_text != fragment["source_text"]:
                clarification["prior_source_text"] = effects[original].source_text
            inherited = effects[original].conditions if split_header else ()
            conditions = [*inherited, *action.get("conditions", ()), clarification]
            if tree := action.get("gate"):
                conditions.append({"condition_type": "source_condition_tree", "condition_tree": tree,
                                   "fragment_ids": [split_header["fragment_id"], key] if split_header else [key],
                                   "source_text": effects[original].source_text if split_header else fragment["source_text"]})
            if branch := action.get("branch"):
                if not tree:
                    raise ValueError(f"Exclusive action needs a gate: {effect_id}")
                conditions.append({"condition_type": "exclusive_branch",
                                   "group_id": f"{component['source_component_key']}:{branch[0]}", "choice": branch[1]})
            values = {name: action[name] for name in ("potency_delta", "count_delta", "other_value", "other_value_unit")
                      if name in action}
            effect = MechanicEffect(
                effect_id, component["source_component_key"], component["source_entity_type"], fragment["source_text"],
                mechanic=action["mechanic"], effect_type=action["effect_type"], recipient=action["recipient"],
                trigger=action["trigger"], recipient_selector=action.get("recipient_selector"),
                source_group=component["group"], source_url=component["source_url"],
                source_snapshot_sha256=component["source_snapshot_sha256"],
                source_clause_index=effects[original].source_clause_index if original else fragment.get("marker_index"),
                conditions=conditions, conditions_status="parsed_candidate",
                semantic_review_status="exact_source_reuse" if review.get("reused_review_id") else "source_interpreted",
                ambiguity_notes=review.get("remaining"),
                **values,
            )
            # Inherit the component provenance and passive/coin context. Authored values
            # take precedence over extraction from the flattened fragment.
            effect = refine_component_effect(effect, component, fragment, dictionary, {})
            effect = replace(effect, **values, recipient=action["recipient"])
            for identifier in fragment.get("effect_ids", ()):
                if (identifier == original or duplicates.get(identifier) == effect_id
                        or _action_signature(effects[identifier]) != _action_signature(effect)):
                    continue
                other = effects[identifier]
                if _branch_choice(effect) is None or _branch_choice(effect) == _branch_choice(other):
                    raise ValueError(f"Duplicate action at {key}: {identifier} and {effect_id}")
            effects[effect_id] = effect
            if not original:
                fragment.setdefault("effect_ids", []).append(effect_id)
        for duplicate, canonical in duplicates.items():
            if (duplicate == canonical or canonical in duplicates
                    or {duplicate, canonical} - set(fragment.get("effect_ids", ()))
                    or effects[duplicate].mechanics_verified or effects[canonical].effect_type == "unknown"):
                raise ValueError(f"Invalid duplicate effect at {key}: {duplicate}")
            row = effects[duplicate]
            effects[duplicate] = replace(row, conditions=[*row.conditions, {
                "condition_type": "source_duplicate_effect", "canonical_effect_id": canonical, "fragment_id": key,
            }])
        if remaining := review.get("remaining"):
            fragment["unparsed_source_clauses"] = [remaining]
        else:
            for field in ("unparsed_source_clauses", "partial_rule_coverage", "unresolved_exclusive_replacement"):
                fragment.pop(field, None)
        fragment["semantic_review"] = {"method": "pinned_component_interpretation",
                                       "remaining": remaining, "cause": review.get("cause"),
                                       **({"template_fragment_id": review["reused_review_id"]} if review.get("reused_review_id") else {})}
    for key, review in reviews.items():
        if links := review.get("context_for"):
            linked = [effect_id for frag_id in links for effect_id in fragments[frag_id].get("effect_ids", ())
                      if effects[effect_id].effect_type != "unknown" and not any(
                          rule["condition_type"] == "source_duplicate_effect" for rule in effects[effect_id].conditions)]
            if not linked:
                raise ValueError(f"Semantic context has no typed action: {key}")
            fragments[key]["context_for_effect_ids"] = list(dict.fromkeys(linked))
    target_rules = [item for effect in effects.values() for item in effect.conditions
                    if effect.trigger == "skill_target_selection" and item["condition_type"] == "skill_target_selection"]
    if target_rules:
        # The Indiscriminate flag describes eligible relations. A source-stated
        # ranking on the same skill determines the actual selection method.
        component["target_selection"] = target_rules
        for identifier, effect in effects.items():
            conditions = [item for item in effect.conditions if item != {"condition_type": "random_target"}]
            if conditions != effect.conditions:
                if effect.mechanics_verified:
                    raise ValueError(f"Source targeting conflicts with a verified effect at {identifier}")
                effects[identifier] = replace(effect, conditions=conditions)
    return list(effects.values())
