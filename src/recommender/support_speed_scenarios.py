"""
Evaluate possible numeric Support Passive bonuses
over ally and enemy Speed ranges.

No probability distribution is assumed.
Results describe possible bounds, not expected damage.
"""

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)

from src.recommender.support_effect_evaluator import (
    evaluate_support_effect,
)


def _validate_speed_range(value, name):
    """Validate an inclusive integer Speed interval."""

    if not isinstance(value, (tuple, list)):
        raise ValueError(
            f"{name} must be a pair of integers"
        )

    if len(value) != 2:
        raise ValueError(
            f"{name} must contain exactly two values"
        )

    minimum, maximum = value

    if (
        isinstance(minimum, bool)
        or isinstance(maximum, bool)
        or not isinstance(minimum, int)
        or not isinstance(maximum, int)
    ):
        raise ValueError(
            f"{name} must contain integers"
        )

    if minimum < 0 or maximum < 0:
        raise ValueError(
            f"{name} cannot contain negative Speed"
        )

    if minimum > maximum:
        raise ValueError(
            f"{name} minimum exceeds maximum"
        )

    return minimum, maximum


def evaluate_speed_bonus_range(
    spec: SupportEffectSpec,
    ally_speed_range: tuple[int, int] | None,
    enemy_speed_range: tuple[int, int] | None,
    conditions: dict[str, bool],
) -> dict:
    """
    Calculate the minimum and maximum possible bonus.

    The ally is the recipient of the Support Passive,
    not necessarily the Identity providing that passive.

    Unknown ranges or required conditions produce
    status='unknown'.

    The result does not establish activation probability.
    """

    if not isinstance(spec, SupportEffectSpec):
        raise TypeError(
            "spec must be SupportEffectSpec"
        )

    if not isinstance(conditions, dict):
        raise TypeError(
            "conditions must be a dictionary"
        )

    if (
        spec.effect_tag != "damage_bonus"
        or spec.variable != "speed_difference"
        or spec.unit != "percent"
    ):
        raise ValueError(
            "Unsupported Speed effect specification"
        )

    result = {
        "status": "unknown",
        "speed_difference_range": None,
        "bonus_range": None,
    }

    if ally_speed_range is None or enemy_speed_range is None:
        return result

    ally_min, ally_max = _validate_speed_range(
        ally_speed_range,
        "ally_speed_range",
    )

    enemy_min, enemy_max = _validate_speed_range(
        enemy_speed_range,
        "enemy_speed_range",
    )

    missing_conditions = [
        name
        for name in spec.required_conditions
        if name not in conditions
    ]

    if missing_conditions:
        return result

    for name in spec.required_conditions:
        if not isinstance(conditions[name], bool):
            raise ValueError(
                f"Condition {name} must be boolean"
            )

    minimum_difference = ally_min - enemy_max
    maximum_difference = ally_max - enemy_min

    difference_range = (
        minimum_difference,
        maximum_difference,
    )

    # If an activation condition is false,
    # the bonus is zero for the entire scenario.
    if not all(
        conditions[name]
        for name in spec.required_conditions
    ):
        return {
            "status": "evaluated",
            "speed_difference_range": difference_range,
            "bonus_range": (0.0, 0.0),
        }

    # evaluate_support_effect currently accepts
    # nonnegative speed differences. A nonpositive
    # difference cannot activate this positive-
    # threshold Speed bonus.
    def bonus_at_difference(difference):
        if difference < 0:
            return 0.0

        return evaluate_support_effect(
            spec=spec,
            variables={
                "speed_difference": difference,
            },
            conditions=conditions,
        )

    minimum_bonus = bonus_at_difference(
        minimum_difference
    )

    maximum_bonus = bonus_at_difference(
        maximum_difference
    )

    return {
        "status": "evaluated",
        "speed_difference_range": difference_range,
        "bonus_range": (
            float(minimum_bonus),
            float(maximum_bonus),
        ),
    }
