"""
Evaluate structured Support Passive effects.

Supported formula variables:
- speed_difference
- deathrites_types

Results are deterministic percentage-point bonuses.
Activation probabilities are not estimated.
"""

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)


SUPPORTED_VARIABLES = frozenset({
    "speed_difference",
    "deathrites_types",
})


def evaluate_support_effect(
    spec: SupportEffectSpec,
    variables: dict[str, int],
    conditions: dict[str, bool],
) -> float:
    """
    Evaluate a numeric Support Passive specification.

    Returns a bonus in percentage points.

    Unknown variables or missing activation conditions
    raise errors rather than producing guessed values.
    """

    if not isinstance(spec, SupportEffectSpec):
        raise TypeError(
            "spec must be a SupportEffectSpec"
        )

    if not isinstance(variables, dict):
        raise TypeError(
            "variables must be a dictionary"
        )

    if not isinstance(conditions, dict):
        raise TypeError(
            "conditions must be a dictionary"
        )

    if (
        spec.effect_tag != "damage_bonus"
        or spec.variable not in SUPPORTED_VARIABLES
        or spec.unit != "percent"
    ):
        raise ValueError(
            "Unsupported effect specification: "
            f"{spec.effect_tag}/{spec.variable}/{spec.unit}"
        )

    if spec.variable not in variables:
        raise ValueError(
            f"Missing required variable: {spec.variable}"
        )

    value = variables[spec.variable]

    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(
            f"{spec.variable} must be an integer"
        )

    if value < 0:
        raise ValueError(
            f"{spec.variable} cannot be negative"
        )

    # Validate all required conditions before evaluation.
    for condition_name in spec.required_conditions:
        if condition_name not in conditions:
            raise ValueError(
                f"Missing required condition: {condition_name}"
            )

        condition_value = conditions[condition_name]

        if not isinstance(condition_value, bool):
            raise TypeError(
                f"{condition_name} must be a boolean"
            )

    # A known unmet condition disables the effect.
    if not all(
        conditions[name]
        for name in spec.required_conditions
    ):
        return 0.0

    # Check minimum activation threshold.
    if value < spec.minimum_threshold:
        return 0.0

    # Use parameters stored in the specification.
    raw_bonus = value * spec.coefficient

    return float(
        min(raw_bonus, spec.maximum_value)
    )
