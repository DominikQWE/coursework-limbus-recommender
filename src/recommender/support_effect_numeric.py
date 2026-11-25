"""
Deterministic numeric calculations for Support Passive effects.

All returned damage bonuses are percentage points.
For example, 15.0 means +15% damage.

This module does not estimate activation probabilities
or modify the existing recommendation score.
"""


def _validate_nonnegative_integer(value, name: str) -> None:
    """Validate a nonnegative integer game parameter."""
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(
            f"{name} must be an integer, got {type(value).__name__}"
        )

    if value < 0:
        raise ValueError(
            f"{name} cannot be negative: {value}"
        )


def deathrites_damage_bonus(
    deathrites_types: int,
) -> float:
    """
    Return the Lord of Hongyuan Hong Lu damage bonus.

    Formula:
        min(deathrites_types * 3, 15)

    The result is expressed in percentage points.
    """
    _validate_nonnegative_integer(
        deathrites_types,
        "deathrites_types",
    )

    return float(min(deathrites_types * 3, 15))


def speed_difference_damage_bonus(
    speed_difference: int,
    minimum_difference: int = 0,
    condition_met: bool = True,
) -> float:
    """
    Calculate a damage bonus based on Speed difference.

    Formula:
        min(speed_difference * 3, 15)

    minimum_difference:
        Optional activation threshold.
        For Thumb East Capo IIII Meursault, use 3.

    condition_met:
        Whether external conditions such as the required
        Ammo-related skill usage are satisfied.

    This is a deterministic calculation, not a probability.
    """
    _validate_nonnegative_integer(
        speed_difference,
        "speed_difference",
    )

    _validate_nonnegative_integer(
        minimum_difference,
        "minimum_difference",
    )

    if not isinstance(condition_met, bool):
        raise TypeError(
            "condition_met must be a boolean"
        )

    if not condition_met:
        return 0.0

    if speed_difference < minimum_difference:
        return 0.0

    return float(min(speed_difference * 3, 15))
