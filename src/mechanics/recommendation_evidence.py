"""Project source clauses into attributable team compatibility evidence."""

from collections import defaultdict
from dataclasses import replace
import hashlib
from itertools import pairwise
import re

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.resource_rules import (
    FORM_RESOURCE_IDS, project_dependent_operation, project_recipient_selection, source_ally_selection, source_condition_operands,
)
from src.mechanics.skill_execution import EXECUTION_MENTION, execution_instruction
from src.mechanics.scaling_effect_candidates import (
    _HEADER, passive_ammunition_rules, resource_instructions, resource_references, scaling_effects,
)
from src.mechanics.skill_effect_candidates import (
    CORE_STATUSES, FIXED_EFFECT_PREFIX, MARKER, TRIGGERS, fixed_status_effects, quantified_status_effects, skill_effects,
)


_RECIPIENT_EVIDENCE_PREFIX = "recipient-selection-"
_PINNED_RECIPIENT_EVIDENCE_PREFIX = "recipient-selection-component-"
CATALOG_EFFECT_PREFIXES = ("quantified-status-", "scaling-status-", FIXED_EFFECT_PREFIX, _PINNED_RECIPIENT_EVIDENCE_PREFIX)


_STATUSES = "|".join(CORE_STATUSES)
_LOCK = re.compile(
    rf"\bthe (?P<target>main target|target)(?: for this skill)? "
    rf"(?:does not|cannot|will not) lose (?P<status>{_STATUSES}) Count "
    r"(?P<duration>for this turn|until turn end)\b", re.I,
)
_AMPLIFY = re.compile(
    rf"\bthis unit['’]s leftmost skill on the dashboard inflicts "
    rf"(?P<factor>double|triple) the (?P<status>{_STATUSES}) (?P<unit>Potency|Count)"
    r"\s*\(once per turn\)", re.I,
)
_ON_INFLICT = re.compile(
    rf"\bwhen inflicting (?P<status>{_STATUSES})\b(?P<condition>[^,]{{0,180}}),"
    r"\s*inflict (?:\+?\d+) (?P<debuff>Defense Level Down|Offense Level Down|Fragile)\b", re.I,
)
_SCALE = re.compile(
    rf"\b(?:(?:Coin|Clash|Final|Base) Power \+\d+ for every \d+ (?P<threshold>{_STATUSES}) on target"
    rf"|(?:deal|inflict) [^.!]{{0,100}}?\bdamage [^.!]{{0,35}}?(?P<potency>{_STATUSES}) Potency on target)\b", re.I,
)
_CRIT = re.compile(r"\b(?:deal\s+)?\+?\d+%\s+damage on critical hit", re.I)
_CONSUME = re.compile(rf"^\s*(?:consume|lose|spend)\s+(\d+)\s+({_STATUSES})(?:\s+(Count|Potency))?\b", re.I)
_HEAL = re.compile(r"\b(?:heal|restore)\b[^.!]{0,150}?\b(SP|HP)\b", re.I)
_PROTECT = re.compile(r"\b(?:gain|grant|apply|give)\s+\+?\d+\s+(Protection|Defense Level Up|HP Shield)\b", re.I)
_CLEANSE = re.compile(r"\bremove\b[^.!]{0,45}?\bnegative (?:status )?effects?\b", re.I)
_BOOST = re.compile(
    r"\b(?:gain|grant|apply|give|and)\s+\+?\d+\s+"
    r"((?:(?:Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy|Slash|Pierce|Blunt|Attack|Clash|Offense|Defense) )?"
    r"(?:Power Up|DMG Up|Damage Up|Level Up)|Haste)\b", re.I,
)
_RESOURCE = re.compile(r"\b(gain|generate|restore|lose|consume)\b[^.!]{0,100}?\b(E\.G\.O\.? Resources?|SP)\b", re.I)


def _segments(text):
    markers = list(MARKER.finditer(text))
    if not markers:
        yield 0, None, text, text
        return
    if prefix := text[:markers[0].start()].strip():
        yield 0, None, prefix, prefix
    for index, marker in enumerate(markers, 1):
        end = markers[index].start() if index < len(markers) else len(text)
        clause = text[marker.end():end].strip()
        yield index, TRIGGERS.get(marker[1]), clause, f"{marker[0]} {clause}"


def _recipient(text):
    if re.search(r"\ball allies\b", text, re.I):
        return "all_allies"
    if re.search(r"\ball(?:y|ies)\b", text, re.I):
        return "ally"
    if re.search(r"\b(?:on self|this unit|^gain\b|^lose\b|^consume\b)\b", text, re.I):
        return "self"
    return "unknown"


def _extra_actions(body):
    """Recognize explicit relations and utility without filling unstated amounts."""
    if match := _LOCK.search(body):
        yield {"mechanic": match["status"].title(), "effect_type": "prevent_count_loss", "recipient": "target",
               "recipient_selector": match["target"].replace(" ", "_").lower(), "other_value_unit": "count",
               "conditions": [{"condition_type": "duration", "source_text": match["duration"]}]}
    if match := _AMPLIFY.search(body):
        yield {"mechanic": match["status"].title(), "effect_type": "amplify_application", "recipient": "target",
               "other_value": {"double": 2, "triple": 3}[match["factor"].lower()],
               "other_value_unit": f'{match["unit"].lower()}_multiplier',
               "conditions": [{"condition_type": "owner_leftmost_skill_application"},
                              {"condition_type": "activation_limit", "count": 1, "period": "turn"}]}
    if match := _ON_INFLICT.search(body):
        yield {"mechanic": match["status"].title(), "effect_type": "conditional_benefit", "recipient": "enemy",
               "other_value_unit": match["debuff"].title(),
               "conditions": [{"condition_type": "owner_status_application", "mechanic": match["status"].title(),
                               "source_text": match.group(0)}]}
    if match := _SCALE.search(body):
        status = (match["threshold"] or match["potency"]).title()
        yield {"mechanic": status, "effect_type": "conditional_benefit", "recipient": "self",
               "other_value_unit": "power" if match["threshold"] else "damage",
               "conditions": [{"condition_type": "target_status_present", "mechanic": status,
                               "unit": "potency" if match["potency"] else None}]}
    if _CRIT.search(body):
        yield {"mechanic": "Critical Hit", "effect_type": "modify_damage", "recipient": "self",
               "conditions": [{"condition_type": "critical_hit"}]}
    if match := _CONSUME.search(body):
        yield {"mechanic": match[2].title(), "effect_type": "consume", "recipient": _recipient(body),
               "other_value": int(match[1]), "other_value_unit": match[3].lower() if match[3] else None}
    if match := _HEAL.search(body):
        yield {"mechanic": match[1].upper(), "effect_type": "heal", "recipient": _recipient(body)}
    if match := _PROTECT.search(body):
        yield {"mechanic": match[1].title(), "effect_type": "protect", "recipient": _recipient(body)}
    if _CLEANSE.search(body):
        yield {"mechanic": "Remove Negative Effects", "effect_type": "protect", "recipient": _recipient(body)}
    for match in _BOOST.finditer(body):
        yield {"mechanic": match[1].title(), "effect_type": "modify_power", "recipient": _recipient(body)}
    if match := _RESOURCE.search(body):
        yield {"mechanic": "SP" if match[2].upper() == "SP" else "Sin Resource",
               "effect_type": "resource_change", "recipient": _recipient(body),
               "other_value_unit": "loss" if match[1].lower() in {"lose", "consume"} else "gain"}


