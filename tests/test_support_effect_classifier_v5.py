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

    return {
        row["id_code"]: row["support_effect_text"]
        for _, row in df.iterrows()
    }


@pytest.mark.parametrize(
    "tag",
    [
        "attack_power_up",
        "defense_power_up",
        "protection_gain",
    ],
)
def test_valor_random_buff_options(
    descriptions,
    tag,
):
    text = descriptions["g_corp_head_manager_outis"]
    result = classify_support_effect(text)

    assert tag in result["tags"]
    assert result["evidence"][tag]


def test_valor_all_three_effects_present(descriptions):
    result = classify_support_effect(
        descriptions["g_corp_head_manager_outis"]
    )

    expected = {
        "attack_power_up",
        "defense_power_up",
        "protection_gain",
    }

    assert expected.issubset(set(result["tags"]))


def test_sunshower_sp_loss(descriptions):
    result = classify_support_effect(
        descriptions[
            "lobotomy_e_g_o_sunshower_heathcliff"
        ]
    )

    assert "sp_loss" in result["tags"]
    assert result["evidence"]["sp_loss"]

    # Previously supported effect must remain detectable.
    assert "damage_up_buff" in result["tags"]


def test_thumb_ammo_restore(descriptions):
    result = classify_support_effect(
        descriptions[
            "the_thumb_east_soldato_ii_sinclair"
        ]
    )

    assert "ammo_restore" in result["tags"]
    assert result["evidence"]["ammo_restore"]


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        (
            "If the ally has Attack Power Up, "
            "gain 1 Haste.",
            "attack_power_up",
        ),
        (
            "If the ally has Defense Power Up, "
            "gain 1 Shield.",
            "defense_power_up",
        ),
        (
            "If the target has Protection, "
            "deal +10% damage.",
            "protection_gain",
        ),
        (
            "If the ally has less than 10 SP, "
            "gain 1 Haste.",
            "sp_loss",
        ),
        (
            "If the ally has Ammo, "
            "gain 1 Haste.",
            "ammo_restore",
        ),
        (
            "Ammo is spent when using certain skills.",
            "ammo_restore",
        ),
    ],
)
def test_v5_conditions_are_not_effects(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"]


@pytest.mark.parametrize(
    "text,expected_tag",
    [
        ("An ally gains 1 Attack Power Up.", "attack_power_up"),
        ("Apply 1 Defense Power Up to an ally.", "defense_power_up"),
        ("An ally gains 1 Protection.", "protection_gain"),
        ("The selected ally loses 10 SP.", "sp_loss"),
        ("Restore 3 Ammo to an ally.", "ammo_restore"),
    ],
)
def test_v5_basic_effect_phrases(
    text,
    expected_tag,
):
    result = classify_support_effect(text)

    assert expected_tag in result["tags"]
