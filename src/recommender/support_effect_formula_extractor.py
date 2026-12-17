"""
Extract supported numeric formulas from Support Passive text.

Only explicitly recognized formula structures are parsed.
Unsupported or incomplete formulas return None.

This module does not calculate team scores or infer
activation probabilities.
"""

import re

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)


DEATHRITES_FORMULA = re.compile(
    r"\bDeal\s+\+\(\s*"
    r"types\s+of\s+Deathrites\s+on\s+target"
    r"\s*[x?*]\s*(\d+(?:\.\d+)?)"
    r"\s*\)\s*%\s+damage\b",
    flags=re.IGNORECASE,
)

SPEED_FORMULA = re.compile(
    r"\bdeal\s+\+\(\s*"
    r"Speed\s+difference\s*[x?*]\s*"
    r"(\d+(?:\.\d+)?)"
    r"\s*\)\s*%\s+(?:more\s+)?damage\b",
    flags=re.IGNORECASE,
)

SPEED_THRESHOLD = re.compile(
    r"\bSpeed\s+is\s+faster"
    r"(?:\s+than\s+the\s+target['\u2019]s)?"
    r"\s+by\s+(\d+)\s+or\s+more\b",
    flags=re.IGNORECASE,
)

MAXIMUM = re.compile(
    r"\bmax\s+(\d+(?:\.\d+)?)\s*%",
    flags=re.IGNORECASE,
)


def _extract_maximum(text: str, formula_end: int):
    """
    Find a maximum value after a matched formula.

    Restrict the search to nearby text to reduce
    accidental matches with unrelated effects.
    """
    suffix = text[formula_end:formula_end + 120]

    match = MAXIMUM.search(suffix)

    if match is None:
        return None

    return float(match.group(1))


def extract_numeric_support_effect(
    effect_text: str,
) -> SupportEffectSpec | None:
    """
    Extract one supported numeric damage bonus formula.

    Returns SupportEffectSpec if the structure is
    recognized, otherwise None.

    The returned specification does not guarantee
    that the passive will activate in battle.
    """

    if not isinstance(effect_text, str):
        raise TypeError(
            "effect_text must be a string"
        )

    text = effect_text.strip()

    if not text:
        return None

    deathrites = DEATHRITES_FORMULA.search(text)
    speed = SPEED_FORMULA.search(text)

    # Avoid silently choosing between multiple
    # different recognized formulas.
    if deathrites and speed:
        return None

    if deathrites:
        maximum = _extract_maximum(
            text,
            deathrites.end(),
        )

        if maximum is None:
            return None

        return SupportEffectSpec(
            effect_tag="damage_bonus",
            variable="deathrites_types",
            coefficient=float(deathrites.group(1)),
            maximum_value=maximum,
            minimum_threshold=0,
            required_conditions=(),
            target="lowest_hp_percentage_ally",
            unit="percent",
        )

    if speed:
        maximum = _extract_maximum(
            text,
            speed.end(),
        )

        if maximum is None:
            return None

        # For this supported formula, the minimum
        # Speed requirement must be explicit.
        prefix = text[:speed.start()]
        threshold_matches = list(
            SPEED_THRESHOLD.finditer(prefix)
        )

        if not threshold_matches:
            return None

        minimum = int(
            threshold_matches[-1].group(1)
        )

        conditions = ()

        # The real Thumb passive has additional
        # Ammo-related activation requirements.
        # Only extract them when both are identifiable.
        spends_ammo = bool(
            re.search(
                r"\bskill\s+that\s+spends\s+Ammo\b",
                prefix,
                flags=re.IGNORECASE,
            )
        )

        requires_ammo_status = bool(
            re.search(
                r"\blacks\s+the\s+Ammo\b",
                text,
                flags=re.IGNORECASE,
            )
        )

        if spends_ammo != requires_ammo_status:
            # Incomplete representation of Ammo
            # restrictions requires manual review.
            return None

        if spends_ammo:
            conditions = (
                "uses_ammo_skill",
                "has_ammo_status",
            )

        target = (
            "fastest_ally"
            if re.search(
                r"\bally\s+with\s+the\s+fastest\s+Speed\b",
                prefix,
                flags=re.IGNORECASE,
            )
            else "ally"
        )

        return SupportEffectSpec(
            effect_tag="damage_bonus",
            variable="speed_difference",
            coefficient=float(speed.group(1)),
            maximum_value=maximum,
            minimum_threshold=minimum,
            required_conditions=conditions,
            target=target,
            unit="percent",
        )

    return None