def _passive_gate(item, text):
    role = item.get("type")
    if role not in {"combat", "support"}:
        return [{"condition_type": "ego_passive_active"}]
    from src.recommender.support_team_evidence import observe_passive_requirement

    result = [{"condition_type": "identity_passive_active", "passive_role": role}]
    if requirement := observe_passive_requirement(role.title(), item.get("name"), text):
        result.append({"condition_type": "sin_requirement", **requirement})
    return result


def _scaling_passive_context(item, text):
    gate = _passive_gate(item, text)
    role, name = item.get("type"), item.get("name")
    if role not in {"combat", "support"} or not name:
        return gate, text
    header = f"{role} {name} "
    if not text.casefold().startswith(header.casefold()):
        return gate, text
    remainder = text[len(header):]
    resource = next((entry for entry in gate if entry["condition_type"] == "sin_requirement"), None)
    if resource:
        sin, count = re.escape(resource["sin"]), resource["amount"]
        label = (rf"Own\s+{count}\+\s+{sin}\s+sin resources" if resource["activation_type"] == "owned"
                 else rf"{count}-skill\s+{sin}\s+(?:Absolute\s+)?Resonance")
        prefix = re.escape(resource["source_text"])
        header = re.match(rf"^{prefix}\s*,\s*{label}\s+", remainder, re.I)
        if header:
            remainder = remainder[header.end():]
    return gate, remainder


def component_effects(slug, snapshot, components, *, group, entity_type, text_key, named_statuses=(),
                      include_quantified_status=False, include_scaling=False, resource_units=None,
                      include_fixed_semantics=False, include_recipient_selections=False):
    proxies = {**snapshot, "skills": [{"effects_text": item.get(text_key)} for item in components]}
    effects = skill_effects(slug, proxies, named_statuses, source_group=group, entity_type=entity_type)
    for index, item in enumerate(components):
        text = item.get(text_key) or ""
        key = f"{slug}:{group}:{index}"
        for clause_index, trigger, body, original in _segments(text):
            for variant, attrs in enumerate(_extra_actions(body)):
                conditions = attrs.pop("conditions", [])
                effects.append(MechanicEffect(
                    effect_id=f"mechanic:{key}:{clause_index}:{variant}", source_component_key=key,
                    source_entity_type=entity_type, source_group=group, source_clause_index=clause_index,
                    source_text=original, source_url=snapshot.get("source_url"), trigger=trigger,
                    source_snapshot_sha256=(snapshot.get("source_snapshot") or {}).get("sha256"),
                    source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                    conditions=conditions, conditions_status="parsed_candidate" if conditions else "unparsed",
                    **attrs,
                ))
    if include_quantified_status:
        effects.extend(quantified_status_effects(
            slug, snapshot, components, group=group, entity_type=entity_type, text_key=text_key,
            baseline=effects, passive_gate=_passive_gate,
        ))
    if include_scaling:
        effects.extend(scaling_effects(
            slug, snapshot, components, group=group, entity_type=entity_type, text_key=text_key,
            segments=_segments, passive_context=_scaling_passive_context, named_statuses=named_statuses,
            resource_units=resource_units,
        ))
    if include_fixed_semantics:
        effects = fixed_status_effects(
            slug, snapshot, components, group=group, entity_type=entity_type, text_key=text_key, segments=_segments,
            passive_context=_scaling_passive_context, skill_header=_HEADER, named_statuses=named_statuses,
            resource_units=resource_units or {}, baseline=effects,
        )
    if include_recipient_selections:
        effects.extend(_component_recipient_effects(slug, snapshot, components, group, entity_type, text_key))
    return effects


def _component_recipient_effects(slug, snapshot, components, group, entity_type, text_key):
    digest = (snapshot.get("source_snapshot") or {}).get("sha256")
    if not digest:
        return
    for index, item in enumerate(components):
        text = item.get(text_key) or ""
        passive = group in {"passives", "passive"}
        gates, body = _scaling_passive_context(item, text) if passive else ([], text)
        key = f"{slug}:{group}:{index}"
        for ordinal, trigger, _, clause in _segments(body):
            selection = source_ally_selection(clause)
            if not selection:
                continue
            stable = hashlib.sha256(f"{key}\0{ordinal}\0{clause}".encode()).hexdigest()[:20]
            yield MechanicEffect(effect_id=f"{_RECIPIENT_EVIDENCE_PREFIX}{stable}", source_component_key=key,
                                 source_entity_type=entity_type, source_group=group, source_clause_index=ordinal,
                                 source_text=clause, source_url=snapshot.get("source_url"), source_snapshot_sha256=digest,
                                 source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                                 trigger=trigger, recipient="ally", conditions_status="parsed_candidate",
                                 conditions=[*gates, {"condition_type": "recipient_selection", "selection": selection}])


def ego_effects(record, review, named_statuses=(), *, include_quantified_status=False, include_scaling=False,
                resource_units=None, include_fixed_semantics=False, include_recipient_selections=False):
    snapshot = {**record, "source_snapshot": {"sha256": record.get("source_html_sha256")}}
    results = []
    for group in ("awakening", "corrosion", "alternative_skills", "passive"):
        components = record.get(group) or []
        if isinstance(components, dict):
            components = [components]
        extracted = component_effects(
            record["source_slug"], snapshot, components, group=group, text_key="description_raw",
            entity_type="ego_passive" if group == "passive" else "ego_skill", named_statuses=named_statuses,
            include_quantified_status=include_quantified_status, include_scaling=include_scaling,
            resource_units=resource_units, include_fixed_semantics=include_fixed_semantics,
            include_recipient_selections=include_recipient_selections,
        )
        for effect in extracted:
            index = int(effect.source_component_key.rsplit(":", 1)[-1])
            component = components[index]
            text = component.get("description_raw") or ""
            conditions = list(effect.conditions)
            if re.search(r"\[Indiscriminate\]|targets randomly", text, re.I) and {"condition_type": "random_target"} not in conditions:
                conditions.append({"condition_type": "random_target"})
            if group == "passive" and {"condition_type": "ego_passive_active"} not in conditions:
                conditions.append({"condition_type": "ego_passive_active"})
            checks = [item for item in review.get("clauses", []) if item["component"] == group
                      and item["effect_type"] == effect.effect_type and item["mechanic"] == effect.mechanic
                      and item["excerpt"] in effect.source_text]
            evidence = next(iter(checks), {})
            confirmed = evidence.get("status") == "confirmed" and not effect.effect_id.startswith(CATALOG_EFFECT_PREFIXES)
            effect = replace(effect, conditions=conditions,
                             conditions_status="parsed_candidate" if conditions else "unparsed",
                             mechanics_verified=confirmed, semantic_review_status="verified" if confirmed else "pending",
                             target_standard_verified=confirmed and evidence.get("threadspin") == 4)
            results.append({"effect": effect, "component_name": component.get("name"),
                            "corroboration": evidence or None})
    return results


