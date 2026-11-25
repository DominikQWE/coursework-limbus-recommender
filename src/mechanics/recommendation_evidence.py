"""Project source clauses into attributable team compatibility evidence."""

from dataclasses import replace
import re

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.skill_effect_candidates import CORE_STATUSES, MARKER, TRIGGERS, skill_effects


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


def component_effects(slug, snapshot, components, *, group, entity_type, text_key, named_statuses=()):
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
    return effects


def ego_effects(record, review, named_statuses=()):
    snapshot = {**record, "source_snapshot": {"sha256": record.get("source_html_sha256")}}
    results = []
    for group in ("awakening", "corrosion", "alternative_skills", "passive"):
        components = record.get(group) or []
        if isinstance(components, dict):
            components = [components]
        extracted = component_effects(
            record["source_slug"], snapshot, components, group=group, text_key="description_raw",
            entity_type="ego_passive" if group == "passive" else "ego_skill", named_statuses=named_statuses,
        )
        for effect in extracted:
            index = int(effect.source_component_key.rsplit(":", 1)[-1])
            component = components[index]
            text = component.get("description_raw") or ""
            conditions = list(effect.conditions)
            if re.search(r"\[Indiscriminate\]|targets randomly", text, re.I):
                conditions.append({"condition_type": "random_target"})
            if group == "passive":
                conditions.append({"condition_type": "ego_passive_active"})
            checks = [item for item in review.get("clauses", []) if item["component"] == group
                      and item["effect_type"] == effect.effect_type and item["mechanic"] == effect.mechanic
                      and item["excerpt"] in effect.source_text]
            evidence = next(iter(checks), {})
            confirmed = evidence.get("status") == "confirmed"
            effect = replace(effect, conditions=conditions,
                             conditions_status="parsed_candidate" if conditions else "unparsed",
                             mechanics_verified=confirmed, semantic_review_status="verified" if confirmed else "pending",
                             target_standard_verified=confirmed and evidence.get("threadspin") == 4)
            results.append({"effect": effect, "component_name": component.get("name"),
                            "corroboration": evidence or None})
    return results


def identity_effects(roster, snapshots, named_statuses=()):
    observations = []
    for identity in roster:
        slug = identity["source_slug"]
        snapshot = snapshots[slug]
        for group, source_type, text_key in (
            ("skills", "identity_skill", "effects_text"),
            ("defense_skills", "identity_defense_skill", "text"),
            ("passives", "identity_passive", "text"),
        ):
            components = snapshot.get(group) or []
            for effect in component_effects(slug, snapshot, components, group=group, entity_type=source_type,
                                            text_key=text_key, named_statuses=named_statuses):
                index = int(effect.source_component_key.rsplit(":", 1)[-1])
                if group == "passives" and components[index].get("type") != "combat":
                    continue
                observations.append({"identity": identity, "effect": effect, "component_name": components[index]["name"]})
    return observations


def _supply_unit(effect):
    if effect.count_delta is not None:
        return "count"
    if effect.potency_delta is not None:
        return "potency"
    return "stack" if effect.other_value_unit == "stack" else None


def _partner(observation):
    identity = observation["identity"]
    effect = observation["effect"]
    return {"identity_id": identity["id_code"], "identity_name": identity["name"],
            "source_component_key": effect.source_component_key, "component_name": observation["component_name"],
            "source_url": effect.source_url, "source_text": effect.source_text,
            "status": "confirmed" if effect.mechanics_verified else "candidate"}


def team_evidence(effect, owner, observations, active_roster=()):
    """Match a clause by action, unit, recipient and owner where required."""
    supplies = [row for row in observations if row["effect"].mechanic == effect.mechanic
                and row["effect"].effect_id != effect.effect_id
                and row["effect"].effect_type in {"apply", "gain"} and _supply_unit(row["effect"])]
    enemy = [row for row in supplies if row["effect"].recipient in {"enemy", "target"}]
    owner_effects = [row for row in supplies if row["identity"]["id_code"] == owner["id_code"]]
    partners = []
    same_target = False
    gating = {row["condition_type"]: row for row in effect.conditions}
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
        partners = [row for row in enemy if unit is None or _supply_unit(row["effect"]) == unit]
        same_target = True
    elif effect.effect_type in {"apply", "gain"} and _supply_unit(effect):
        if effect.recipient in {"enemy", "target"}:
            partners = enemy
            same_target = True
        elif effect.recipient == "self":
            partners = owner_effects
        elif effect.recipient in {"ally", "all_allies"}:
            partners = [row for row in supplies if row["identity"]["id_code"] != owner["id_code"]
                        and row["effect"].recipient == "self"]
    elif effect.mechanic == "Critical Hit":
        partners = [row for row in observations if row["identity"]["id_code"] == owner["id_code"]
                    and row["effect"].mechanic == "Poise" and row["effect"].effect_type == "gain"
                    and row["effect"].recipient == "self"]
    elif effect.effect_type == "consume" and effect.recipient == "self":
        partners = [row for row in owner_effects if row["effect"].recipient == "self"
                    and (effect.other_value_unit is None or _supply_unit(row["effect"]) == effect.other_value_unit)]
    unique = {}
    for row in partners:
        linked = _partner(row)
        unique.setdefault(linked["source_component_key"], linked)
    recipients = []
    if effect.effect_type in {"heal", "protect", "modify_power", "resource_change"}:
        recipients = [member for member in active_roster if effect.recipient in {"ally", "all_allies"}
                      or (effect.recipient == "self" and member["id_code"] == owner["id_code"])]
    return {"partners": list(unique.values()), "requires_same_target": same_target,
            "potential_recipients": [{"identity_id": row["id_code"], "identity_name": row["name"]} for row in recipients],
            "target": "random" if "random_target" in gating else effect.recipient_selector or effect.recipient,
            "trigger": effect.trigger, "conditions": effect.conditions, "activation": "unknown",
            "tradeoff": "spends_status" if effect.effect_type == "consume" else None,
            "status": "unknown" if not unique else "candidate"}


def describe_effect(observation, owner, team, active_roster=()):
    effect = observation["effect"]
    return {**observation, "effect": effect.to_dict(), "interaction": team_evidence(effect, owner, team, active_roster)}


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
