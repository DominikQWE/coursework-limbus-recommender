import pandas as pd
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


SOURCE = "data/interim/support_effects_collected.csv"


@pytest.fixture(scope="module")
def descriptions():
    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    assert len(df) == 175
    assert df["id_code"].is_unique

    return {
        row["id_code"]: row["support_effect_text"]
        for _, row in df.iterrows()
    }


@pytest.mark.parametrize(
    "identity_id",
    [
        "w_corp_l2_cleanup_agent_hong_lu",
        "cinq_assoc_west_section_3_meursault",
        "heishou_pack_mao_branch_outis",
        "n_corp_mittelhammer_rodion",
        "cinq_assoc_south_section_4_director_sinclair",
        "zwei_assoc_west_section_3_sinclair",
        "edgar_family_chief_butler_ry_sh",
        "heishou_pack_mao_branch_ry_sh",
        "cinq_assoc_east_section_3_don_quixote",
    ],
)
def test_haste_gain_real_examples(
    descriptions,
    identity_id,
):
    result = classify_support_effect(
        descriptions[identity_id]
    )

    assert "haste_gain" in result["tags"], identity_id
    assert result["evidence"]["haste_gain"]


@pytest.mark.parametrize(
    "identity_id",
    [
        "ufi_assoc_south_section_3_heathcliff",
        "the_house_of_spiders_the_middle_apprentice_ishmael",
        "cinq_assoc_south_section_4_outis",
        "wuthering_heights_chief_butler_outis",
        "devyat_assoc_north_section_3_rodion",
        "t_corp_class_2_collection_staff_rodion",
        "seven_assoc_south_section_6_yi_sang",
    ],
)
def test_direct_clash_power_bonus(
    descriptions,
    identity_id,
):
    result = classify_support_effect(
        descriptions[identity_id]
    )

    assert "clash_power_bonus" in result["tags"], identity_id


@pytest.mark.parametrize(
    "identity_id",
    [
        "shi_assoc_south_section_5_heathcliff",
        "lcb_sinner_ry_sh",
    ],
)
def test_damage_taken_increase(
    descriptions,
    identity_id,
):
    result = classify_support_effect(
        descriptions[identity_id]
    )

    assert "damage_taken_increase" in result["tags"]
    assert "damage_bonus" in result["tags"]


def test_clash_power_up_is_not_direct_bonus(descriptions):
    result = classify_support_effect(
        descriptions[
            "heishou_pack_you_branch_adept_heathcliff"
        ]
    )

    assert "clash_power_up" in result["tags"]
    assert "clash_power_bonus" not in result["tags"]


def test_enemy_clash_power_reduction_is_not_ally_bonus(
    descriptions,
):
    result = classify_support_effect(
        descriptions["lobotomy_e_g_o_regret_faust"]
    )

    assert "clash_power_bonus" not in result["tags"]


def test_assist_tooltip_is_not_direct_clash_bonus(
    descriptions,
):
    result = classify_support_effect(
        descriptions["family_hierarch_candidate_ishmael"]
    )

    assert "clash_power_bonus" not in result["tags"]


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        ("If the ally has 2 Haste, gain 1 Shield.", "haste_gain"),
        ("If target has Haste, deal +10% damage.", "haste_gain"),
        ("If target has Clash Power Up, heal 5 SP.", "clash_power_bonus"),
        ("The ally takes -20% damage.", "damage_taken_increase"),
    ],
)
def test_conditions_and_opposite_effects_not_mislabeled(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)
    assert forbidden_tag not in result["tags"]


def test_independent_clash_bonus_after_assist():
    text = (
        "Apply Assist [?] Assist [ ? ] - Max Stack: 1 "
        "- If target has 5+ negative effects, "
        "Clash Power +1, deal +10% damage. "
        "The fastest ally also gains Clash Power +1."
    )

    result = classify_support_effect(text)

    assert "clash_power_bonus" in result["tags"]