def identity_effects(roster, snapshots, named_statuses=(), *, include_quantified_status=False,
                     include_scaling=False, resource_units=None, support_slugs=(), include_fixed_semantics=False,
                     include_recipient_selections=False):
    observations = []
    for identity in roster:
        slug = identity["source_slug"]
        snapshot = snapshots[slug]
        support = slug in support_slugs
        for group, source_type, text_key in (
            ("skills", "identity_skill", "effects_text"),
            ("defense_skills", "identity_defense_skill", "text"),
            *((("alternative_skills", "identity_skill", "effects_text"),) if include_scaling else ()),
            ("passives", "identity_passive", "text"),
        ):
            if support and group != "passives":
                continue
            components = snapshot.get(group) or []
            for effect in component_effects(slug, snapshot, components, group=group, entity_type=source_type,
                                            text_key=text_key, named_statuses=named_statuses,
                                            include_quantified_status=include_quantified_status,
                                            include_scaling=include_scaling, resource_units=resource_units,
                                            include_fixed_semantics=include_fixed_semantics,
                                            include_recipient_selections=include_recipient_selections):
                index = int(effect.source_component_key.rsplit(":", 1)[-1])
                if group == "passives" and components[index].get("type") != ("support" if support else "combat"):
                    continue
                observations.append({"identity": identity, "effect": effect, "component_name": components[index]["name"]})
    return observations


def _supply_unit(effect):
    if effect.count_delta is not None:
        return "count"
    if effect.potency_delta is not None:
        return "potency"
    if effect.other_value_unit == "stack":
        return "stack"
    if effect.other_value_unit == "value" and any(rule.get("basis") == "glossary_resource_rule" for rule in effect.conditions):
        return "value"
    if effect.other_value_unit in {"count", "potency"} and any(
        rule.get("output_unit") == effect.other_value_unit and rule["condition_type"] in {"parameter_scaling", "status_sum_scaling"}
        for rule in effect.conditions
    ):
        return effect.other_value_unit
    return None


def _partner(observation):
    identity = observation["identity"]
    effect = observation["effect"]
    partner = {"identity_id": identity["id_code"], "identity_name": identity["name"],
               "source_component_key": effect.source_component_key, "component_name": observation["component_name"],
               "source_url": effect.source_url, "source_text": effect.source_text,
               "status": "confirmed" if effect.mechanics_verified else "candidate"}
    if "passive_activation" in observation:
        partner.update(passive_activation=observation["passive_activation"], trigger=effect.trigger, conditions=effect.conditions)
    return partner


def _matches_mechanic(name, consumer, supplier, dictionary):
    if dictionary:
        return dictionary.compatible(name, consumer, supplier)
    return supplier.mechanic == name


def _can_supply(observation):
    if observation.get("passive_activation") == "inactive":
        return False
    if observation.get("source_condition_status") == "not_met":
        return False
    if observation.get("dependent_condition_status", "met") != "met" or observation.get("skill_form_status", "available") != "available":
        return False
    if "branch_condition_status" in observation:
        return observation["branch_condition_status"] == "met"
    exclusive = any(item["condition_type"] == "exclusive_branch" for item in observation["effect"].conditions)
    return not exclusive


def _source_application_dependencies(effect, owner, observations, dictionary, actor_projections):
    dependencies = []
    for condition in effect.conditions:
        if condition["condition_type"] != "source_condition_tree":
            continue
        for operand in source_condition_operands(condition["condition_tree"]):
            action = operand.get("source_action")
            if not action or "apply" not in action["actions"] or action["fact"] not in {
                "actor_status_actions", "source_skill_status_actions",
            }:
                continue
            actors = actor_projections[0]["candidate_ids"] if actor_projections else None
            sources = []
            for row in observations:
                source = row["effect"]
                actor = row["identity"]["id_code"]
                if (source.effect_id == effect.effect_id or not _can_supply(row) or source.effect_type != "apply"
                        or source.recipient not in {"target", "enemy"} or not source.source_entity_type.endswith("_skill")
                        or (action.get("axes") and _supply_unit(source) not in action["axes"])):
                    continue
                if action["fact"] == "actor_status_actions":
                    if actors is not None and actor not in actors:
                        continue
                elif actor != owner["id_code"] or (effect.source_entity_type.endswith("_skill")
                        and source.source_component_key != effect.source_component_key):
                    continue
                definition = dictionary.resolve(source.mechanic, source.source_snapshot_sha256)
                if (definition and definition["mechanic_id"] == operand["mechanic_id"]
                        and (source.source_snapshot_sha256, operand["mechanic_id"]) not in dictionary.conflicts):
                    sources.append({**_partner(row), "effect_id": source.effect_id, "unit": _supply_unit(source)})
            dependencies.append({**operand, "partners": sources, "activation": "unknown"})
    return dependencies


def _scaling_inputs(effect, owner, observations, scale, dictionary=None):
    matched = []
    for operand in scale["operands"]:
        sources = []
        pending_recipients = []
        unit, recipient = operand.get("unit"), operand.get("recipient")
        spending = operand["parameter"] == "resource_spent"
        has_measurement = spending or operand.get("measurement")
        if operand["parameter"] in {"status", "resource_spent"} and unit and recipient in {"target", "self"}:
            for row in observations:
                source = row["effect"]
                if (source.effect_id == effect.effect_id or source.effect_id.startswith("scaling-status-")
                        or not _can_supply(row)
                        or not _matches_mechanic(operand["mechanic"], effect, source, dictionary)
                        or source.effect_type not in {"apply", "gain"} or _supply_unit(source) != unit):
                    continue
                same_owner = row["identity"]["id_code"] == owner["id_code"]
                if recipient == "target" and source.recipient in {"enemy", "target"}:
                    sources.append(row)
                elif recipient == "self" and effect.recipient != "ally" and same_owner and source.recipient == "self":
                    sources.append(row)
                elif (recipient == "self" and effect.recipient != "ally" and not same_owner
                      and source.recipient in {"ally", "all_allies"}):
                    selector = source.recipient_selector
                    if has_measurement and selector and not re.fullmatch(
                        r"(?:(?:on|to) self and \d+ other allied Identit(?:y|ies)|"
                        r"1 ally (?:with|that has) the (?:lowest|highest) (?:max HP|HP|SP|Charge Count))",
                        selector, re.I,
                    ):
                        pending_recipients.append(row)
                    else:
                        sources.append(row)
        explicit = re.compile(
            rf"\b(?:Gain|Inflict|Apply)\s+\+?\d+\s+{re.escape(operand.get('mechanic', ''))}\s+{unit}\b", re.I,
        )
        result = {
            "operand": operand, "requires_same_target": recipient == "target",
            "partners": [{**_partner(row), "effect_id": row["effect"].effect_id,
                          "selector": row["effect"].recipient_selector,
                          "trigger": row["effect"].trigger, "conditions": row["effect"].conditions,
                          "same_component": row["effect"].source_component_key == effect.source_component_key,
                          "unit_basis": (
                              "explicit_source_unit" if row["effect"].effect_id.startswith("quantified-status-")
                              or explicit.search(row["effect"].source_text) else "prior_candidate_parser"
                          )} for row in sources],
        }
        if has_measurement:
            for partner, row in zip(result["partners"], sources, strict=True):
                source = row["effect"]
                partner["contribution"] = (
                    "target_application" if recipient == "target" else
                    "replenishes_ally_stock" if source.recipient in {"ally", "all_allies"} else
                    "generates_own_stock"
                )
            result["dependency_status"] = "source_stated_spend" if spending else "source_stated_stock"
            result["stock_supplier_status"] = "potential" if sources else "unknown"
            if pending_recipients:
                result["recipient_selection_pending"] = [
                    {**_partner(row), "effect_id": row["effect"].effect_id,
                     "selector": row["effect"].recipient_selector, "eligibility": "unknown"}
                    for row in pending_recipients
                ]
            if spending:
                spending_effect = effect if operand.get("linked_spend") == "same_clause" else None
                if linked_id := operand.get("spend_effect_id"):
                    spending_effect = next((row["effect"] for row in observations if row["effect"].effect_id == linked_id
                                            and row["effect"].source_component_key == effect.source_component_key
                                            and row["identity"]["id_code"] == owner["id_code"]), None)
                result["spend_action"] = next(
                    (row for row in spending_effect.conditions if row["condition_type"] == "resource_spend"), None,
                ) if spending_effect else None
        matched.append(result)
    return matched


