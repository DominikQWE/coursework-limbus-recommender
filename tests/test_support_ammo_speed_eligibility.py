import pytest

from src.recommender.support_ammo_speed_eligibility import (
    assess_ammo_speed_eligibility,
)


def make_ammo_profile(status):
    return {
        "status": status,
        "confirmed_spend_skills": (
            [1, 2] if status == "confirmed_spend" else []
        ),
        "unique_ammo_skills": (
            [3] if status == "unique_ammo_reference" else []
        ),
        "unknown_skills": [],
        "has_explicit_ammo_spend": (
            status == "confirmed_spend"
        ),
    }


def test_possible_fastest_with_confirmed_spend():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (4, 8),
            "ally_b": (3, 7),
        },
        ammo_profile=make_ammo_profile("confirmed_spend"),
    )

    assert result["eligibility"] == "potential"
    assert result["fastest_status"] == "possible"
    assert result["ammo_status"] == "confirmed_spend"
    assert result["activation_confirmed"] is False


def test_guaranteed_fastest_with_confirmed_spend():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (7, 8),
            "ally_b": (2, 5),
        },
        ammo_profile=make_ammo_profile("confirmed_spend"),
    )

    assert result["eligibility"] == "potential"
    assert result["fastest_status"] == "guaranteed_unique"
    assert result["activation_confirmed"] is False


def test_speed_impossible_even_with_ammo():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (1, 4),
            "ally_b": (5, 7),
        },
        ammo_profile=make_ammo_profile("confirmed_spend"),
    )

    assert result["eligibility"] == "speed_impossible"
    assert result["activation_confirmed"] is False


def test_unique_ammo_not_assumed_compatible():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (4, 8),
            "ally_b": (3, 7),
        },
        ammo_profile=make_ammo_profile("unique_ammo_reference"),
    )

    assert result["eligibility"] == "ammo_unverified"
    assert result["activation_confirmed"] is False


def test_no_ammo_mention_not_treated_as_incompatible():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (4, 8),
            "ally_b": (3, 7),
        },
        ammo_profile=make_ammo_profile("not_observed"),
    )

    assert result["eligibility"] == "ammo_unverified"
    assert result["activation_confirmed"] is False


def test_unknown_speed():
    result = assess_ammo_speed_eligibility(
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (4, 8),
            "ally_b": None,
        },
        ammo_profile=make_ammo_profile("confirmed_spend"),
    )

    assert result["eligibility"] == "unknown"
    assert result["activation_confirmed"] is False


def test_invalid_profile_rejected():
    with pytest.raises(ValueError):
        assess_ammo_speed_eligibility(
            identity_id="ally_a",
            team_speed_ranges={
                "ally_a": (4, 8),
                "ally_b": (3, 7),
            },
            ammo_profile={"status": "invented_status"},
        )
