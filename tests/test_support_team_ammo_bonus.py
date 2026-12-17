import pytest

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)
from src.recommender.support_team_ammo_bonus import (
    assess_team_ammo_bonus,
)


def make_spec():
    return SupportEffectSpec(
        effect_tag="damage_bonus",
        variable="speed_difference",
        coefficient=3.0,
        maximum_value=15.0,
        minimum_threshold=3,
        required_conditions=(
            "uses_ammo_skill",
            "has_ammo_status",
        ),
        target="fastest_ally",
        unit="percent",
    )


def profile(status):
    return {"status": status}


READY = {
    "uses_ammo_skill": True,
    "has_ammo_status": True,
}


def test_two_candidates_not_summed():
    result = assess_team_ammo_bonus(
        spec=make_spec(),
        team_speed_ranges={
            "rabbit": (3, 7),
            "ishmael": (2, 6),
        },
        ammo_profiles={
            "rabbit": profile("confirmed_spend"),
            "ishmael": profile("confirmed_spend"),
        },
        enemy_speed_range=(1, 2),
        conditions=READY,
    )

    assert result["candidate_count"] == 2
    assert result["best_documented_bonus"] == 15.0
    assert result["aggregation_method"] == "maximum_not_sum"
    assert result["activation_confirmed"] is False


def test_non_ammo_ally_not_counted_as_candidate():
    result = assess_team_ammo_bonus(
        spec=make_spec(),
        team_speed_ranges={
            "rabbit": (3, 7),
            "faust": (4, 8),
        },
        ammo_profiles={
            "rabbit": profile("confirmed_spend"),
            "faust": profile("not_observed"),
        },
        enemy_speed_range=(1, 2),
        conditions=READY,
    )

    assert result["candidate_count"] == 1
    assert result["unverified_identity_ids"] == ["faust"]
    assert result["best_documented_bonus"] == 15.0


def test_impossible_ammo_target_excluded():
    result = assess_team_ammo_bonus(
        spec=make_spec(),
        team_speed_ranges={
            "rabbit": (1, 4),
            "faust": (5, 8),
        },
        ammo_profiles={
            "rabbit": profile("confirmed_spend"),
            "faust": profile("not_observed"),
        },
        enemy_speed_range=(1, 2),
        conditions=READY,
    )

    assert result["candidate_count"] == 0
    assert result["best_documented_bonus"] is None
    assert result["speed_impossible_identity_ids"] == [
        "rabbit"
    ]


def test_unknown_combat_ammo_not_confirmed():
    result = assess_team_ammo_bonus(
        spec=make_spec(),
        team_speed_ranges={
            "rabbit": (5, 7),
            "faust": (2, 4),
        },
        ammo_profiles={
            "rabbit": profile("confirmed_spend"),
            "faust": profile("not_observed"),
        },
        enemy_speed_range=(1, 2),
        conditions={"uses_ammo_skill": True},
    )

    assert result["candidate_count"] == 1
    assert result["best_documented_bonus"] is None
    assert result["candidate_effects"][0][
        "effect_status"
    ] == "unknown"


def test_mismatched_profiles_rejected():
    with pytest.raises(ValueError):
        assess_team_ammo_bonus(
            spec=make_spec(),
            team_speed_ranges={"rabbit": (3, 7)},
            ammo_profiles={"other": profile("confirmed_spend")},
            enemy_speed_range=(1, 2),
            conditions=READY,
        )
