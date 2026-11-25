import pytest

from src.recommender.support_effect_numeric import (
    deathrites_damage_bonus,
    speed_difference_damage_bonus,
)


@pytest.mark.parametrize(
    "types,expected",
    [
        (0, 0.0),
        (1, 3.0),
        (3, 9.0),
        (5, 15.0),
        (8, 15.0),
    ],
)
def test_deathrites_damage_bonus(types, expected):
    assert deathrites_damage_bonus(types) == expected


@pytest.mark.parametrize(
    "difference,expected",
    [
        (0, 0.0),
        (1, 3.0),
        (3, 9.0),
        (5, 15.0),
        (10, 15.0),
    ],
)
def test_speed_difference_damage_bonus(
    difference, expected
):
    assert speed_difference_damage_bonus(
        difference
    ) == expected


def test_thumb_speed_requirement_not_met():
    assert speed_difference_damage_bonus(
        2,
        minimum_difference=3,
    ) == 0.0


def test_thumb_speed_requirement_met():
    assert speed_difference_damage_bonus(
        3,
        minimum_difference=3,
    ) == 9.0


def test_ammo_requirement_not_met():
    assert speed_difference_damage_bonus(
        5,
        minimum_difference=3,
        condition_met=False,
    ) == 0.0


@pytest.mark.parametrize(
    "value",
    [-1, -5],
)
def test_negative_deathrites_rejected(value):
    with pytest.raises(ValueError):
        deathrites_damage_bonus(value)


@pytest.mark.parametrize(
    "value",
    [-1, -3],
)
def test_negative_speed_difference_rejected(value):
    with pytest.raises(ValueError):
        speed_difference_damage_bonus(value)