def team_evidence(effect, owner, observations, active_roster=(), *, include_quantified_status=False, dictionary=None):
    """Match a clause by action, unit, recipient and owner where required."""
    gating = {row["condition_type"]: row for row in effect.conditions}
    threshold = gating.get("target_status_at_least") or gating.get("target_status_present")
    fixed = effect.effect_id.startswith(FIXED_EFFECT_PREFIX)
    own_stock = gating.get("self_status_at_least") if fixed else None
    dependency = (threshold.get("mechanic") or effect.mechanic) if include_quantified_status and threshold else effect.mechanic
    supplies = [row for row in observations if _matches_mechanic(dependency, effect, row["effect"], dictionary)
                and row["effect"].effect_id != effect.effect_id
                and _can_supply(row)
                and row["effect"].effect_type in {"apply", "gain"} and _supply_unit(row["effect"])]
    enemy = [row for row in supplies if row["effect"].recipient in {"enemy", "target"}]
    owner_effects = [row for row in supplies if row["identity"]["id_code"] == owner["id_code"]]
    partners = []
    pending_recipients = []
    same_target = False
    scaling = next((row for row in effect.conditions if row["condition_type"] in {
        "parameter_scaling", "status_sum_scaling",
    } and "operands" in row), None)
    if include_quantified_status and scaling is not None:
        operands = _scaling_inputs(effect, owner, observations, scaling, dictionary)
        partners = {row["effect_id"]: row for item in operands for row in item["partners"]}
        return {
            "partners": list(partners.values()), "requires_same_target": any(x["requires_same_target"] for x in operands),
            "scaling_operands": operands, "potential_recipients": [],
            "target": "random" if "random_target" in gating else effect.recipient_selector or effect.recipient,
            "trigger": effect.trigger, "conditions": effect.conditions, "activation": "unknown",
            "tradeoff": "spends_resource" if any(item["operand"]["parameter"] == "resource_spent" for item in operands) else None,
            "status": "candidate" if partners else "unknown",
        }
    if effect.effect_type == "prevent_count_loss":
        # Potency alone is not evidence that there will be Count to preserve.
        partners = [row for row in enemy if _supply_unit(row["effect"]) == "count"]
        same_target = True
    elif effect.effect_type == "amplify_application" or "owner_status_application" in gating:
        unit = (effect.other_value_unit or "").removesuffix("_multiplier")
        partners = [row for row in owner_effects if row["effect"].recipient in {"enemy", "target"}
                    and (effect.effect_type != "amplify_application" or _supply_unit(row["effect"]) == unit)]
        same_target = effect.effect_type == "amplify_application"
    elif "target_status_present" in gating or "target_status_at_least" in gating:
        condition = gating.get("target_status_present") or gating["target_status_at_least"]
        unit = condition.get("unit")
        if unit is not None or not fixed:
            partners = [row for row in enemy if unit is None or _supply_unit(row["effect"]) == unit]
        same_target = True
    elif own_stock:
        for row in supplies:
            source = row["effect"]
            if _supply_unit(source) != own_stock["unit"]:
                continue
            same_owner = row["identity"]["id_code"] == owner["id_code"]
            if same_owner and source.recipient == "self":
                partners.append(row)
            elif source.recipient == "all_allies" and not same_owner:
                partners.append(row)
            elif source.recipient == "ally" and not same_owner:
                pending_recipients.append({**_partner(row), "effect_id": source.effect_id,
                                           "selector": source.recipient_selector, "eligibility": "unknown"})
    elif effect.effect_type in {"apply", "gain"} and _supply_unit(effect):
        if effect.recipient in {"enemy", "target"}:
            partners = enemy
            same_target = True
        elif effect.recipient == "self":
            partners = owner_effects
        elif effect.recipient in {"ally", "all_allies"}:
            partners = [row for row in supplies if row["identity"]["id_code"] != owner["id_code"]
                        and row["effect"].recipient == "self"]
            if include_quantified_status:
                partners.extend(row for row in observations if row["identity"]["id_code"] != owner["id_code"]
                                and _can_supply(row)
                                and _matches_mechanic(effect.mechanic, effect, row["effect"], dictionary)
                                and row["effect"].effect_type == "consume" and row["effect"].recipient == "self"
                                and row["effect"].other_value_unit == _supply_unit(effect))
    elif effect.mechanic == "Critical Hit":
        partners = [row for row in observations if row["identity"]["id_code"] == owner["id_code"]
                    and _can_supply(row)
                    and row["effect"].mechanic == "Poise" and row["effect"].effect_type == "gain"
                    and row["effect"].recipient == "self"]
    elif effect.effect_type == "consume" and effect.recipient == "self":
        partners = [row for row in owner_effects if row["effect"].recipient == "self"
                    and (effect.other_value_unit is None or _supply_unit(row["effect"]) == effect.other_value_unit)]
    unique = {}
    for row in partners:
        linked = _partner(row)
        if include_quantified_status:
            linked["effect_id"] = row["effect"].effect_id
        if fixed:
            source = row["effect"]
            linked.update(selector=source.recipient_selector, trigger=source.trigger, conditions=source.conditions)
        unique.setdefault(linked.get("effect_id", linked["source_component_key"]), linked)
    recipients = []
    if effect.effect_type in {"heal", "protect", "modify_power", "resource_change"}:
        recipients = [member for member in active_roster if effect.recipient in {"ally", "all_allies"}
                      or (effect.recipient == "self" and member["id_code"] == owner["id_code"])]
    target = effect.recipient_selector or effect.recipient
    random_target = "random_target" in gating
    return {"partners": list(unique.values()), "requires_same_target": same_target,
            **({"recipient_selection_pending": pending_recipients} if pending_recipients else {}),
            **({"skill_target_selection": "random"} if fixed and random_target else {}),
            "potential_recipients": [{"identity_id": row["id_code"], "identity_name": row["name"]} for row in recipients],
            "target": "random" if random_target and not fixed else target,
            "trigger": effect.trigger, "conditions": effect.conditions, "activation": "unknown",
            "tradeoff": "spends_status" if effect.effect_type == "consume" or "resource_spend" in gating else None,
            "status": "unknown" if not unique else "candidate"}


