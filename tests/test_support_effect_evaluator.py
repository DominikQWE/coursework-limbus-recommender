import pytest

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)

from src.recommender.support_effect_evaluator import (
    evaluate_support_effect,
)


def speed_spec():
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


def deathrites_spec():
    return SupportEffectSpec(
        effect_tag="damage_bonus",
        variable="deathrites_types",
        coefficient=3.0,
        maximum_value=15.0,
        minimum_threshold=0,
        required_conditions=(),
        target="lowest_hp_percentage_ally",
        unit="percent",
    )


def conditions_met():
    return {
        "uses_ammo_skill": True,
        "has_ammo_status": True,
    }


def test_speed_bonus_12_percent():
    assert evaluate_support_effect(
        speed_spec(),
        variables={"speed_difference": 4},
        conditions=conditions_met(),
    ) == 12.0


def test_speed_bonus_capped():
    assert evaluate_support_effect(
        speed_spec(),
        variables={"speed_difference": 8},
        conditions=conditions_met(),
    ) == 15.0


def test_speed_below_threshold():
    assert evaluate_support_effect(
        speed_spec(),
        variables={"speed_difference": 2},
        conditions=conditions_met(),
    ) == 0.0


def test_missing_ammo_status():
    conditions = conditions_met()
    conditions["has_ammo_status"] = False

    assert evaluate_support_effect(
        speed_spec(),
        variables={"speed_difference": 5},
        conditions=conditions,
    ) == 0.0


def test_unknown_condition_not_assumed_true():
    with pytest.raises(ValueError):
        evaluate_support_effect(
            speed_spec(),
            variables={"speed_difference": 5},
            conditions={"uses_ammo_skill": True},
        )


def test_missing_variable_rejected():
    with pytest.raises(ValueError):
        evaluate_support_effect(
            speed_spec(),
            variables={},
            conditions=conditions_met(),
        )


def test_deathrites_bonus():
    assert evaluate_support_effect(
        deathrites_spec(),
        variables={"deathrites_types": 3},
        conditions={},
    ) == 9.0


def test_deathrites_cap():
    assert evaluate_support_effect(
        deathrites_spec(),
        variables={"deathrites_types": 8},
        conditions={},
    ) == 15.0


def test_unsupported_formula_rejected():
    spec = SupportEffectSpec(
        effect_tag="damage_bonus",
        variable="unknown_mechanic",
        coefficient=3.0,
        maximum_value=15.0,
        minimum_threshold=0,
        required_conditions=(),
        target="ally",
        unit="percent",
    )

    with pytest.raises(ValueError):
        evaluate_support_effect(
            spec,
            variables={"unknown_mechanic": 5},
            conditions={},
        )
