
import json
from collections import defaultdict

import pytest
from scripts import build_poise_effects_staging
from scripts.build_poise_mechanics_candidates import classify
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


@pytest.mark.parametrize(
    ("source_group", "marker", "trigger", "source_text"),
    [
        ("skills", "On Use", "on_use", "Gain +2 Poise Count 1 ."),
        ("skills", "On Hit", "on_hit", "Gain 1 Poise 2 ."),
        ("defense_skills", "Clash Win", "clash_win", "Gain 5 Poise"),
    ],
)
def test_explicit_skill_poise_gain_preserves_evidence(source_group, marker, trigger, source_text):
    row = make_row(
        source_group=source_group,
        bracket_marker=marker,
        raw_clause_text=source_text,
        source_snapshot_sha256="a" * 64,
        source_standard={"identity_uptie": None},
        target_standard={"identity_level": 65, "identity_uptie": 4},
    )

    effect = adapt_poise_candidate(row)

    assert (effect.effect_type, effect.recipient, effect.trigger) == ("gain", "self", trigger)
    assert effect.effect_id == "example:skills:0:clause:2"
    assert effect.source_component_key == row["source_component_key"]
    assert effect.source_clause_index == row["clause_index"]
    assert effect.source_text == source_text
    assert effect.source_url == row["source_url"]
    assert effect.source_snapshot_sha256 == row["source_snapshot_sha256"]
    assert effect.source_standard == row["source_standard"]
    assert effect.target_standard == row["target_standard"]
    assert effect.potency_delta is None and effect.count_delta is None
    assert effect.conditions_status == "unparsed"
    assert effect.semantic_review_status == "pending"
    assert not effect.mechanics_verified and not effect.target_standard_verified


@pytest.mark.parametrize(
    "overrides",
    [
        {"raw_clause_text": "Gain 3 Poise and +2 Poise Count 1 ."},
        {"raw_clause_text": "Gain +2 Poise Count 1 . [On Hit] Deal +30% damage"},
        {"raw_clause_text": "Gain 2 Poise next turn"},
        {"raw_clause_text": "Gain 1 Poise (Max 10)"},
        {"raw_clause_text": "At 15+ Shield, gain +2 Poise Count"},
        {"raw_clause_text": "Apply 2 Poise to 1 ally"},
        {"raw_clause_text": "Gain +2 Poise Count on target"},
        {"raw_clause_text": "[On Hit] Gain +2 Poise Count"},
        {"source_group": "passives"},
        {"bracket_marker": "Heads Hit"},
        {"clause_index": None},
    ],
)
def test_self_gain_fallback_does_not_infer_an_isolated_triggered_action(overrides):
    effect = adapt_poise_candidate(make_row(**overrides))

    assert (effect.effect_type, effect.recipient) == ("unknown", "unknown")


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


@pytest.mark.parametrize(
    ("source_text", "marker", "trigger", "unit", "amount"),
    [
        ("At 5+ Poise , Coin Power +1", None, None, "potency", 5),
        ("If at 3+ Poise Count, Coin Power +1 2 .", None, None, "count", 3),
        ("At 6+ Poise Potency on self, Coin Power +2", "On Use", "on_use", "potency", 6),
    ],
)
def test_poise_coin_power_threshold_is_a_condition(source_text, marker, trigger, unit, amount):
    row = make_row(
        raw_clause_text=source_text, bracket_marker=marker,
        source_snapshot_sha256="a" * 64, candidate_roles=["threshold_condition_candidate"],
    )
    [effect] = split_poise_candidate(row)
    assert (effect.effect_type, effect.recipient, effect.trigger) == ("conditional_benefit", "self", trigger)
    assert effect.conditions == [
        {"condition_type": "self_status_at_least", "mechanic": "Poise", "amount": amount, "unit": unit},
    ]
    assert effect.conditions_status == "parsed_candidate"
    assert (effect.potency_delta, effect.count_delta, effect.other_value) == (None, None, None)
    assert effect.other_value_unit == "coin_power"
    assert not effect.mechanics_verified and not effect.target_standard_verified
    assert effect.effect_id == f"{row['source_component_key']}:clause:{row['clause_index']}"
    assert effect.source_text == source_text and effect.source_url == row["source_url"]
    assert effect.source_snapshot_sha256 == row["source_snapshot_sha256"]


