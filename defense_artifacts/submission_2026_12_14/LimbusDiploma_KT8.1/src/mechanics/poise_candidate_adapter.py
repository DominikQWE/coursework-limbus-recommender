import re
from dataclasses import replace

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.skill_effect_candidates import COIN_BOUNDARY


SOURCE_GROUP_MAP = {
    "skills": "identity_skill",
    "defense_skills": "identity_defense_skill",
    "passives": "identity_passive",
}

TRIGGER_MAP = {
    "On Use": "on_use",
    "On Hit": "on_hit",
    "Clash Win": "clash_win",
    "Clash Lose": "clash_lose",
    "Combat Start": "combat_start",
    "Turn End": "turn_end",
    "On Crit": "on_crit",
    "Before Attack": "before_attack",
}

ROLE_MAP = {
    "ally_poise_application": ("apply", "ally"),
    "ally_poise_count_application": ("apply", "ally"),
    "ally_poise_gain_amplification": (
        "gain_amplification",
        "ally",
    ),
    "self_poise_gain_from_ally_event": ("gain", "self"),
    "self_poise_skill_gain_candidate": ("gain", "self"),
}

_COIN_POWER_THRESHOLD = re.compile(
    r"(?:If\s+)?At\s+(?P<amount>[1-9]\d*)\+\s+Poise"
    r"(?:\s+(?P<unit>Potency|Count))?(?:\s+on\s+self)?\s*,\s*"
    r"Coin\s+Power\s*\+[1-9]\d*\s*\.?",
    re.IGNORECASE,
)
_POISE_TREMOR_POTENCY_SUM = (
    r"\(\s*Poise\s+Potency\s+on\s+self\s*\+\s*Tremor\s+Potency\s+on\s+target\s*\)"
)
_COIN_POWER_POTENCY_SUM = re.compile(
    rf"At\s+(?P<amount>[1-9]\d*)\+\s*{_POISE_TREMOR_POTENCY_SUM}\s*,\s*Coin\s+Power\s*\+[1-9]\d*\s*\.?",
    re.IGNORECASE,
)
_COIN_POWER_POTENCY_SUM_SCALING = re.compile(
    rf"Coin\s+Power\s*\+(?P<bonus>[1-9]\d*)\s+for\s+every\s+(?P<step>[1-9]\d*)\s+"
    rf"{_POISE_TREMOR_POTENCY_SUM}\s*\(max\s+(?P<maximum>[1-9]\d*)\)\s*\.?",
    re.IGNORECASE,
)
_COIN_POWER_SELF_SCALING = re.compile(
    r"Coin\s+Power\s*\+(?P<bonus>[1-9]\d*)\s+for\s+every\s+(?P<step>[1-9]\d*)\s+Poise"
    r"(?:\s+(?P<unit>Potency|Count))?\s+on\s+self\s*\(max\s+(?P<maximum>[1-9]\d*)\)\s*\.?",
    re.IGNORECASE,
)


def _coin_power_condition(source_text: str, trigger: str | None) -> dict | None:
    text = COIN_BOUNDARY.sub("", source_text.strip())
    threshold = _COIN_POWER_THRESHOLD.fullmatch(text)
    if threshold is not None:
        return {
            "condition_type": "self_status_at_least",
            "mechanic": "Poise",
            "unit": (threshold["unit"] or "potency").lower(),
            "amount": int(threshold["amount"]),
        }

    scaling = _COIN_POWER_SELF_SCALING.fullmatch(text) if trigger == "on_use" else None
    if scaling is not None:
        return {
            "condition_type": "self_status_scaling",
            "mechanic": "Poise",
            "unit": (scaling["unit"] or "potency").lower(),
            "step": int(scaling["step"]),
            "bonus_per_step": int(scaling["bonus"]),
            "max_bonus": int(scaling["maximum"]),
            "evaluation_timing": None,
        }

    threshold = _COIN_POWER_POTENCY_SUM.fullmatch(text)
    scaling = _COIN_POWER_POTENCY_SUM_SCALING.fullmatch(text) if trigger == "on_use" else None
    if threshold is None and scaling is None:
        return None
    condition = {
        "operands": [
            {"mechanic": "Poise", "unit": "potency", "recipient": "self"},
            {"mechanic": "Tremor", "unit": "potency", "recipient": "target"},
        ],
        "evaluation_timing": None,
    }
    if threshold is not None:
        return {**condition, "condition_type": "status_sum_at_least", "amount": int(threshold["amount"])}
    return {
        **condition, "condition_type": "status_sum_scaling", "step": int(scaling["step"]),
        "bonus_per_step": int(scaling["bonus"]), "max_bonus": int(scaling["maximum"]),
    }


