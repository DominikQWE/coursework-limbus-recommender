import pandas as pd
import pytest

from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)

from src.recommender.support_effect_formula_extractor import (
    extract_numeric_support_effect,
)


@pytest.fixture(scope="module")
def real_descriptions():
    df = pd.read_csv(
        "data/interim/support_effect_unclassified_review.csv",
        dtype=str,
    ).fillna("")

    return dict(
        zip(df["id_code"], df["support_effect_text"])
    )


def test_real_deathrites_extraction(real_descriptions):
    text = real_descriptions[
        "the_lord_of_hongyuan_hong_lu"
    ]

    spec = extract_numeric_support_effect(text)

    assert isinstance(spec, SupportEffectSpec)
    assert spec.effect_tag == "damage_bonus"
    assert spec.variable == "deathrites_types"
    assert spec.coefficient == 3.0
    assert spec.maximum_value == 15.0
    assert spec.minimum_threshold == 0
    assert spec.unit == "percent"


def test_real_speed_extraction(real_descriptions):
    text = real_descriptions[
        "the_thumb_east_capo_iiii_meursault"
    ]

    spec = extract_numeric_support_effect(text)

    assert isinstance(spec, SupportEffectSpec)
    assert spec.effect_tag == "damage_bonus"
    assert spec.variable == "speed_difference"
    assert spec.coefficient == 3.0
    assert spec.maximum_value == 15.0
    assert spec.minimum_threshold == 3
    assert spec.target == "fastest_ally"

    assert set(spec.required_conditions) == {
        "uses_ammo_skill",
        "has_ammo_status",
    }


def test_deathrites_dynamic_coefficient():
    text = (
        "Deal +(types of Deathrites on target x 2)% "
        "damage (max 12%)"
    )

    spec = extract_numeric_support_effect(text)

    assert spec.coefficient == 2.0
    assert spec.maximum_value == 12.0


def test_speed_dynamic_coefficient():
    text = (
        "If Speed is faster by 4 or more, "
        "deal +(Speed difference x 2)% more damage "
        "(max 10%)"
    )

    spec = extract_numeric_support_effect(text)

    assert spec.variable == "speed_difference"
    assert spec.coefficient == 2.0
    assert spec.maximum_value == 10.0
    assert spec.minimum_threshold == 4


@pytest.mark.parametrize(
    "text",
    [
        "If Speed difference is 3, gain 1 Haste.",
        "If the enemy has Deathrites, gain 1 Haste.",
        "Deal 10% more damage.",
        "",
    ],
)
def test_unsupported_text_returns_none(text):
    assert extract_numeric_support_effect(text) is None


def test_missing_maximum_returns_none():
    text = (
        "Deal +(types of Deathrites on target x 3)% "
        "damage"
    )

    assert extract_numeric_support_effect(text) is None


def test_missing_coefficient_returns_none():
    text = (
        "Deal bonus damage based on Speed difference "
        "(max 15%)"
    )

    assert extract_numeric_support_effect(text) is None
