import pytest

from src.recommender.support_effect_schema import SupportEffectSpec
from src.recommender.support_speed_scenarios import (
    evaluate_speed_bonus_range,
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


AMMO_READY = {
    "uses_ammo_skill": True,
    "has_ammo_status": True,
}


def test_variable_speed_bonus_range():
    result = evaluate_speed_bonus_range(
        make_spec(), (4, 7), (2, 5), AMMO_READY
    )
    assert result["status"] == "evaluated"
    assert result["speed_difference_range"] == (-1, 5)
    assert result["bonus_range"] == (0.0, 15.0)


def test_bonus_range_above_activation_threshold():
    result = evaluate_speed_bonus_range(
        make_spec(), (6, 7), (2, 3), AMMO_READY
    )
    assert result["speed_difference_range"] == (3, 5)
    assert result["bonus_range"] == (9.0, 15.0)


def test_speed_difference_never_reaches_threshold():
    result = evaluate_speed_bonus_range(
        make_spec(), (3, 4), (4, 6), AMMO_READY
    )
    assert result["bonus_range"] == (0.0, 0.0)


def test_false_ammo_condition_gives_zero_bonus():
    result = evaluate_speed_bonus_range(
        make_spec(), (6, 8), (1, 2),
        {"uses_ammo_skill": True, "has_ammo_status": False},
    )
    assert result["status"] == "evaluated"
    assert result["bonus_range"] == (0.0, 0.0)


def test_unknown_enemy_speed():
    result = evaluate_speed_bonus_range(
        make_spec(), (4, 7), None, AMMO_READY
    )
    assert result["status"] == "unknown"
    assert result["bonus_range"] is None


def test_unknown_ammo_condition():
    result = evaluate_speed_bonus_range(
        make_spec(), (4, 7), (2, 5),
        {"uses_ammo_skill": True},
    )
    assert result["status"] == "unknown"
    assert result["bonus_range"] is None


def test_invalid_speed_range_rejected():
    with pytest.raises(ValueError):
        evaluate_speed_bonus_range(
            make_spec(), (7, 4), (2, 5), AMMO_READY
        )
