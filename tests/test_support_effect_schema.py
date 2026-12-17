import pytest

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)


def make_speed_spec():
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


def test_speed_effect_fields():
    effect = make_speed_spec()

    assert effect.effect_tag == "damage_bonus"
    assert effect.variable == "speed_difference"
    assert effect.coefficient == 3.0
    assert effect.maximum_value == 15.0
    assert effect.minimum_threshold == 3


def test_speed_effect_conditions():
    effect = make_speed_spec()

    assert effect.required_conditions == (
        "uses_ammo_skill",
        "has_ammo_status",
    )
    assert effect.target == "fastest_ally"
    assert effect.unit == "percent"


def test_deathrites_effect():
    effect = SupportEffectSpec(
        effect_tag="damage_bonus",
        variable="deathrites_types",
        coefficient=3.0,
        maximum_value=15.0,
        minimum_threshold=0,
        required_conditions=(),
        target="lowest_hp_percentage_ally",
        unit="percent",
    )

    assert effect.variable == "deathrites_types"
    assert effect.maximum_value == 15.0


def test_serialization():
    effect = make_speed_spec()
    data = effect.to_dict()

    assert isinstance(data, dict)
    assert data["effect_tag"] == "damage_bonus"
    assert data["coefficient"] == 3.0
    assert data["minimum_threshold"] == 3
    assert data["required_conditions"] == [
        "uses_ammo_skill",
        "has_ammo_status",
    ]


@pytest.mark.parametrize(
    "field,value",
    [
        ("coefficient", -1.0),
        ("maximum_value", -5.0),
        ("minimum_threshold", -1),
    ],
)
def test_negative_parameters_rejected(field, value):
    data = make_speed_spec().to_dict()

    data[field] = value

    with pytest.raises(ValueError):
        SupportEffectSpec(**data)


def test_empty_effect_tag_rejected():
    data = make_speed_spec().to_dict()
    data["effect_tag"] = ""

    with pytest.raises(ValueError):
        SupportEffectSpec(**data)


def test_empty_variable_rejected():
    data = make_speed_spec().to_dict()
    data["variable"] = ""

    with pytest.raises(ValueError):
        SupportEffectSpec(**data)


def test_effect_is_immutable():
    effect = make_speed_spec()

    with pytest.raises((AttributeError, TypeError)):
        effect.coefficient = 100.0