@pytest.mark.parametrize(("marker", "trigger"), [("On Use", "on_use"), (None, None)])
def test_explicit_mixed_potency_threshold_is_one_candidate(marker, trigger):
    row = make_row(
        raw_clause_text="At 6+ ( Poise Potency on self + Tremor Potency on target), Coin Power +1",
        bracket_marker=marker, source_snapshot_sha256="b" * 64,
        candidate_roles=["threshold_condition_candidate"],
    )
    [effect] = split_poise_candidate(row)
    assert effect.conditions == [{
        "condition_type": "status_sum_at_least", "amount": 6,
        "operands": [
            {"mechanic": "Poise", "unit": "potency", "recipient": "self"},
            {"mechanic": "Tremor", "unit": "potency", "recipient": "target"},
        ],
        "evaluation_timing": None,
    }]
    assert (effect.effect_type, effect.recipient, effect.trigger) == ("conditional_benefit", "self", trigger)
    assert effect.conditions_status == "parsed_candidate" and effect.semantic_review_status == "pending"
    assert effect.other_value_unit == "coin_power"
    assert effect.potency_delta is effect.count_delta is effect.other_value is None
    assert not effect.mechanics_verified and not effect.target_standard_verified
    assert effect.effect_id == "example:skills:0:clause:2"
    assert effect.source_text == row["raw_clause_text"] and effect.source_url == row["source_url"]
    assert effect.source_snapshot_sha256 == row["source_snapshot_sha256"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"raw_clause_text": "Coin Power +1 for every 5 Poise on self (max 2)", "bracket_marker": None},
        {"raw_clause_text": "Coin Power +1 for every 5 Poise on self (max 2)", "bracket_marker": "On Hit"},
        {"raw_clause_text": "Deal +3% damage for every Red Plum Blossom on target Coin Power +1 for every 7 Poise on self (max 3)"},
        {"raw_clause_text": "Coin Power +1 for every 5 Poise on self (max 2) 1 . Unbreakable Coin"},
        {"raw_clause_text": "At 6+ (Poise on self + Burn on target), Coin Power +1"},
        {"raw_clause_text": "At 6+ (Poise Count on self + Tremor Potency on target), Coin Power +1"},
        {"raw_clause_text": "At 6+ (Poise Potency on self + Tremor on target), Coin Power +1"},
        {"raw_clause_text": "At 6+ (Poise Potency on self + Tremor Potency on ally), Coin Power +1"},
        {"raw_clause_text": "At 6+ (Poise Potency on self + Tremor Potency on target), Coin Power +1 and Gain 2 Poise"},
        {"raw_clause_text": "Coin Power +1 for every 6 (Poise Potency on self + Tremor Potency on target) (max 2)",
         "bracket_marker": None},
        {"raw_clause_text": "Coin Power +1 for every 6 (Poise Count on self + Tremor Potency on target) (max 2)"},
        {"raw_clause_text": "Coin Power +1 for every 6 (Poise Potency on self + Tremor Count on target) (max 2)"},
        {"raw_clause_text": "Coin Power +1 for every 6 (Poise on self + Rupture on the main target) (max 2)"},
        {"raw_clause_text": "At 5+ Poise, Coin Power +1 [On Use] Gain 2 Poise"},
        {"raw_clause_text": "At 5+ Poise, Coin Power +1 1 . Unbreakable Coin"},
        {"raw_clause_text": "At 5+ Poise on ally, Coin Power +1"},
        {"raw_clause_text": "At 5+ Poise, Coin Power +X"},
        {"source_group": "passives"},
    ],
)
def test_other_poise_clauses_stay_unresolved_as_coin_power_thresholds(overrides):
    values = {"raw_clause_text": "At 5+ Poise, Coin Power +1", **overrides}
    [effect] = split_poise_candidate(make_row(**values))
    assert effect.effect_type == "unknown"
    assert effect.conditions == []
    assert effect.other_value is None and effect.other_value_unit is None


