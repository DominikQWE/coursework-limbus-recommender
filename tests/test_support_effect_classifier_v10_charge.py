import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


@pytest.fixture(scope="module")
def multicrack_description():
    df = pd.read_csv(
        "data/interim/support_effect_unclassified_review.csv",
        dtype=str,
    ).fillna("")

    row = df.loc[
        df["id_code"]
        == "multicrack_office_fixer_heathcliff"
    ]

    assert len(row) == 1

    return row.iloc[0]["support_effect_text"]


def test_multicrack_wiki_description(
    multicrack_description,
):
    result = classify_support_effect(
        multicrack_description
    )

    assert "max_charge_increase" in result["tags"]
    assert result["evidence"]["max_charge_increase"]


def test_simple_max_charge_increase():
    result = classify_support_effect(
        "1 ally gains Max Charge +5."
    )

    assert "max_charge_increase" in result["tags"]


def test_charge_gain_is_not_max_charge():
    result = classify_support_effect(
        "1 ally gains 5 Charge Count."
    )

    assert "max_charge_increase" not in result["tags"]


def test_charge_condition_is_not_max_charge_bonus():
    result = classify_support_effect(
        "If the ally has 5 Charge Count, gain 1 Haste."
    )

    assert "max_charge_increase" not in result["tags"]


def test_existing_max_charge_condition_not_a_bonus():
    result = classify_support_effect(
        "If the ally has Max Charge +5, gain 1 Haste."
    )

    assert "max_charge_increase" not in result["tags"]