def describe_effect(observation, owner, team, active_roster=(), *, include_quantified_status=False, dictionary=None,
                    recipient_pool=None, selection_facts=None):
    effect = observation["effect"]
    ineligible = (observation.get("source_condition_status") == "not_met"
                  or observation.get("branch_condition_status") == "not_met"
                  or observation.get("dependent_condition_status") == "not_met"
                  or observation.get("skill_form_status") == "not_selected"
                  or observation.get("passive_activation") == "inactive")
    unavailable = (ineligible or observation.get("branch_condition_status") == "unknown"
                   or observation.get("dependent_condition_status", "met") != "met"
                   or observation.get("skill_form_status", "available") != "available")
    interaction = team_evidence(
        effect, owner, () if unavailable else team, active_roster,
        include_quantified_status=include_quantified_status, dictionary=dictionary,
    )
    if ineligible:
        interaction["activation"] = "ineligible"
    if include_quantified_status:
        pool = recipient_pool if recipient_pool is not None else [
            {"unit_id": member["id_code"], "relation": "ally", "battle_role": "active"} for member in active_roster]
        for kind, projection in (("recipient_selection", "recipient_projection"), ("actor_selection", "actor_projection"),
                                 ("skill_target_selection", "skill_target_projection")):
            selections = [item["selection"] for item in effect.conditions if item["condition_type"] == kind]
            if selections:
                state = dict(selection_facts or {}, bearer_id=owner["id_code"])
                interaction[projection] = [
                    {"rule": selection, **project_recipient_selection(selection, {
                        **state, "recipient_pool": state.get("skill_target_pool") if (
                            kind == "skill_target_selection" or selection.get("scope") in {"field", "enemy"}
                        ) else pool,
                    }),
                     "activation": interaction["activation"]}
                    for selection in selections
                ]
        for rule in effect.conditions:
            if rule["condition_type"] != "dependent_action" or rule["operation"] != "sum_spend":
                continue
            selected = {unit for projection in interaction.get("recipient_projection", ()) for unit in projection["selected_ids"]}
            interaction["recipient_spend_projections"] = [
                {"recipient_id": unit["unit_id"], "rule": rule, **project_dependent_operation(rule, unit)}
                for unit in pool if unit["unit_id"] in selected and not unavailable
            ]
        if dictionary and not unavailable and (links := _source_application_dependencies(
            effect, owner, team, dictionary, interaction.get("actor_projection", ()),
        )):
            interaction["source_application_dependencies"] = links
    return {**observation, "effect": effect.to_dict(), "interaction": interaction}


def status_rule_dependencies(effect, owner, sources, dictionary):
    """Surface conditional outputs on the same bearer separately from direct sources."""
    dependencies = []
    for condition in effect.conditions:
        kind = condition["condition_type"]
        if kind in {"self_status_at_least", "target_status_at_least"}:
            requirements = [{**condition, "recipient": "self" if kind == "self_status_at_least" else "target"}]
        elif kind == "source_condition_tree":
            requirements = [operand for operand in source_condition_operands(condition["condition_tree"])
                            if "maximum" not in operand]
        else:
            requirements = [operand for operand in condition.get("operands", ()) if operand["parameter"] == "status"]
        for requirement in requirements:
            definition = dictionary.resolve(requirement.get("mechanic_id") or requirement.get("mechanic"),
                                            effect.source_snapshot_sha256)
            recipient = requirement.get("recipient")
            unit = requirement.get("unit")
            if not definition or not unit or recipient not in {"self", "target", "main_target"}:
                continue
            for row, supplier, rule in sources.get((definition["mechanic_id"], unit), ()):
                source = row["effect"]
                if source.effect_id == effect.effect_id:
                    continue
                same_owner = row["identity"]["id_code"] == owner["id_code"]
                if recipient in {"target", "main_target"} and source.recipient not in {"enemy", "target"}:
                    continue
                if recipient == "self" and not (source.recipient == "self" and same_owner
                                                or source.recipient == "all_allies" and not same_owner):
                    continue
                dependencies.append({"supplier": _partner(row), "source_effect_id": source.effect_id,
                                     "source_mechanic_id": supplier["mechanic_id"], "rule": rule,
                                     "rule_source": supplier["source"], "requirement": requirement,
                                     "requires_additional_application": rule["action"] == "amplify",
                                     "requires_same_target": recipient in {"target", "main_target"}, "activation": "unknown"})
    return dependencies


def status_rule_sources(observations, dictionary):
    sources = defaultdict(list)
    for row in observations:
        effect = row["effect"]
        if effect.effect_type not in {"apply", "gain"} or not _can_supply(row):
            continue
        definition = dictionary.resolve(effect.mechanic, effect.source_snapshot_sha256)
        if not definition or (effect.source_snapshot_sha256, definition["mechanic_id"]) in dictionary.conflicts:
            continue
        for rule in definition["rules"]:
            if rule["action"] in {"generate", "amplify"} and not rule.get("catalog_projection_only"):
                sources[rule["mechanic_id"], rule["unit"]].append((row, definition, rule))
    return sources


def referenced_definitions(effects, definitions):
    identifiers = set()
    for row in effects:
        if row["mechanic_definition_id"]:
            identifiers.add(row["mechanic_definition_id"])
        identifiers.update(row["related_definition_ids"])
        identifiers.update(row.get("component_rule_definition_ids", ()))
        if row.get("event_definition_id"):
            identifiers.add(row["event_definition_id"])
        identifiers.update(link["source_mechanic_id"] for link in row["interaction"].get("definition_dependencies", ()))
    return {key: definitions[key] for key in sorted(identifiers)}


def ammunition_pattern(dictionary, *, include_shared=False):
    labels = {label for record in dictionary.records.values() if "ammunition" in record["families"]
              or include_shared and record.get("resource_profile", {}).get("scope") == "shared"
              for label in (record["name"], *record["aliases"])}
    if include_shared:
        labels.update(label for key, label in FORM_RESOURCE_IDS.items() if key in dictionary.records)
    if not labels:
        return re.compile(r"(?!)")
    terms = "|".join(re.escape(label) + (r"(?!\s+\d+)" if label == "Reload" else "")
                     for label in sorted(labels, key=lambda label: (-len(label), label)))
    return re.compile(rf"(?<![\w-])(?:{terms})(?![\w-]|\s+-\s+(?:Base|Buckshot|Atelier Logic)\b)", re.I)


def _pinned_component_html(snapshot, components, text_key, dictionary, pattern):
    from src.data_import.limbusdeck_parser import read_limbusdeck_html

    metadata = snapshot.get("source_snapshot") or {}
    digest = metadata.get("sha256") or snapshot.get("source_html_sha256")
    path = dictionary.entity_sources.get(digest)
    raw = None
    if path and any(pattern.search(item.get(text_key) or "") for item in components):
        try:
            raw = read_limbusdeck_html(path[0])
        except FileNotFoundError:
            pass
        if raw and hashlib.sha256(raw).hexdigest() != digest:
            raw = None
    return digest, path[1] if raw else None, raw


