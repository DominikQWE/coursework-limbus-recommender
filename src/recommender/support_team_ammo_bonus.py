"""
Summarize documented Ammo-compatible Support Passive
bonus candidates in an active team.

Never add together bonuses from mutually exclusive
fastest-ally targets.

These results are conditional possibilities, not
expected damage or confirmed combat activation.
"""

from src.recommender.support_ammo_speed_eligibility import (
    assess_ammo_speed_eligibility,
)
from src.recommender.support_team_speed_bonus import (
    evaluate_team_speed_bonus,
)


def assess_team_ammo_bonus(
    spec,
    team_speed_ranges: dict,
    ammo_profiles: dict,
    enemy_speed_range,
    conditions: dict,
) -> dict:
    """
    Evaluate candidates with explicit Ammo-spending
    evidence and possible fastest-ally eligibility.

    best_documented_bonus:
        Maximum conditional bonus among documented
        candidates, never their sum.

    This is not a certified upper bound across
    unverified Ammo mechanics or battle states.
    """

    if not isinstance(team_speed_ranges, dict):
        raise TypeError(
            "team_speed_ranges must be a dictionary"
        )

    if not isinstance(ammo_profiles, dict):
        raise TypeError(
            "ammo_profiles must be a dictionary"
        )

    if set(team_speed_ranges) != set(ammo_profiles):
        raise ValueError(
            "Speed and Ammo profiles must cover "
            "the same active Identity IDs"
        )

    if not team_speed_ranges:
        raise ValueError(
            "Active team cannot be empty"
        )

    candidates = []
    unverified = []
    impossible = []

    for identity_id in sorted(team_speed_ranges):
        eligibility = assess_ammo_speed_eligibility(
            identity_id=identity_id,
            team_speed_ranges=team_speed_ranges,
            ammo_profile=ammo_profiles[identity_id],
        )

        status = eligibility["eligibility"]

        if status == "speed_impossible":
            impossible.append(identity_id)
            continue

        if status != "potential":
            unverified.append(identity_id)
            continue

        effect = evaluate_team_speed_bonus(
            spec=spec,
            identity_id=identity_id,
            team_speed_ranges=team_speed_ranges,
            enemy_speed_range=enemy_speed_range,
            conditions=conditions,
        )

        candidates.append({
            "identity_id": identity_id,
            "fastest_status": eligibility["fastest_status"],
            "effect_status": effect["status"],
            "bonus_range": effect["bonus_range"],
            "activation_confirmed": False,
        })

    known_maximums = [
        item["bonus_range"][1]
        for item in candidates
        if item["effect_status"] == "evaluated"
        and item["bonus_range"] is not None
    ]

    best_documented_bonus = (
        max(known_maximums)
        if known_maximums
        else None
    )

    return {
        "candidate_effects": candidates,
        "candidate_count": len(candidates),
        "best_documented_bonus": best_documented_bonus,
        "unverified_identity_ids": unverified,
        "speed_impossible_identity_ids": impossible,
        "activation_confirmed": False,
        "aggregation_method": "maximum_not_sum",
    }