def adapt_poise_candidate(row: dict) -> MechanicEffect:
    """
    Convert one Poise candidate clause into MechanicEffect.

    This is a staging adapter, not a semantic verifier.
    A missing clause index denotes the original unsplit component.
    """

    source_key = row["source_component_key"]
    source_group = row["source_group"]
    raw_index = row["clause_index"]
    clause_index = int(raw_index) if raw_index is not None else None
    source_text = row["raw_clause_text"]
    marker = row.get("bracket_marker")
    trigger = TRIGGER_MAP.get(
        marker.strip() if isinstance(marker, str) else None
    )

    roles = set(row.get("candidate_roles") or [])

    recognized = {
        ROLE_MAP[role]
        for role in roles
        if role in ROLE_MAP
    }

    effect_type = "unknown"
    recipient = "unknown"

    if len(recognized) == 1:
        effect_type, recipient = next(iter(recognized))
    elif (
        not recognized
        and source_group in {"skills", "defense_skills"}
        and clause_index is not None
        and trigger is not None
        and not source_text.lstrip().startswith("[")
    ):
        gains, _ = inspect_poise_skill_gains(source_text)
        # Staging needs one complete action. A match within a longer skill
        # description is useful to discovery but may leave other actions out.
        if any(source_text.strip() in fragments for fragments in gains.values()):
            effect_type, recipient = "gain", "self"

    conditions = []
    conditions_status = "unparsed"
    other_value_unit = None

    if (
        effect_type == "unknown"
        and not recognized
        and source_group in {"skills", "defense_skills"}
        and clause_index is not None
    ):
        condition = _coin_power_condition(source_text, trigger)
        if condition is not None:
            effect_type, recipient = "conditional_benefit", "self"
            other_value_unit = "coin_power"
            conditions.append(condition)
            conditions_status = "parsed_candidate"

    if source_group == "passives":
        resource_requirement = (
            extract_passive_resource_requirement(source_text)
        )

        if resource_requirement is not None:
            conditions.append(resource_requirement)
            conditions_status = "parsed_candidate"

    ambiguity_notes = (
        "Poise candidate extracted using text patterns. "
        "Conditions, numerical values, target selection "
        "and mechanical semantics are not verified. "
        f"Candidate roles: {sorted(roles)}"
    )

    return MechanicEffect(
        effect_id=(
            source_key if clause_index is None else f"{source_key}:clause:{clause_index}"
        ),
        source_component_key=source_key,
        source_entity_type=SOURCE_GROUP_MAP[source_group],
        source_group=source_group,
        source_clause_index=clause_index,
        source_text=source_text,
        source_url=row.get("source_url"),
        source_snapshot_sha256=row.get("source_snapshot_sha256"),
        source_standard=row.get("source_standard"),
        target_standard=row.get("target_standard"),
        mechanic="Poise",
        effect_type=effect_type,
        recipient=recipient,
        trigger=trigger,
        potency_delta=None,
        count_delta=None,
        other_value_unit=other_value_unit,
        conditions=conditions,
        conditions_status=conditions_status,
        semantic_review_status="pending",
        target_standard_verified=False,
        mechanics_verified=False,
        ambiguity_notes=ambiguity_notes,
    )



def split_poise_candidate(row: dict) -> list[MechanicEffect]:
    """
    Conservatively split an explicitly recognized compound clause.

    Unrecognized descriptions remain one candidate.
    No numerical mechanic is marked verified.
    """
    original = adapt_poise_candidate(row)

    text = original.source_text


    pattern = re.compile(
        r"\bIf the affected ally is from the "
        r"Blade Lineage,\s*apply\s+\+?\d+\s+"
        r"additional Poise(?: Count)?\b",
        re.IGNORECASE,
    )


    matches = list(pattern.finditer(text))

    if len(matches) != 1:
        return [original]

    match = matches[0]
    base_text = text[:match.start()].strip()
    bonus_text = text[match.start():match.end()].strip()
    trailing_text = text[match.end():].strip()

    if not base_text or trailing_text:
        return [original]

    if original.effect_type != "apply":
        return [original]

    if original.recipient != "ally":
        return [original]


    target_info = extract_poise_target_selector(base_text)

    if target_info is None:
        return [original]

    selector = (
        f"{target_info['selection']}:"
        f"{target_info['compared_stat']}:"
        f"{target_info['target_count']}"
    )
    shared_conditions = list(original.conditions)
    if target_info["excludes_source"]:
        shared_conditions.append(
            {"subject": "recipient_is_source", "operator": "equals", "value": False}
        )

    base = replace(
        original,
        effect_id=f"{original.effect_id}:base",
        source_text=base_text,
        recipient_selector=selector,
        conditions=shared_conditions,
        conditions_status="parsed_candidate" if shared_conditions else original.conditions_status,
        ambiguity_notes=(
            "Base clause extracted from a compound effect. "
            "Target selection and numerical mechanics "
            "remain unverified."
        ),
    )

    bonus = replace(
        original,
        effect_id=f"{original.effect_id}:bonus:1",
        source_text=bonus_text,
        recipient_selector=selector,
        conditions=[
            *shared_conditions,
            {
                "subject": "recipient_faction",
                "operator": "equals",
                "value": "Blade Lineage",
            }
        ],
        conditions_status="parsed_candidate",
        ambiguity_notes=(
            "Conditional bonus extracted from the "
            "same source clause. Numeric values and "
            "mechanics remain unverified."
        ),
    )

    return [base, bonus]