def _component_effect_rows(raw, component, text):
    from src.data_import.limbusdeck_parser import labeled_effect_rows

    if component.get("source_rows"):
        return component["source_rows"]
    if not raw:
        return ()
    count = component.get("coin_count") or (component.get("numeric") or {}).get("coin_count")
    return labeled_effect_rows(raw, text, count, allow_empty_coins=component.get("source_omits_empty_coins", False))


def catalog_form_snapshots(snapshots, dictionary):
    """Restore the inspected form cards from their pinned HTML for catalog evidence."""
    from src.data_import.limbusdeck_parser import read_limbusdeck_html, visible_identity_form_skills

    forms = {
        "lobotomy-ego-in-the-name-of-love-and-hate-don-quixote": ("Regressive Transformation - Reversed", "gain Regressive Transformation - Reversed"),
        "lobotomy-ego-the-sword-sharpened-with-tears-rodion": ("Despair", "gain Despair - Uses Minus Coin Skills as Base Skills"),
    }
    result = dict(snapshots)
    for slug, (form, phrase) in forms.items():
        snapshot = snapshots.get(slug)
        if not snapshot or snapshot.get("alternative_skills"):
            continue
        digest = (snapshot.get("source_snapshot") or {}).get("sha256")
        registered = dictionary.entity_sources.get(digest)
        if not registered:
            continue
        try:
            raw = read_limbusdeck_html(registered[0])
        except FileNotFoundError:
            continue
        if hashlib.sha256(raw).hexdigest() != digest:
            continue
        candidates = visible_identity_form_skills(raw)
        parents = {item["slot"]: item["name"] for item in snapshot["skills"]}
        passive = next((i for i, row in enumerate(snapshot["passives"]) if row["type"] == "combat" and phrase in row["text"]), None)
        if passive is None or len(candidates) != 3 or {row["slot"]: row["parent_name"] for row in candidates} != parents:
            continue
        result[slug] = {**snapshot, "alternative_skills": [
            {**row, "required_form": form, "form_source_component_key": f"{slug}:passives:{passive}"}
            for row in sorted(candidates, key=lambda item: item["slot"])
        ]}
    return result


def ammunition_component_evidence(slug, snapshot, group, components, entity_type, text_key, dictionary, pattern):
    digest, source_path, raw = _pinned_component_html(snapshot, components, text_key, dictionary, pattern)
    for index, component in enumerate(components):
        text = component.get(text_key) or ""
        references = resource_references(text, dictionary, pattern, digest)
        unresolved = sorted({match[0] for match in pattern.finditer(text) if dictionary.resolve(match[0], digest) is None})
        if not references and not unresolved:
            continue
        key = f"{slug}:{group}:{index}"
        passive = entity_type in {"identity_passive", "ego_passive"}
        rows = _component_effect_rows(raw, component, text) if not passive else ()
        tagged = [(ordinal, coin_index, line) for ordinal, (coin_index, line) in enumerate(
            (coin, line) for coin, lines in rows for line in lines
        )]
        # Flattened descriptions give reference coverage only. Numbered scopes require the raw HTML rows.
        parsed = [(ordinal, line, list(resource_instructions(line, dictionary, pattern, digest, coin, verified_scope=True)))
                  for ordinal, coin, line in tagged if pattern.search(line)]
        if passive:
            parsed = [(0, text, list(passive_ammunition_rules(text, dictionary, pattern, digest)))]
        effects = []
        for ordinal, line, actions in parsed:
            for variant, (definition, kind, instruction) in enumerate(actions):
                instruction = {**instruction, "source_entity_slug": slug}
                if form := component.get("required_form"):
                    instruction["required_form"] = form
                stable = hashlib.sha256(f"{key}\0{ordinal}\0{variant}\0{line}".encode()).hexdigest()[:20]
                gate = _passive_gate(component, text) if passive else []
                effect = MechanicEffect(
                    effect_id=f"resource-action-{stable}", source_component_key=key, source_entity_type=entity_type,
                    source_text=line, mechanic=definition["name"], effect_type=kind,
                    recipient={"selected_ally": "ally", "shared_battlefield": "unknown"}.get(instruction.get("owner"), "self"),
                    source_group=group, source_clause_index=ordinal, source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=digest, source_standard=snapshot.get("source_standard"),
                    target_standard=snapshot.get("target_standard"), trigger=instruction.get("trigger"),
                    conditions=[*gate, instruction], conditions_status="parsed_candidate",
                )
                effects.append({"effect": effect.to_dict(), "mechanic_definition_id": definition["mechanic_id"],
                                "source_html": source_path or (snapshot.get("source_snapshot") or {}).get("html_file"),
                                "activation": "unknown"})
        yield {"source_component_key": key, "component_name": component.get("name"), "group": group,
               "passive_role": component.get("type"), "resource_ids": sorted(references), "unresolved_references": unresolved,
               "effects": effects}


def _catalog_components(roster, snapshots, support_slugs, ego_assignments):
    for slug, snapshot in snapshots.items():
        support = slug in support_slugs
        groups = (("passives", "identity_passive", "text"),) if support else (
            ("skills", "identity_skill", "effects_text"), ("defense_skills", "identity_defense_skill", "text"),
            ("alternative_skills", "identity_skill", "effects_text"), ("passives", "identity_passive", "text"),
        )
        for group, kind, text_key in groups:
            yield slug, snapshot, group, snapshot.get(group) or [], kind, text_key, {"identity_id": roster[slug]["id_code"]}
    for assignment in ego_assignments:
        stored = assignment["ego_record"]
        slug, snapshot = stored["source_slug"], stored["parsed"]
        for group in ("awakening", "corrosion", "alternative_skills", "passive"):
            items = snapshot.get(group) or []
            items = [items] if isinstance(items, dict) else items
            kind = "ego_passive" if group == "passive" else "ego_skill"
            yield slug, snapshot, group, items, kind, "description_raw", {"sinner": assignment["sinner"]}


def _pinned_recipient_evidence(roster, snapshots, support_slugs, dictionary, existing):
    """Surface source-backed selectors whose compound wording the text parser did not capture."""
    seen = {(row["effect"].source_component_key, " ".join(row["effect"].source_text.split())) for row in existing}
    for slug, snapshot, group, items, kind, text_key, _ in _catalog_components(roster, snapshots, support_slugs, ()):
        digest = (snapshot.get("source_snapshot") or {}).get("sha256")
        if not digest:
            continue
        for index, item in enumerate(items):
            if group == "passives" and item.get("type") != ("support" if slug in support_slugs else "combat"):
                continue
            key = f"{slug}:{group}:{index}"
            text = " ".join((item.get(text_key) or "").split())
            for definition_id in sorted(dictionary.component_rule_ids.get((key, digest), ())):
                for rule in dictionary.records[definition_id]["rules"]:
                    source = rule.get("source", {})
                    selection = rule.get("recipient_selection")
                    if not selection or rule["action"] != "apply" or source.get("source_component_key") != key or source.get("sha256") != digest:
                        continue
                    clause = " ".join(rule["source_text"].split())
                    if (key, clause) in seen or clause not in text:
                        continue
                    seen.add((key, clause))
                    stable = hashlib.sha256(f"{key}\0{clause}".encode()).hexdigest()[:20]
                    effect = MechanicEffect(effect_id=f"{_PINNED_RECIPIENT_EVIDENCE_PREFIX}{stable}", source_component_key=key,
                                            source_entity_type=kind, source_group=group, source_text=rule["source_text"],
                                            source_url=source["url"], source_snapshot_sha256=digest, trigger=rule["event"],
                                            source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                                            recipient="ally", conditions_status="parsed_candidate",
                                            conditions=[{"condition_type": "recipient_selection", "selection": selection}])
                    yield {"identity": roster[slug], "effect": effect, "component_name": item["name"]}


