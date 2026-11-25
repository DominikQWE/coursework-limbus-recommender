from src.recommender.support_ammo_speed_eligibility import (
    assess_ammo_speed_eligibility,
)
from src.recommender.support_team_ammo_bonus import (
    assess_team_ammo_bonus,
)


def profile(status):
    return {"status": status}


def test_non_ammo_ally_blocks_slower_ammo_candidate():
    result = assess_ammo_speed_eligibility(
        identity_id="rabbit",
        team_speed_ranges={
            "rabbit": (3, 5),
            "faust": (6, 8),
        },
        ammo_profile=profile("confirmed_spend"),
    )

    assert result["fastest_status"] == "impossible"
    assert result["eligibility"] == "speed_impossible"
    assert result["activation_confirmed"] is False


def test_ammo_candidate_can_be_fastest_against_non_ammo_ally():
    result = assess_ammo_speed_eligibility(
        identity_id="rabbit",
        team_speed_ranges={
            "rabbit": (5, 8),
            "faust": (3, 6),
        },
        ammo_profile=profile("confirmed_spend"),
    )

    assert result["fastest_status"] == "possible"
    assert result["eligibility"] == "potential"
    assert result["activation_confirmed"] is False


def test_unique_ammo_not_automatically_confirmed():
    result = assess_ammo_speed_eligibility(
        identity_id="thumb",
        team_speed_ranges={
            "thumb": (6, 8),
            "faust": (2, 4),
        },
        ammo_profile=profile("unique_ammo_reference"),
    )

    assert result["eligibility"] == "ammo_unverified"
    assert result["activation_confirmed"] is False


def test_unknown_speed_does_not_prove_fastest():
    result = assess_ammo_speed_eligibility(
        identity_id="rabbit",
        team_speed_ranges={
            "rabbit": (5, 8),
            "faust": None,
        },
        ammo_profile=profile("confirmed_spend"),
    )

    assert result["fastest_status"] == "unknown"
    assert result["eligibility"] == "unknown"
    assert result["activation_confirmed"] is False
