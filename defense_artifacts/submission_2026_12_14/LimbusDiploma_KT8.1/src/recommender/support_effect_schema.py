"""
Structured representation of Support Passive effects.

This module stores effect parameters but does not
calculate activation probabilities or team scores.
"""

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class SupportEffectSpec:
    """Immutable specification of a numeric Support Passive."""

    effect_tag: str
    variable: str
    coefficient: float
    maximum_value: float
    minimum_threshold: int
    required_conditions: tuple[str, ...]
    target: str
    unit: str

    def __post_init__(self) -> None:
        # Validate textual fields.
        for field_name in (
            "effect_tag",
            "variable",
            "target",
            "unit",
        ):
            value = getattr(self, field_name)

            if not isinstance(value, str):
                raise TypeError(
                    f"{field_name} must be a string"
                )

            if not value.strip():
                raise ValueError(
                    f"{field_name} cannot be empty"
                )

        # Validate numeric parameters.
        for field_name in (
            "coefficient",
            "maximum_value",
        ):
            value = getattr(self, field_name)

            if isinstance(value, bool) or not isinstance(
                value, (int, float)
            ):
                raise TypeError(
                    f"{field_name} must be numeric"
                )

            if not isfinite(value):
                raise ValueError(
                    f"{field_name} must be finite"
                )

            if value < 0:
                raise ValueError(
                    f"{field_name} cannot be negative"
                )

        if (
            isinstance(self.minimum_threshold, bool)
            or not isinstance(self.minimum_threshold, int)
        ):
            raise TypeError(
                "minimum_threshold must be an integer"
            )

        if self.minimum_threshold < 0:
            raise ValueError(
                "minimum_threshold cannot be negative"
            )

        # Accept lists from dictionaries and JSON while
        # preserving immutable internal representation.
        conditions = self.required_conditions

        if not isinstance(conditions, (tuple, list)):
            raise TypeError(
                "required_conditions must be a tuple or list"
            )

        if not all(
            isinstance(item, str) and item.strip()
            for item in conditions
        ):
            raise ValueError(
                "required_conditions must contain "
                "nonempty strings"
            )

        object.__setattr__(
            self,
            "required_conditions",
            tuple(conditions),
        )

    def to_dict(self) -> dict:
        """Return a JSON-compatible representation."""
        return {
            "effect_tag": self.effect_tag,
            "variable": self.variable,
            "coefficient": float(self.coefficient),
            "maximum_value": float(self.maximum_value),
            "minimum_threshold": self.minimum_threshold,
            "required_conditions": list(
                self.required_conditions
            ),
            "target": self.target,
            "unit": self.unit,
        }
