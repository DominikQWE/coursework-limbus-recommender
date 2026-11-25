import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


SOURCE = (
    "data/interim/"
    "support_effect_unclassified_review.csv"
)


@pytest.fixture(scope="module")
def descriptions():
    df = pd.read_csv(
        SOURCE,
        dtype=str,
    ).fillna("")

    assert len(df) == 18
    assert df["id_code"].is_unique

    return {
        row["id_code"]: row["support_effect_text"]
        for _, row in df.iterrows()
    }


@pytest.mark.parametrize(
    "identity_id,expected_tag",
    [
        (
            "the_lord_of_hongyuan_hong_lu",
            "damage_bonus",
        ),
        (
            "the_thumb_east_capo_iiii_meursault",
            "damage_bonus",
        ),
        (
            "cinq_assoc_south_section_5_director_don_quixote",
            "damage_bonus",
        ),
        (
            "dieci_assoc_south_section_4_rodion",
            "damage_up_buff",
        ),
        (
            "lcb_sinner_ishmael",
            "clash_power_bonus",
        ),
    ],
)
def test_v9_real_effects(
    descriptions,
    identity_id,
    expected_tag,
):
    result = classify_support_effect(
        descriptions[identity_id]
    )

    assert expected_tag in result["tags"], identity_id
    assert result["evidence"][expected_tag]


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        (
            "If the enemy has 3 Deathrites, "
            "gain 1 Haste.",
            "damage_bonus",
        ),
        (
            "If Speed difference is 3 or more, "
            "gain 1 Haste.",
            "damage_bonus",
        ),
        (
            "If the ally has Blunt DMG Up, "
            "gain 1 Haste.",
            "damage_up_buff",
        ),
        (
            "If the enemy has Clash Power +1, "
            "gain 1 Haste.",
            "clash_power_bonus",
        ),
        (
            "If an ally has +1 Clash Power Up, "
            "gain 1 Haste.",
            "clash_power_bonus",
        ),
    ],
)
def test_v9_conditions_not_effects(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"], (
        f"Unexpected {forbidden_tag}: "
        f"{result['evidence'].get(forbidden_tag)}"
    )
