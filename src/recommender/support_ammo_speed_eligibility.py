"""
Assess potential compatibility with a Speed- and
Ammo-dependent Support Passive.

Uses static Identity data only.

This module does not confirm combat activation,
current Ammo status, or actual turn Speed.
"""

from src.recommender.support_fastest_ally import (
    assess_fastest_ally,
)


VALID_AMMO_STATUSES = {
    "confirmed_spend",
    "unique_ammo_reference",
    "unknown",
    "not_observed",
}


def assess_ammo_speed_eligibility(
    identity_id: str,
    team_speed_ranges: dict,
    ammo_profile: dict,
) -> dict:
    """
    Combine fastest-ally eligibility with Ammo evidence.

    Eligibility values:
        potential:
            The ally can be fastest and has an
            explicit 'Spend N Ammo' instruction.

        speed_impossible:
            Another ally must be faster based
            on the supplied base Speed intervals.

        ammo_unverified:
            Ammo spending compatibility has
            not been established from skill text.

        unknown:
            Required Speed data is unavailable.

    None of these statuses confirms activation.
    """

    if not isinstance(ammo_profile, dict):
        raise TypeError(
            "ammo_profile must be a dictionary"
        )

    ammo_status = ammo_profile.get("status")

    if ammo_status not in VALID_AMMO_STATUSES:
        raise ValueError(
            f"Invalid Ammo profile status: {ammo_status!r}"
        )

    fastest = assess_fastest_ally(
        identity_id=identity_id,
        team_speed_ranges=team_speed_ranges,
    )

    fastest_status = fastest["status"]

    if fastest_status == "unknown":
        eligibility = "unknown"

    elif fastest_status == "impossible":
        eligibility = "speed_impossible"

    elif ammo_status == "confirmed_spend":
        eligibility = "potential"

    else:
        eligibility = "ammo_unverified"

    return {
        "identity_id": identity_id,
        "eligibility": eligibility,
        "fastest_status": fastest_status,
        "ammo_status": ammo_status,
        "activation_confirmed": False,
    }
