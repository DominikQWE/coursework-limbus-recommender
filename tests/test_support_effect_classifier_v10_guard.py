import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


@pytest.fixture(scope="module")
def ishmael_description():
    df = pd.read_csv(
        "data/interim/support_effect_unclassified_review.csv",
        dtype=str,
    ).fillna("")

    row = df.loc[
        df["id_code"]
        == "lccb_assistant_manager_ishmael"
    ]

    assert len(row) == 1

    return row.iloc[0]["support_effect_text"]


def test_real_lccb_ishmael(
    ishmael_description,
):
    result = classify_support_effect(
        ishmael_description
    )

    assert "defense_power_bonus" in result["tags"]
    assert result["evidence"]["defense_power_bonus"]


def test_simple_guard_final_power():
    result = classify_support_effect(
        "1 ally gains +2 Guard Skill Final Power."
    )

    assert "defense_power_bonus" in result["tags"]


def test_guard_condition_not_bonus():
    result = classify_support_effect(
        "If the ally has +2 Guard Skill Final Power, "
        "gain 1 Haste."
    )

    assert "defense_power_bonus" not in result["tags"]


def test_defense_power_up_is_distinct():
    result = classify_support_effect(
        "1 ally gains 2 Defense Power Up."
    )

    assert "defense_power_up" in result["tags"]
    assert "defense_power_bonus" not in result["tags"]


def test_guard_skill_mention_not_bonus():
    result = classify_support_effect(
        "If the ally uses a Guard Skill, gain 1 Haste."
    )

    assert "defense_power_bonus" not in result["tags"]
