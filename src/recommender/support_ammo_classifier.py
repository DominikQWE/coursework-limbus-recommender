"""
Conservative classification of Ammo mechanics
in individual Identity skill descriptions.

The classifier detects textual evidence only.
It does not confirm current combat Ammo state
or activation of a Support Passive.
"""

import re


EXPLICIT_AMMO_SPEND = re.compile(
    r"\bspend\s+\d+\s+ammo\b",
    flags=re.IGNORECASE,
)

UNIQUE_AMMO = re.compile(
    r"\bunique\s+ammo\b",
    flags=re.IGNORECASE,
)

AMMO_REFERENCE = re.compile(
    r"\bammo\b|\bbullet\b",
    flags=re.IGNORECASE,
)


def classify_ammo_skill(
    skill_text: str,
) -> dict:
    """
    Classify Ammo-related textual evidence.

    Status:
        confirmed_spend:
            Explicit 'Spend N Ammo' instruction found.

        unique_ammo_reference:
            Unique Ammo is mentioned, but standard
            Ammo spending is not confirmed.

        unknown:
            Ammo/Bullet is mentioned without
            sufficient evidence of a spend action.

        not_observed:
            No Ammo/Bullet reference detected.

    The result must not be interpreted as a
    probability or current battle-state condition.
    """

    if not isinstance(skill_text, str):
        raise TypeError(
            "skill_text must be a string"
        )

    text = skill_text.strip()

    explicit_spend = bool(
        EXPLICIT_AMMO_SPEND.search(text)
    )

    unique_ammo = bool(
        UNIQUE_AMMO.search(text)
    )

    ammo_reference = bool(
        AMMO_REFERENCE.search(text)
    )

    if explicit_spend:
        status = "confirmed_spend"

    elif unique_ammo:
        status = "unique_ammo_reference"

    elif ammo_reference:
        status = "unknown"

    else:
        status = "not_observed"

    return {
        "status": status,
        "explicit_ammo_spend": explicit_spend,
        "unique_ammo_reference": unique_ammo,
    }
