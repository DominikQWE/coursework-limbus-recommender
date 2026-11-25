from src.recommender.support_effect_schema import SupportEffectSpec
from src.recommender.support_team_speed_bonus import (
    evaluate_team_speed_bonus,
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


READY = {
    "uses_ammo_skill": True,
    "has_ammo_status": True,
}


def test_team_constraint_narrows_bonus_range():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (2, 7),
            "ally_b": (5, 8),
        },
        enemy_speed_range=(1, 2),
        conditions=READY,
    )

    assert result["fastest_status"] == "possible"
    assert result["conditional_ally_speed_range"] == (5, 7)
    assert result["bonus_range"] == (9.0, 15.0)


def test_impossible_target_has_no_bonus():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (1, 4),
            "ally_b": (5, 6),
        },
        enemy_speed_range=(1, 2),
        conditions=READY,
    )

    assert result["fastest_status"] == "impossible"
    assert result["bonus_range"] == (0.0, 0.0)


def test_guaranteed_fastest():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (7, 8),
            "ally_b": (2, 5),
        },
        enemy_speed_range=(2, 3),
        conditions=READY,
    )

    assert result["fastest_status"] == "guaranteed_unique"
    assert result["conditional_ally_speed_range"] == (7, 8)
    assert result["bonus_range"] == (12.0, 15.0)


def test_unknown_ally_speed():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (3, 7),
            "ally_b": None,
        },
        enemy_speed_range=(2, 5),
        conditions=READY,
    )

    assert result["status"] == "unknown"
    assert result["bonus_range"] is None


def test_unknown_ammo_condition():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (5, 7),
            "ally_b": (2, 4),
        },
        enemy_speed_range=(2, 3),
        conditions={"uses_ammo_skill": True},
    )

    assert result["status"] == "unknown"
    assert result["bonus_range"] is None


def test_false_ammo_condition():
    result = evaluate_team_speed_bonus(
        spec=make_spec(),
        identity_id="ally_a",
        team_speed_ranges={
            "ally_a": (5, 7),
            "ally_b": (2, 4),
        },
        enemy_speed_range=(2, 3),
        conditions={
            "uses_ammo_skill": True,
            "has_ammo_status": False,
        },
    )

    assert result["status"] == "evaluated"
    assert result["bonus_range"] == (0.0, 0.0)