@pytest.mark.parametrize(("label", "unit"), [("", "potency"), (" Potency", "potency"), (" Count", "count")])
def test_self_poise_scaling_parameters_do_not_become_a_calculated_coin_power(label, unit):
    row = make_row(raw_clause_text=f"Coin Power +1 for every 6 Poise{label} on self (max 2) 1 .")
    [effect] = split_poise_candidate(row)
    assert effect.conditions == [{
        "condition_type": "self_status_scaling", "mechanic": "Poise", "unit": unit,
        "step": 6, "bonus_per_step": 1, "max_bonus": 2, "evaluation_timing": None,
    }]
    assert (effect.effect_type, effect.recipient, effect.trigger) == ("conditional_benefit", "self", "on_use")
    assert effect.conditions_status == "parsed_candidate" and not effect.mechanics_verified
    assert effect.other_value is effect.potency_delta is effect.count_delta is None
    assert effect.effect_id == "example:skills:0:clause:2"
    assert effect.source_text == row["raw_clause_text"] and effect.source_url == row["source_url"]


def test_mixed_poise_scaling_preserves_one_effect_and_local_text_parameters():
    row = make_row(
        raw_clause_text="Coin Power +1 for every 6 ( Poise Potency on self + Tremor Potency on target) (max 2)",
        source_snapshot_sha256="c" * 64,
    )
    [effect] = split_poise_candidate(row)
    assert effect.conditions == [{
        "condition_type": "status_sum_scaling", "step": 6, "bonus_per_step": 1, "max_bonus": 2,
        "operands": [
            {"mechanic": "Poise", "unit": "potency", "recipient": "self"},
            {"mechanic": "Tremor", "unit": "potency", "recipient": "target"},
        ],
        "evaluation_timing": None,
    }]
    assert (effect.effect_type, effect.recipient, effect.trigger) == ("conditional_benefit", "self", "on_use")
    assert effect.conditions_status == "parsed_candidate" and not effect.mechanics_verified
    assert effect.other_value is effect.potency_delta is effect.count_delta is None
    assert effect.effect_id == "example:skills:0:clause:2"
    assert effect.source_text == row["raw_clause_text"] and effect.source_url == row["source_url"]
    assert effect.source_snapshot_sha256 == row["source_snapshot_sha256"]


@pytest.mark.parametrize(
    ("target", "split"),
    [("1 other ally", True), ("2 other allies", True), ("1 other enemy", False)],
)
def test_poise_other_ally_selector_is_preserved_in_both_effects(target, split):
    verb = "has" if target.startswith("1") else "have"
    text = (
        f"To {target} that either {verb} no Poise or {verb} the least Poise Potency, apply 2 Poise "
        "If the affected ally is from the Blade Lineage, apply 2 additional Poise"
    )
    row = make_row(raw_clause_text=text, bracket_marker="On Crit", candidate_roles=classify(text))

    effects = split_poise_candidate(row)

    if not split:
        assert len(effects) == 1
        assert (effects[0].effect_type, effects[0].recipient) == ("unknown", "unknown")
        return

    base, bonus = effects
    exclude_source = {"subject": "recipient_is_source", "operator": "equals", "value": False}
    assert base.conditions == [exclude_source]
    assert bonus.conditions == [
        exclude_source, {"subject": "recipient_faction", "operator": "equals", "value": "Blade Lineage"},
    ]
    assert base.recipient_selector == bonus.recipient_selector == f"no_poise_or_least:potency:{target[0]}"
    for effect, suffix in zip(effects, ("base", "bonus:1"), strict=True):
        assert (effect.effect_type, effect.recipient, effect.trigger) == ("apply", "ally", "on_crit")
        assert effect.effect_id == f"example:skills:0:clause:2:{suffix}"
        assert effect.conditions_status == "parsed_candidate"
        assert effect.potency_delta is None and not effect.mechanics_verified
    assert f"{base.source_text} {bonus.source_text}" == text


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