def catalog_ammunition_evidence(roster, snapshots, support_slugs, ego_assignments, dictionary, *, include_shared=False):
    pattern = ammunition_pattern(dictionary, include_shared=include_shared)
    components = []
    for slug, snapshot, group, items, kind, text_key, owner in _catalog_components(roster, snapshots, support_slugs, ego_assignments):
        for row in ammunition_component_evidence(slug, snapshot, group, items, kind, text_key, dictionary, pattern):
            if group != "passives" or row["passive_role"] == ("support" if slug in support_slugs else "combat"):
                components.append({**row, **owner})
    ids = {identifier for row in components for identifier in row["resource_ids"]}
    ids.update(effect["mechanic_definition_id"] for row in components for effect in row["effects"])
    return {"components": components, "definitions": {key: dictionary.records[key] for key in sorted(ids)},
            "activation": "unknown"}


_EXECUTION_DEFINITIONS = {"reuse_coin": "coin_reuse", "reuse_only_effect": "coin_reuse", "reuse_skill": "skill_reuse",
                          "replace_skill": "skill_replacement", "follow_up_skill": "skill_replacement", "add_coin": "coin_addition"}


def execution_component_evidence(slug, snapshot, group, components, entity_type, text_key, dictionary, pattern, stock_gates):
    from src.data_import.limbusdeck_parser import catalog_name_key

    digest, source_path, raw = _pinned_component_html(snapshot, components, text_key, dictionary, EXECUTION_MENTION)
    if not raw and not any(component.get("source_rows") for component in components):
        return
    for index, component in enumerate(components):
        text = component.get(text_key) or ""
        if not EXECUTION_MENTION.search(text):
            continue
        key = f"{slug}:{group}:{index}"
        rows = _component_effect_rows(raw, component, text)
        clauses = [(coin, line) for coin, lines in rows for line in lines]
        for ordinal, ((coin, line), (next_coin, next_line)) in enumerate(pairwise([*clauses, (None, None)])):
            if not (instruction := execution_instruction(line, coin, next_line=next_line if coin == next_coin else None)):
                continue
            if instruction["operation"] == "add_coin" and instruction["coin_index"] not in {coin for coin, _ in rows}:
                continue
            operation = instruction["operation"]
            definition_id = f"combat:{_EXECUTION_DEFINITIONS[operation]}"
            if operation in {"replace_skill", "follow_up_skill"}:
                candidates = []
                for target_group in ("alternative_skills", "defense_skills", "skills"):
                    options = snapshot.get(target_group) or ()
                    if isinstance(options, dict):
                        options = [options]
                    candidates.extend(f"{slug}:{target_group}:{i}" for i, option in enumerate(options)
                                      if catalog_name_key(option.get("name")) == catalog_name_key(instruction["replacement_name"]))
                instruction["replacement_component_key"] = candidates[0] if len(candidates) == 1 else None
            gate = stock_gates.get((key, coin, line))
            condition_mentions_ammo = bool(pattern.search(instruction["condition_text"] or ""))
            instruction.update(source_text=line, resource_dependency_required=bool(gate) or condition_mentions_ammo,
                               resource_evidence_id=gate[0] if gate else None, resource_id=gate[1] if gate else None)
            stable = hashlib.sha256(f"{key}\0{ordinal}\0{line}".encode()).hexdigest()[:20]
            effect = MechanicEffect(
                effect_id=f"execution-action-{stable}", source_component_key=key, source_entity_type=entity_type,
                source_text=line, mechanic=dictionary.records[definition_id]["name"],
                effect_type="trigger_other_skill" if operation in {"reuse_skill", "replace_skill", "follow_up_skill"} else "conditional_benefit",
                recipient="self", source_group=group, source_clause_index=ordinal, source_url=snapshot.get("source_url"),
                source_snapshot_sha256=digest, source_standard=snapshot.get("source_standard"),
                target_standard=snapshot.get("target_standard"), trigger=instruction["trigger"],
                conditions=[instruction], conditions_status="parsed_candidate",
            )
            yield {"effect": effect.to_dict(), "mechanic_definition_id": definition_id,
                   "source_html": source_path or (snapshot.get("source_snapshot") or {}).get("html_file"),
                   "activation": "unknown"}


def catalog_execution_evidence(roster, snapshots, support_slugs, ego_assignments, dictionary, ammunition):
    stock_gates, cancellations = {}, []
    for component in ammunition["components"]:
        for row in component["effects"]:
            effect = row["effect"]
            instruction = effect["conditions"][-1]
            if instruction.get("outcome") == "reuse_coin":
                key = (effect["source_component_key"], instruction["coin_index"], effect["source_text"])
                stock_gates[key] = (effect["effect_id"], instruction["resource_id"])
            elif instruction.get("outcome") == "cancel_subsequent_coins_and_reload":
                cancellations.append({"mechanic_definition_id": "combat:coin_cancellation", "resource_evidence_id": effect["effect_id"],
                                      "source_component_key": effect["source_component_key"], "scope": instruction["scope"],
                                      "trigger": instruction["event"], "activation": "unknown"})
    pattern = ammunition_pattern(dictionary)
    effects = []
    for slug, snapshot, group, items, kind, text_key, owner in _catalog_components(roster, snapshots, support_slugs, ego_assignments):
        if kind not in {"identity_passive", "ego_passive"}:
            effects.extend({**row, **owner} for row in execution_component_evidence(
                slug, snapshot, group, items, kind, text_key, dictionary, pattern, stock_gates,
            ))
        if group == "alternative_skills":
            for index, row in enumerate(items):
                if not (form := row.get("required_form")):
                    continue
                parent_index = next(i for i, parent in enumerate(snapshot["skills"]) if parent["slot"] == row["slot"])
                key = f"{slug}:skills:{parent_index}"
                destination = f"{slug}:alternative_skills:{index}"
                instruction = {"condition_type": "skill_execution", "operation": "replace_skill", "trigger": "base_skill_selection",
                               "condition_tree": {"fact": "active_skill_form", "value": form}, "replacement_name": row["name"],
                               "replacement_component_key": destination, "form_source_component_key": row["form_source_component_key"]}
                effect = MechanicEffect(effect_id=f"execution-form:{destination}", source_component_key=key,
                                        source_entity_type="identity_skill", source_text=row["effects_text"],
                                        source_group="skills", mechanic="Skill Replacement", effect_type="trigger_other_skill",
                                        recipient="self", trigger=instruction["trigger"], conditions=[instruction],
                                        conditions_status="parsed_candidate", source_url=snapshot["source_url"],
                                        source_snapshot_sha256=snapshot["source_snapshot"]["sha256"])
                effects.append({**owner, "effect": effect.to_dict(), "mechanic_definition_id": "combat:skill_replacement",
                                "source_html": snapshot["source_snapshot"]["html_file"], "activation": "unknown"})
    ids = {row["mechanic_definition_id"] for row in (*effects, *cancellations)}
    return {"effects": effects, "resource_cancellation_links": cancellations,
            "definitions": {key: dictionary.records[key] for key in sorted(ids)}, "activation": "unknown"}


