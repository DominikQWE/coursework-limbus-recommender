"""
Assess whether an active Identity can be the fastest ally.

Uses base Speed intervals only.
Does not model combat modifiers, probabilities,
or tie-breaking rules.
"""

from numbers import Integral


def _validate_range(value, identity_id):
    """Validate an inclusive Speed interval."""

    if value is None:
        return None

    if (
        not isinstance(value, (tuple, list))
        or len(value) != 2
    ):
        raise ValueError(
            f"Invalid Speed range for {identity_id}"
        )

    minimum, maximum = value

    if any(
        isinstance(number, bool)
        or not isinstance(number, Integral)
        for number in (minimum, maximum)
    ):
        raise ValueError(
            f"Speed must contain integers: {identity_id}"
        )

    if minimum < 0 or maximum < 0:
        raise ValueError(
            f"Negative Speed: {identity_id}"
        )

    if minimum > maximum:
        raise ValueError(
            f"Speed minimum exceeds maximum: {identity_id}"
        )

    return (int(minimum), int(maximum))


def assess_fastest_ally(
    identity_id: str,
    team_speed_ranges: dict,
) -> dict:
    """
    Assess fastest-ally eligibility from Speed ranges.

    guaranteed_unique:
        Target minimum exceeds every other maximum.

    impossible:
        At least one other minimum exceeds target maximum.

    possible:
        Target can tie or exceed every other ally
        in at least one combination of base Speeds.

    unknown:
        At least one required Speed range is unavailable.

    Being tied for fastest is not a guarantee that
    a passive targeting rule will select this ally.
    """

    if not isinstance(identity_id, str) or not identity_id:
        raise ValueError(
            "identity_id must be a nonempty string"
        )

    if not isinstance(team_speed_ranges, dict):
        raise TypeError(
            "team_speed_ranges must be a dictionary"
        )

    if identity_id not in team_speed_ranges:
        raise ValueError(
            f"Identity not in active team: {identity_id}"
        )

    validated = {
        member_id: _validate_range(speed_range, member_id)
        for member_id, speed_range
        in team_speed_ranges.items()
    }

    if any(value is None for value in validated.values()):
        return {
            "status": "unknown",
            "can_be_fastest": None,
        }

    target_min, target_max = validated[identity_id]

    others = [
        speed_range
        for member_id, speed_range in validated.items()
        if member_id != identity_id
    ]

    if all(
        target_min > other_max
        for _, other_max in others
    ):
        return {
            "status": "guaranteed_unique",
            "can_be_fastest": True,
        }

    if any(
        other_min > target_max
        for other_min, _ in others
    ):
        return {
            "status": "impossible",
            "can_be_fastest": False,
        }

    return {
        "status": "possible",
        "can_be_fastest": True,
    }
