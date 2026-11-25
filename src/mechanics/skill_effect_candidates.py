"""Extract attributable status actions from the pinned Skill and Coin text."""

import hashlib
import re

from src.mechanics.effect_contract import MechanicEffect


CORE_STATUSES = ("Bleed", "Burn", "Tremor", "Rupture", "Sinking", "Poise", "Charge")
TRIGGERS = {label: label.lower().replace(" ", "_") for label in (
    "On Use", "On Hit", "On Hit without Cracking", "Heads Hit", "Tails Hit", "Combat Start",
    "Before Attack", "Clash Win", "Clash Lose", "Attack End", "On Crit",
)}
MARKER = re.compile(r"\[([^\[\]]+)\]")
COIN_BOUNDARY = re.compile(r"\s+\d+\s*\.\s*$")


def skill_effects(slug, snapshot, named_statuses=(), *, source_group="skills", entity_type="identity_skill"):
    names = {name.casefold(): name for name in (*named_statuses, *CORE_STATUSES) if name}
    names_pattern = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    unit = r"(?:\s+(?P<unit>Count|Potency|Stack))?(?![\w-])"
    action = re.compile(
        rf"^(?P<verb>Inflict|Gain|Apply)\s*\+?(?P<amount>\d+)\s+(?P<status>{names_pattern}){unit}", re.I,
    )
    threshold = re.compile(
        rf"^If (?:the )?target has\s+(?P<threshold>\d+)\+\s+(?P<status>{names_pattern}){unit}\b\s*,\s*", re.I,
    )
    benefits = re.compile(r"^(?:Coin Power|Clash Power|Final Power|Base Power|deal\b)", re.I)
    effects = []
    for index, skill in enumerate(snapshot.get("skills") or []):
        text = skill.get("effects_text") or ""
        markers = list(MARKER.finditer(text))
        for clause_index, marker in enumerate(markers):
            trigger = TRIGGERS.get(marker[1])
            if not trigger:
                continue
            end = markers[clause_index + 1].start() if clause_index + 1 < len(markers) else len(text)
            body = COIN_BOUNDARY.sub("", text[marker.end():end].strip())
            condition = threshold.match(body)
            body_after_condition = body[condition.end():] if condition else body
            match = action.match(body_after_condition)
            if match is None and not (condition and benefits.match(body_after_condition)):
                continue
            name = names[(match or condition)["status"].casefold()]
            conditions = []
            if condition:
                conditions.append({"condition_type": "target_status_at_least", "mechanic": names[condition["status"].casefold()],
                                   "amount": int(condition["threshold"]), "unit": (condition["unit"] or "potency").lower()})
            values = {}
            if match:
                verb, kind, amount = match["verb"].casefold(), (match["unit"] or "").casefold(), int(match["amount"])
                if verb == "apply":
                    targets = body_after_condition[match.end():]
                    if not re.match(r"^\s+(?:on|to) self\b", targets, re.I):
                        continue
                    recipients = [("gain", "self", None)]
                    if re.search(r"\band \d+ other [^.]*\ballied Identit(?:y|ies)\b", targets, re.I):
                        recipients.append(("apply", "ally", targets.strip()))
                else:
                    recipients = [("apply", "enemy", None)] if verb == "inflict" else [("gain", "self", None)]
                if kind == "count":
                    values["count_delta"] = amount
                elif kind == "potency" or (name in CORE_STATUSES and name != "Charge" and not kind):
                    values["potency_delta"] = amount
                else:
                    values.update(other_value=amount, other_value_unit=kind or "source_value")
            else:
                recipients = [("conditional_benefit", "self", None)]
            component = f"{slug}:{source_group}:{index}"
            original = f"{marker[0]} {body}"
            for effect_type, recipient, selector in recipients:
                digest = hashlib.sha256(f"{component}\0{clause_index}\0{recipient}\0{original}".encode()).hexdigest()[:20]
                effects.append(MechanicEffect(
                    effect_id=f"candidate-{digest}", source_component_key=component, source_entity_type=entity_type,
                    source_text=original, mechanic=name, effect_type=effect_type, recipient=recipient, recipient_selector=selector,
                    trigger=trigger, conditions=conditions, conditions_status="parsed_candidate" if conditions else "unparsed",
                    source_group=source_group, source_clause_index=clause_index, source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=(snapshot.get("source_snapshot") or {}).get("sha256"),
                    source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                    ambiguity_notes="Candidate clause; shared target, timing, selectors and other effects may require review.",
                    **values,
                ))
    return effects


def status_links(effects_by_owner):
    """Join observed enemy-status sources to explicit enemy-status thresholds."""
    supplies = {}
    for owner, effects in effects_by_owner.items():
        for effect in effects:
            if effect.effect_type == "apply" and effect.recipient == "enemy":
                if effect.potency_delta is not None:
                    supplies.setdefault((effect.mechanic, "potency"), []).append((owner, effect))
                if effect.count_delta is not None:
                    supplies.setdefault((effect.mechanic, "count"), []).append((owner, effect))
    links = []
    for owner, effects in effects_by_owner.items():
        for effect in effects:
            for condition in effect.conditions:
                key = condition["mechanic"], condition["unit"]
                for supplier, source in supplies.get(key, []):
                    if supplier != owner:
                        links.append({"source_owner": supplier, "target_owner": owner, "mechanic": key[0], "unit": key[1],
                                      "source": source.to_dict(), "complement": effect.to_dict(), "status": "candidate",
                                      "requires_same_enemy": True, "activation": "unknown"})
    return links