def catalog_tag_evidence(snapshots, support_slugs, ego_assignments, dictionary):
    identities = {slug: dictionary.catalog_tags("identity", snapshot, ("passives",) if slug in support_slugs else
                                               ("skills", "defense_skills", "alternative_skills", "passives"),
                                               passive_role="support" if slug in support_slugs else "combat")
                  for slug, snapshot in snapshots.items()}
    egos = {assignment["ego_record"]["source_slug"]: dictionary.catalog_tags(
        "ego", assignment["ego_record"]["parsed"], ("awakening", "corrosion", "alternative_skills", "passive"),
    ) for assignment in ego_assignments}
    ids = {tag["mechanic_id"] for rows in (*identities.values(), *egos.values()) for tag in rows if tag["mechanic_id"]}
    return {"identity": identities, "ego": egos, "definitions": {key: dictionary.records[key] for key in sorted(ids)}}


def catalog_status_evidence(roster, snapshots, *, active_slugs, support_slugs, ego_assignments, named_statuses=(),
                            resource_units=None, include_base_effects=False, dictionary=None, reviewed_thresholds=None,
                            staged_observations=None, staged_entities=(), recipient_facts=None, source_condition_facts=None):
    active = [roster[slug] for slug in active_slugs]
    factions = {entity["source_slug"]: [item["name"] for item in entity["fields"]["factions"]]
                for entity in staged_entities if entity["kind"] == "identity" and entity["fields"].get("factions") is not None}
    pool = [{**((recipient_facts or {}).get(member["id_code"]) or {}), "unit_id": member["id_code"],
             "relation": "ally", "battle_role": "active", "factions": factions.get(slug)}
            for slug, member in zip(active_slugs, active, strict=True)] if staged_entities else None
    observations = identity_effects(
        roster.values(), snapshots, named_statuses, include_quantified_status=True, include_scaling=True,
        resource_units=resource_units, support_slugs=support_slugs, include_fixed_semantics=True,
        include_recipient_selections=True,
    ) if staged_observations is None else staged_observations
    owners = {member["sinner"].casefold(): member for member in active}
    for assignment in ego_assignments if staged_observations is None else ():
        stored = assignment["ego_record"]
        owner = owners.get(assignment["sinner"].casefold())
        if owner is None:
            continue
        record = {**stored["parsed"], "source_slug": stored["source_slug"]}
        observations.extend({"identity": owner, **row} for row in ego_effects(
            record, {}, named_statuses, include_quantified_status=True, include_scaling=True,
            resource_units=resource_units, include_fixed_semantics=True, include_recipient_selections=True,
        ))
    recipient_rows = [row for row in observations if row["effect"].effect_id.startswith(_RECIPIENT_EVIDENCE_PREFIX)]
    observations = [row for row in observations if not row["effect"].effect_id.startswith(_RECIPIENT_EVIDENCE_PREFIX)]
    if dictionary:
        if staged_observations is None:
            recipient_rows.extend(_pinned_recipient_evidence(roster, snapshots, support_slugs, dictionary, recipient_rows))
            observations = [{**row, "effect": dictionary.refine_effect(row["effect"], reviewed_thresholds or {})}
                            for row in observations]
        sources = status_rule_sources(observations, dictionary)
    rows = []
    for row in observations:
        effect = row["effect"]
        references = dictionary.effect_references(effect) if dictionary else {}
        primary = references.get("mechanic_definition_id")
        linked_shared_rule = primary and effect.source_snapshot_sha256 and effect.effect_type in {"apply", "gain", "consume"} and (
            references["definition_match_status"] != "definition_conflict"
            and any(rule.get("stock_change") for rule in dictionary.records[primary]["rules"])
        )
        if not include_base_effects and not linked_shared_rule and not effect.effect_id.startswith(CATALOG_EFFECT_PREFIXES):
            continue
        projected = describe_effect(row, row["identity"], observations, active, include_quantified_status=True,
                                    dictionary=dictionary, recipient_pool=pool,
                                    selection_facts=(source_condition_facts or {}).get(effect.source_component_key))
        if dictionary:
            projected.update(references)
            if linked_shared_rule:
                projected["shared_resource_rule_link"] = True
            if _can_supply(row):
                if links := status_rule_dependencies(effect, row["identity"], sources, dictionary):
                    projected["interaction"]["definition_dependencies"] = links
        rows.append(projected)
    recipient_evidence = []
    for row in recipient_rows:
        projected = describe_effect(row, row["identity"], (), active, include_quantified_status=True)
        if dictionary:
            references = dictionary.effect_references(row["effect"])
            if references["component_rule_definition_ids"]:
                projected.update(references)
            if row["effect"].effect_id.startswith(_PINNED_RECIPIENT_EVIDENCE_PREFIX):
                rows.append(projected)
        recipient_evidence.append(projected)
    report = {"effects": rows, "status": "candidate" if rows else "unknown", "activation": "unknown",
              "recipient_selection_evidence": recipient_evidence}
    if dictionary:
        report["mechanic_definitions"] = referenced_definitions(rows, dictionary.records)
    return report


def identity_explanations(roster, observations, support_evidence, statuses, alternatives, fixed_ids):
    """Explain observed roster contributions without changing the base generator."""
    support_rows = {row["identity"]["id_code"]: row for row in (support_evidence or {}).get("support", [])}
    poise = [*statuses["verified"], *statuses["candidate"]]
    explanations = {}
    for role, members in roster.items():
        for member in members:
            identity_id = member["id_code"]
            chosen_support = support_rows.get(identity_id, {})
            effects = []
            for item in observations:
                if item["identity"]["id_code"] != identity_id:
                    continue
                row = describe_effect({"effect": item["effect"], "component_name": item["component_name"]},
                                      member, observations, roster["active"])
                effects.append(row)
            related_poise = [item for item in poise if item["support_identity"]["slug"] == member["source_slug"]
                             or item["recipient_identity"]["slug"] == member["source_slug"]]
            alternatives_for_slot = (chosen_support.get("alternatives") or alternatives[identity_id]) if identity_id not in fixed_ids else []
            explanations[identity_id] = {
                "role": role, "effects": effects, "support_links": chosen_support.get("support_links", []),
                "poise_links": related_poise, "alternatives": alternatives_for_slot,
                "status": "candidate" if effects or related_poise or chosen_support.get("support_links") else "unknown",
            }
    return explanations
