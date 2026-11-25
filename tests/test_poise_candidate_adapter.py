
import pytest
from src.mechanics.poise_candidate_adapter import split_poise_candidate
from src.mechanics.poise_candidate_adapter import (
    adapt_poise_candidate,
)


def make_row(**overrides):
    row = {
        "source_component_key": "example:skills:0",
        "source_slug": "example",
        "source_group": "skills",
        "clause_index": 2,
        "bracket_marker": "On Use",
        "raw_clause_text": "Gain +3 Poise Count",
        "source_url": "https://example.org/identity",
        "candidate_roles": ["count_gain_candidate"],
    }
    row.update(overrides)
    return row


def test_preserves_provenance():
    effect = adapt_poise_candidate(make_row())

    assert effect.source_component_key == "example:skills:0"
    assert effect.source_clause_index == 2
    assert effect.source_url == "https://example.org/identity"
    assert effect.source_text == "Gain +3 Poise Count"


def test_unknown_values_not_invented():
    effect = adapt_poise_candidate(make_row())

    assert effect.potency_delta is None
    assert effect.count_delta is None
    assert effect.conditions_status == "unparsed"
    assert effect.mechanics_verified is False


def test_on_use_trigger():
    effect = adapt_poise_candidate(make_row())

    assert effect.trigger == "on_use"


def test_ally_application():
    effect = adapt_poise_candidate(
        make_row(
            raw_clause_text="Apply 2 Poise to 1 ally",
            candidate_roles=["ally_poise_application"],
        )
    )

    assert effect.effect_type == "apply"
    assert effect.recipient == "ally"


def test_amplification():
    effect = adapt_poise_candidate(
        make_row(
            candidate_roles=[
                "ally_poise_gain_amplification"
            ]
        )
    )

    assert effect.effect_type == "gain_amplification"
    assert effect.recipient == "ally"


def test_conflicting_roles_remain_unknown():
    effect = adapt_poise_candidate(
        make_row(
            candidate_roles=[
                "ally_poise_application",
                "ally_poise_gain_amplification",
            ]
        )
    )

    assert effect.effect_type == "unknown"
    assert effect.recipient == "unknown"


def test_invalid_source_group_rejected():
    with pytest.raises(KeyError):
        adapt_poise_candidate(
            make_row(source_group="invalid_group")
        )


def test_defense_skill_source_type():
    effect = adapt_poise_candidate(
        make_row(source_group="defense_skills")
    )

    assert (
        effect.source_entity_type
        == "identity_defense_skill"
    )


def test_no_false_verification():
    effect = adapt_poise_candidate(
        make_row(
            candidate_roles=["ally_poise_count_application"]
        )
    )

    assert effect.target_standard_verified is False
    assert effect.mechanics_verified is False
    assert effect.semantic_review_status == "pending"



def test_split_blade_arc_conditional_bonus():
    row = make_row(
        source_component_key="don:skills:1",
        clause_index=3,
        bracket_marker="On Crit",
        raw_clause_text=(
            "To 1 ally that either has no Poise or has "
            "the least Poise Potency, apply 2 Poise "
            "If the affected ally is from the Blade "
            "Lineage, apply 2 additional Poise"
        ),
        candidate_roles=["ally_poise_application"],
    )

    effects = split_poise_candidate(row)

    assert len(effects) == 2

    base, bonus = effects
    assert base.recipient_selector == "no_poise_or_least:potency:1"
    assert bonus.recipient_selector == base.recipient_selector
    assert base.effect_id != bonus.effect_id
    assert base.effect_type == "apply"
    assert bonus.effect_type == "apply"

    assert base.recipient == "ally"
    assert bonus.recipient == "ally"

    assert base.trigger == "on_crit"
    assert bonus.trigger == "on_crit"

    assert bonus.conditions_status == "parsed_candidate"
    assert bonus.conditions[0]["value"] == "Blade Lineage"

    assert base.potency_delta is None
    assert bonus.potency_delta is None
    assert not base.mechanics_verified
    assert not bonus.mechanics_verified


def test_no_split_for_simple_poise_gain():
    row = make_row(
        raw_clause_text="Gain +3 Poise Count",
        candidate_roles=["count_gain_candidate"],
    )

    effects = split_poise_candidate(row)

    assert len(effects) == 1
    assert effects[0].source_text == "Gain +3 Poise Count"


def test_no_split_for_unrecognized_compound():
    row = make_row(
        raw_clause_text=(
            "Gain 2 Poise. If target has Burn, "
            "deal additional damage"
        ),
        candidate_roles=["poise_gain_candidate"],
    )

    effects = split_poise_candidate(row)

    assert len(effects) == 1
    assert effects[0].mechanics_verified is False



def test_split_fare_thee_well_poise_count():
    row = make_row(
        source_component_key="don:skills:2",
        clause_index=4,
        bracket_marker="On Crit",
        raw_clause_text=(
            "To 2 allies that either have no Poise "
            "or have the least Poise Count, "
            "apply +2 Poise Count "
            "If the affected ally is from the Blade "
            "Lineage, apply 2 additional Poise Count"
        ),
        candidate_roles=["ally_poise_count_application"],
    )

    effects = split_poise_candidate(row)

    assert len(effects) == 2

    base, bonus = effects
    assert base.recipient_selector == "no_poise_or_least:count:2"
    assert bonus.recipient_selector == base.recipient_selector
    assert base.effect_type == "apply"
    assert bonus.effect_type == "apply"
    assert base.recipient == "ally"
    assert bonus.recipient == "ally"

    assert base.trigger == "on_crit"
    assert bonus.trigger == "on_crit"

    assert "Poise Count" in base.source_text
    assert "additional Poise Count" in bonus.source_text

    assert bonus.conditions[0]["value"] == "Blade Lineage"

    assert base.count_delta is None
    assert bonus.count_delta is None

    assert not base.mechanics_verified
    assert not bonus.mechanics_verified


def test_collective_breathing_resource_condition():
    row = make_row(
        source_group="passives",
        raw_clause_text=(
            "Combat Collective Breathing Pride x 2 Res , "
            "2-skill Pride Resonance When this unit gains "
            "Poise Potency using its own Skill or Coin effects: "
            "Give 1 Poise Potency to 1 ally"
        ),
        candidate_roles=["ally_poise_application"],
    )

    effect = adapt_poise_candidate(row)

    assert effect.effect_type == "apply"
    assert effect.conditions_status == "parsed_candidate"
    assert len(effect.conditions) == 1

    condition = effect.conditions[0]
    assert condition["condition_type"] == "sin_resonance"
    assert condition["sin"] == "pride"
    assert condition["required_amount"] == 2

    assert effect.mechanics_verified is False


def test_nightly_stroll_resource_condition():
    row = make_row(
        source_group="passives",
        raw_clause_text=(
            "Support Nightly Stroll Pride x 3 Owned , "
            "Own 3+ Pride sin resources "
            "1 ally that has the least Poise gains "
            "2 more Poise Potency"
        ),
        candidate_roles=[
            "ally_poise_gain_amplification"
        ],
    )

    effect = adapt_poise_candidate(row)

    assert effect.effect_type == "gain_amplification"
    assert effect.conditions_status == "parsed_candidate"
    assert len(effect.conditions) == 1

    condition = effect.conditions[0]
    assert (
        condition["condition_type"]
        == "sin_resources_owned"
    )
    assert condition["sin"] == "pride"
    assert condition["required_amount"] == 3

    assert effect.mechanics_verified is False