def test_staging_exports_atomic_effects_with_source_clause_lineage(tmp_path, monkeypatch):
    staging = build_poise_effects_staging
    monkeypatch.setattr(staging, "OUTPUT_ROOT", tmp_path)
    staging.main()

    [run] = tmp_path.glob("run_*")
    audit = json.loads((run / "audit.json").read_bytes())
    candidates = [json.loads(line) for line in staging.INPUT_FILE.read_bytes().splitlines()]
    effects = [json.loads(line) for line in (run / "mechanic_effects.jsonl").read_bytes().splitlines()]
    by_clause = defaultdict(list)
    for effect in effects:
        by_clause[effect["source_component_key"], effect["source_clause_index"]].append(effect)

    assert audit["candidate_clauses_read"] == len(candidates) == len(by_clause)
    assert audit["split_candidate_clauses"] == 2
    assert audit["effects_created"] == audit["unique_effect_ids"] == len(effects) == len(candidates) + 2
    assert audit["effect_types"] == {
        "unknown": 231, "apply": 15, "gain_amplification": 2, "gain": 171, "conditional_benefit": 29,
    }
    assert len({effect["effect_id"] for effect in effects}) == len(effects)
    assert {
        effect["effect_id"] for effect in effects
        if any(condition.get("condition_type") == "status_sum_at_least" for condition in effect["conditions"])
    } == {
        "wedge-office-fixer-don-quixote:skills:2:clause:0",
        "wedge-office-fixer-sinclair:skills:1:clause:0",
        "wedge-office-fixer-sinclair:skills:2:clause:0",
        "wedge-office-rep-outis:skills:0:clause:0",
    }
    assert [
        effect["effect_id"] for effect in effects
        if any(condition.get("condition_type") == "status_sum_scaling" for condition in effect["conditions"])
    ] == ["wedge-office-rep-outis:skills:1:clause:2"]

    selectors = {
        "Blade Arc": "no_poise_or_least:potency:1",
        "Fare Thee Well!": "no_poise_or_least:count:2",
    }
    split_names = set()
    for candidate in candidates:
        key = candidate["source_component_key"], candidate["clause_index"]
        rows = by_clause[key]
        assert " ".join(row["source_text"] for row in rows) == candidate["raw_clause_text"]
        assert all(row["source_url"] == candidate["source_url"] for row in rows)
        assert all(not row["mechanics_verified"] and not row["target_standard_verified"] for row in rows)
        if len(rows) == 1:
            assert rows[0]["effect_id"] == adapt_poise_candidate(candidate).effect_id
            continue

        base, bonus = rows
        name = candidate["component_name"]
        split_names.add(name)
        assert base["recipient_selector"] == bonus["recipient_selector"] == selectors[name]
        assert base["trigger"] == bonus["trigger"] == "on_crit"
        assert base["effect_type"] == bonus["effect_type"] == "apply"
        assert base["recipient"] == bonus["recipient"] == "ally"
        assert base["conditions_status"] == "unparsed"
        assert bonus["conditions_status"] == "parsed_candidate"
        assert bonus["conditions"] == [
            {"subject": "recipient_faction", "operator": "equals", "value": "Blade Lineage"},
        ]
        assert all(row["potency_delta"] is None and row["count_delta"] is None for row in rows)

    assert split_names == selectors.keys()
