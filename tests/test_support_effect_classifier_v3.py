from pathlib import Path

import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


SAMPLE_PATH = Path(
    "data/interim/support_effect_annotation_sample.csv"
)


@pytest.fixture(scope="module")
def gold_sample():
    df = pd.read_csv(
        SAMPLE_PATH,
        dtype=str,
    ).fillna("")

    assert len(df) == 30
    assert df["sample_number"].is_unique
    assert df["annotation_status"].eq("annotated").all()

    return {
        int(row["sample_number"]): row
        for _, row in df.iterrows()
    }


@pytest.mark.parametrize(
    "number,expected_tag",
    [
        (1, "damage_up_buff"),
        (3, "damage_bonus"),
        (4, "damage_up_buff"),
        (12, "damage_up_buff"),
        (16, "damage_bonus"),
        (19, "shield_gain"),
        (26, "hp_heal"),
        (26, "sp_heal"),
        (29, "damage_bonus"),
    ],
)
def test_previously_missed_effects(
    gold_sample,
    number,
    expected_tag,
):
    row = gold_sample[number]

    result = classify_support_effect(
        row["support_effect_text"]
    )

    assert expected_tag in result["tags"], (
        f"Identity: {row['display_name']}\\n"
        f"Expected: {expected_tag}\\n"
        f"Predicted: {result['tags']}"
    )

    assert result["evidence"].get(expected_tag)


def test_assist_tooltip_not_direct_damage_bonus(
    gold_sample,
):
    row = gold_sample[18]

    result = classify_support_effect(
        row["support_effect_text"]
    )

    assert "damage_bonus" not in result["tags"], (
        "The Assist tooltip explanation must not "
        "be interpreted as an independent "
        "damage bonus."
    )
