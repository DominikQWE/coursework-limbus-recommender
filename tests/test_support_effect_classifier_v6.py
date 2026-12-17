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
    "identity_id,expected_tag",
    [
        (
            "the_house_of_spiders_the_ring_apprentice_faust",
            "bleed_count_application",
        ),
        (
            "district_20_yurodivy_hong_lu",
            "tremor_burst_bonus",
        ),
        (
            "district_20_yurodivy_ry_sh",
            "tremor_count_bonus",
        ),
        (
            "the_one_who_grips_faust",
            "fanatic_application",
        ),
        (
            "k_corp_class_3_excision_staff_hong_lu",
            "k_corp_ampule_application",
        ),
    ],
)
def test_v6_real_effects(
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
    "text,expected_tag",
    [
        (
            "Inflict +2 Bleed Count on the attacker.",
            "bleed_count_application",
        ),
        (
            "Trigger an additional Tremor Burst.",
            "tremor_burst_bonus",
        ),
        (
            "An ally gains +1 more Tremor Count.",
            "tremor_count_bonus",
        ),
        (
            "Apply 2 Fanatic to an ally.",
            "fanatic_application",
        ),
        (
            "Give 2 K Corp Ampule to an ally.",
            "k_corp_ampule_application",
        ),
    ],
)
def test_v6_basic_effect_phrases(
    text,
    expected_tag,
):
    result = classify_support_effect(text)

    assert expected_tag in result["tags"]


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        (
            "If the attacker has 2 Bleed Count, "
            "gain 1 Haste.",
            "bleed_count_application",
        ),
        (
            "When triggering Tremor Burst, "
            "gain 1 Haste.",
            "tremor_burst_bonus",
        ),
        (
            "If the target has Tremor Count, "
            "deal +10% damage.",
            "tremor_count_bonus",
        ),
        (
            "If an ally is Fanatic, "
            "heal 10 SP.",
            "fanatic_application",
        ),
        (
            "If an ally has K Corp Ampule, "
            "gain 1 Haste.",
            "k_corp_ampule_application",
        ),
    ],
)
def test_v6_conditions_not_mislabeled(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"]


def test_bleed_potency_does_not_imply_count():
    result = classify_support_effect(
        "Inflict 4 Bleed on the attacker."
    )

    assert "bleed_application" in result["tags"]
    assert "bleed_count_application" not in result["tags"]


def test_tremor_burst_without_extra_trigger():
    result = classify_support_effect(
        "When the ally triggers Tremor Burst, "
        "gain 1 Haste."
    )

    assert "tremor_burst_bonus" not in result["tags"]


def test_existing_sp_heal_remains_detected(descriptions):
    result = classify_support_effect(
        descriptions["the_one_who_grips_faust"]
    )

    assert "sp_heal" in result["tags"]


def test_existing_bleed_application_remains_detected(
    descriptions,
):
    result = classify_support_effect(
        descriptions[
            "the_house_of_spiders_the_ring_apprentice_faust"
        ]
    )

    assert "bleed_application" in result["tags"]