def extract_poise_target_selector(source_text: str) -> dict | None:
    """
    Extract a narrowly recognized Poise ally-targeting pattern.

    Returns candidate target-selection data, not verified
    game mechanics. Unknown patterns return None.
    """
    pattern = re.compile(
        r"\bTo\s+(?P<count>1|2)\s+(?P<other>other\s+)?all(?:y|ies)\s+that\s+"
        r"either\s+ha(?:s|ve)\s+no\s+Poise\s+"
        r"or\s+ha(?:s|ve)\s+the\s+least\s+Poise"
        r"(?:\s+(?P<stat>Potency|Count))?",
        re.IGNORECASE,
    )

    match = pattern.search(source_text)

    if not match:
        return None

    return {
        "recipient": "ally",
        "target_count": int(match["count"]),
        "excludes_source": True if match["other"] else None,
        "selection": "no_poise_or_least",
        "compared_stat": (
            match["stat"].lower()
            if match["stat"]
            else "unspecified"
        ),
        "verification_status": "parsed_candidate",
    }



def extract_passive_resource_requirement(
    source_text: str,
) -> dict | None:
    """
    Extract a candidate passive resource requirement.

    Supports explicitly marked Pride Res / Owned.
    Does not verify activation semantics.
    """
    pattern = re.compile(
        r"\b(Pride)\s*x\s*(\d+)\s*(Res|Owned)\b",
        re.IGNORECASE,
    )

    match = pattern.search(source_text)

    if not match:
        return None

    sin = match.group(1).lower()
    amount = int(match.group(2))
    mode = match.group(3).lower()

    return {
        "condition_type": (
            "sin_resonance"
            if mode == "res"
            else "sin_resources_owned"
        ),
        "sin": sin,
        "required_amount": amount,
        "source_fragment": match.group(0),
        "verification_status": "parsed_candidate",
    }


def extract_nightly_stroll_potency_bonus(source_text: str) -> int | None:
    """Read the bonus from supported Nightly Stroll candidate text."""
    match = re.search(
        r"\bSupport\s+Nightly Stroll\b.*?\b1 ally that has the least Poise "
        r"gains (\d+) more Poise Potency when gaining Poise Potency "
        r"using its own Skill or Coin effects\s*"
        r"\([^)]*\bdoes not apply to allies that do not have Poise\s*\)",
        source_text,
        re.IGNORECASE | re.DOTALL,
    )
    return int(match.group(1)) if match else None


def inspect_poise_skill_gains(source_text: str) -> tuple[dict[str, list[str]], bool]:
    """Return explicit self-gains and flag unresolved text or linked skills."""
    pattern = re.compile(
        r"(?:^|\[(?:On (?:Use|Hit|Crit)|Heads Hit|Tails Hit|Clash Win|Clash Lose)\])"
        r"\s*Gain\s+\+?[1-9]\d*\s+Poise\b(?:\s+(Count|Potency)\b)?"
        r"\s*(?:(?:\d+\s*)?\.\s*)?(?=\[|$)",
        re.IGNORECASE,
    )
    gains: dict[str, list[str]] = {}
    for match in pattern.finditer(source_text):
        unit = "poise_count" if (match.group(1) or "").casefold() == "count" else "poise_potency"
        gains.setdefault(unit, []).append(match.group(0).strip())
    unresolved = bool(re.search(
        r"\b(?:Poise|unknown_from_source|unknown from source)\b"
        r"|\b(?:use|activate|trigger|replace)\s+[^.\[\]]*?\bskill\b",
        pattern.sub("", source_text),
        re.IGNORECASE,
    ))
    return gains, unresolved


def describe_poise_support_rule(passive_name: str, source_text: str) -> dict | None:
    """Describe only the two source-wording patterns used for discovery."""
    if passive_name == "Nightly Stroll" and extract_nightly_stroll_potency_bonus(source_text) is not None:
        return {
            "required_gain_unit": "poise_potency",
            "recipient_selector": "least_poise",
            "requires_existing_poise": True,
        }
    if passive_name == "Bestow" and re.search(
        r"\b1 ally that has the highest SP gains \+?[1-9]\d* more "
        r"Poise Count from Skills? effects\b",
        source_text,
        re.IGNORECASE,
    ):
        return {
            "required_gain_unit": "poise_count",
            "recipient_selector": "highest_sp",
            "requires_existing_poise": None,
        }
    return None


def extract_activation_limit(source_text: str) -> dict | None:
    """
    Extract an explicitly stated activation limit.

    The activation period and reset conditions
    remain unknown until mechanically verified.
    """
    pattern = re.compile(
        r"\bmax\s+(\d+)\s+times?\b",
        re.IGNORECASE,
    )

    matches = list(pattern.finditer(source_text))

    if len(matches) != 1:
        return None

    match = matches[0]

    return {
        "condition_type": "activation_limit",
        "max_activations": int(match.group(1)),
        "reset_scope": "unknown",
        "source_fragment": match.group(0),
        "verification_status": "parsed_candidate",
    }
