import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


SOURCE = "data/interim/support_effect_annotation_sample.csv"


@pytest.fixture(scope="module")
def descriptions():
    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    assert len(df) == 30
    assert df["id_code"].is_unique
    assert df["annotation_status"].eq("annotated").all()

    return {
        row["id_code"]: row["support_effect_text"]
        for _, row in df.iterrows()
    }


@pytest.mark.parametrize(
    "tag",
    [
        "assist_application",
        "stagger_recovery",
        "battlefield_retreat",
    ],
)
def test_ishmael_real_effects(descriptions, tag):
    text = descriptions[
        "family_hierarch_candidate_ishmael"
    ]

    result = classify_support_effect(text)

    assert tag in result["tags"]
    assert result["evidence"][tag]


def test_ishmael_all_three_effects(descriptions):
    result = classify_support_effect(
        descriptions["family_hierarch_candidate_ishmael"]
    )

    expected = {
        "assist_application",
        "stagger_recovery",
        "battlefield_retreat",
    }

    assert expected.issubset(set(result["tags"]))


def test_meursault_bloodfeast_multiplier(descriptions):
    result = classify_support_effect(
        descriptions[
            "the_prince_of_la_manchaland_meursault"
        ]
    )

    assert "bloodfeast_multiplier" in result["tags"]
    assert result["evidence"]["bloodfeast_multiplier"]


@pytest.mark.parametrize(
    "text,expected_tag",
    [
        (
            "If this unit is defeated, apply Assist [?] "
            "to the substituting Identity.",
            "assist_application",
        ),
        (
            "At Turn End, the ally recovers from Stagger.",
            "stagger_recovery",
        ),
        (
            "The selected Identity performs a Battlefield Retreat.",
            "battlefield_retreat",
        ),
        (
            "The amount of Bloodfeast is multiplied by 1.5.",
            "bloodfeast_multiplier",
        ),
    ],
)
def test_v7_basic_effect_phrases(
    text,
    expected_tag,
):
    result = classify_support_effect(text)

    assert expected_tag in result["tags"]


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        (
            "If the target has Assist [?], gain 1 Haste.",
            "assist_application",
        ),
        (
            "When an enemy is Staggered, gain 1 Haste.",
            "stagger_recovery",
        ),
        (
            "If this unit has Retreated, gain 1 Haste.",
            "battlefield_retreat",
        ),
        (
            "If Bloodfeast is above 100, gain 1 Haste.",
            "bloodfeast_multiplier",
        ),
    ],
)
def test_v7_conditions_not_mislabeled(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"]


def test_retreat_definition_alone_is_not_application():
    text = (
        "Battlefield Retreat - Turn End: "
        "Recover from Stagger and Retreat from "
        "the Encounter (excluding forced Staggers)."
    )

    result = classify_support_effect(text)

    assert "battlefield_retreat" not in result["tags"]
    assert "stagger_recovery" not in result["tags"]


def test_bloodfeast_consumption_is_not_multiplier():
    result = classify_support_effect(
        "Consume 30 Bloodfeast to gain 1 Haste."
    )

    assert "bloodfeast_multiplier" not in result["tags"]


def test_existing_ishmael_false_positive_remains_fixed(
    descriptions,
):
    result = classify_support_effect(
        descriptions["family_hierarch_candidate_ishmael"]
    )

    assert "damage_bonus" not in result["tags"]
    assert "clash_power_bonus" not in result["tags"]
