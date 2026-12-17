"""
Evaluate Speed-based Support Passive damage bonuses
with active-team Speed constraints.

Results are possible bounds for a specified scenario,
not activation probabilities or expected damage.

Ties are treated as potentially eligible, not as
guaranteed selection of the target ally.
"""

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)
from src.recommender.support_fastest_ally import (
    assess_fastest_ally,
)
from src.recommender.support_speed_scenarios import (
    evaluate_speed_bonus_range,
    _validate_speed_range,
)


def evaluate_team_speed_bonus(
    spec: SupportEffectSpec,
    identity_id: str,
    team_speed_ranges: dict,
    enemy_speed_range: tuple[int, int] | None,
    conditions: dict[str, bool],
) -> dict:
    """
    Evaluate possible bonus bounds for one active ally.

    The ally must be eligible to be the fastest member
    of the supplied active team.

    For a possibly-fastest ally, remove Speed values
    below the largest minimum Speed of other allies.

    The bonus range is conditional on the ally actually
    being selected by the passive targeting rule.
    """

    if not isinstance(spec, SupportEffectSpec):
        raise TypeError(
            "spec must be SupportEffectSpec"
        )

    if (
        spec.effect_tag != "damage_bonus"
        or spec.variable != "speed_difference"
        or spec.unit != "percent"
        or spec.target != "fastest_ally"
    ):
        raise ValueError(
            "Unsupported team Speed effect specification"
        )

    if not isinstance(conditions, dict):
        raise TypeError(
            "conditions must be a dictionary"
        )

    fastest = assess_fastest_ally(
        identity_id,
        team_speed_ranges,
    )

    result = {
        "status": "unknown",
        "fastest_status": fastest["status"],
        "conditional_ally_speed_range": None,
        "speed_difference_range": None,
        "bonus_range": None,
    }

    if fastest["status"] == "unknown":
        return result

    # Validate the supplied enemy interval even when
    # the ally cannot be the fastest.
    if enemy_speed_range is None:
        return result

    enemy_range = _validate_speed_range(
        enemy_speed_range,
        "enemy_speed_range",
    )

    if fastest["status"] == "impossible":
        return {
            **result,
            "status": "evaluated",
            "bonus_range": (0.0, 0.0),
        }

    ally_range = _validate_speed_range(
        team_speed_ranges[identity_id],
        "ally_speed_range",
    )

    ally_min, ally_max = ally_range

    other_minimums = [
        _validate_speed_range(
            speed_range,
            member_id,
        )[0]
        for member_id, speed_range
        in team_speed_ranges.items()
        if member_id != identity_id
    ]

    # To have any chance of being the fastest,
    # this ally must at least tie the largest
    # minimum Speed of the other active allies.
    conditional_min = max(
        [ally_min] + other_minimums
    )

    conditional_range = (
        conditional_min,
        ally_max,
    )

    result["conditional_ally_speed_range"] = (
        conditional_range
    )

    # Reuse the existing validated formula evaluator.
    bonus_result = evaluate_speed_bonus_range(
        spec=spec,
        ally_speed_range=conditional_range,
        enemy_speed_range=enemy_range,
        conditions=conditions,
    )

    result["status"] = bonus_result["status"]
    result["speed_difference_range"] = (
        bonus_result["speed_difference_range"]
    )
    result["bonus_range"] = (
        bonus_result["bonus_range"]
    )

    return result
