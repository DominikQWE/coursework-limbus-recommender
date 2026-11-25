from dataclasses import replace

import pytest

from src.recommender import support_effect_utility
from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)

from src.recommender.support_effect_utility import (
    PoiseSupportContext,
    PoiseSupportInteraction,
    assess_poise_support_interactions,
    assess_poise_support_pair,
    assess_support_effect,
    build_poise_support_team_features,
    discover_poise_support_interactions,
)


def make_spec():
    return SupportEffectSpec(
        effect_tag="damage_bonus",
        variable="speed_difference",
        coefficient=3.0,
        maximum_value=15.0,
        minimum_threshold=3,
        required_conditions=(
            "uses_ammo_skill",
            "has_ammo_status",
        ),
        target="fastest_ally",
        unit="percent",
    )


def test_evaluated_effect():
    result = assess_support_effect(
        spec=make_spec(),
        compatibility_score=0.8,
        variables={"speed_difference": 4},
        conditions={
            "uses_ammo_skill": True,
            "has_ammo_status": True,
        },
    )

    assert result["compatibility_score"] == 0.8
    assert result["effect_status"] == "evaluated"
    assert result["effect_tag"] == "damage_bonus"
    assert result["effect_value"] == 12.0
    assert result["effect_unit"] == "percent"
    assert result["utility_score"] is None


def test_unmet_condition():
    result = assess_support_effect(
        spec=make_spec(),
        compatibility_score=0.9,
        variables={"speed_difference": 5},
        conditions={
            "uses_ammo_skill": True,
            "has_ammo_status": False,
        },
    )

    assert result["effect_status"] == "evaluated"
    assert result["effect_value"] == 0.0
    assert result["utility_score"] is None


def test_unknown_conditions():
    result = assess_support_effect(
        spec=make_spec(),
        compatibility_score=0.7,
        variables={"speed_difference": 5},
        conditions={"uses_ammo_skill": True},
    )

    assert result["effect_status"] == "unknown"
    assert result["effect_value"] is None
    assert result["utility_score"] is None


def test_missing_numeric_variable():
    result = assess_support_effect(
        spec=make_spec(),
        compatibility_score=0.7,
        variables={},
        conditions={
            "uses_ammo_skill": True,
            "has_ammo_status": True,
        },
    )

    assert result["effect_status"] == "unknown"
    assert result["effect_value"] is None


def test_no_supported_spec():
    result = assess_support_effect(
        spec=None,
        compatibility_score=0.6,
        variables={},
        conditions={},
    )

    assert result["effect_status"] == "unsupported"
    assert result["effect_value"] is None
    assert result["utility_score"] is None


@pytest.mark.parametrize(
    "score",
    [-0.1, 1.1, float("nan"), True],
)
def test_invalid_compatibility_rejected(score):
    with pytest.raises(ValueError):
        assess_support_effect(
            spec=None,
            compatibility_score=score,
            variables={},
            conditions={},
        )


def test_unknown_compatibility_allowed():
    result = assess_support_effect(
        spec=make_spec(),
        compatibility_score=None,
        variables={"speed_difference": 4},
        conditions={
            "uses_ammo_skill": True,
            "has_ammo_status": True,
        },
    )

    assert result["compatibility_score"] is None
    assert result["effect_status"] == "evaluated"
    assert result["effect_value"] == 12.0


@pytest.fixture
def nightly_stroll_pair():
    # Candidate text and source keys from the existing Poise staging run.
    active = {
        "source_component_key": "blade-lineage-mentor-meursault:skills:0",
        "source_group": "skills",
        "clause_index": 4,
        "bracket_marker": "On Hit",
        "raw_clause_text": "Gain 1 Poise",
        "source_url": (
            "https://limbusdeck.com/en/database/identities/"
            "blade-lineage-mentor-meursault"
        ),
        "candidate_roles": ["poise_gain_candidate"],
    }
    support = {
        "source_component_key": "blade-lineage-salsu-don-quixote:passives:1",
        "source_group": "passives",
        "component_name": "Nightly Stroll",
        "clause_index": 0,
        "raw_clause_text": (
            "Support Nightly Stroll Pride x 3 Owned , Own 3+ Pride sin resources "
            "1 ally that has the least Poise gains 2 more Poise Potency when "
            "gaining Poise Potency using its own Skill or Coin effects "
            "(max 2 times; does not apply to allies that do not have Poise )"
        ),
        "source_url": (
            "https://limbusdeck.com/en/database/identities/"
            "blade-lineage-salsu-don-quixote"
        ),
        "source_snapshot_sha256": (
            "0aac33a6d745f15065ca52e3ea64a8f0af6e3cf56c0266583622f7228a9762a7"
        ),
        "target_standard": {"identity_level": 65, "identity_uptie": 4},
        "candidate_roles": [
            "poise_gain_candidate",
            "ally_transfer_candidate",
            "threshold_condition_candidate",
            "ally_poise_gain_amplification",
        ],
    }
    return active, support


@pytest.mark.parametrize(
    ("owned_resources", "expected_status"),
    [
        pytest.param({"Pride": 3}, "active", id="threshold-met"),
        pytest.param({"Pride": 2}, "inactive", id="below-threshold"),
        pytest.param(None, "unknown", id="no-resource-state"),
        pytest.param({"Lust": 3}, "unknown", id="missing-pride"),
        pytest.param({"Pride": None}, "unknown", id="unknown-pride"),
        pytest.param({"Pride": 0}, "inactive", id="known-zero-pride"),
    ],
)
def test_nightly_stroll_pair_resource_activation(
    nightly_stroll_pair, owned_resources, expected_status
):
    active, support = nightly_stroll_pair

    result = assess_poise_support_pair(active, support, owned_resources)

    assert result["resource_activation"]["status"] == expected_status
    assert result["effect_status"] == "unknown"
    assert result["effect_value"] is None
    assert result["support_effect"]["potency_delta"] is None


def test_nightly_stroll_pair_preserves_candidate_evidence(nightly_stroll_pair):
    active, support = nightly_stroll_pair

    result = assess_poise_support_pair(active, support, {"Pride": 3})

    for effect, candidate in (
        (result["active_effect"], active),
        (result["support_effect"], support),
    ):
        assert effect["source_component_key"] == candidate["source_component_key"]
        assert effect["source_clause_index"] == candidate["clause_index"]
        assert effect["source_text"] == candidate["raw_clause_text"]
        assert effect["source_url"] == candidate["source_url"]
        assert effect["mechanics_verified"] is False
        assert effect["target_standard_verified"] is False
        assert effect["semantic_review_status"] == "pending"

    assert result["active_effect"]["trigger"] == "on_hit"
    support_effect = result["support_effect"]
    assert support_effect["source_snapshot_sha256"] == support["source_snapshot_sha256"]
    assert support_effect["target_standard"] == support["target_standard"]
    assert support_effect["conditions_status"] == "parsed_candidate"
    assert support_effect["conditions"][0]["source_fragment"] == "Pride x 3 Owned"
    assert result["activation_limit"] == {
        "condition_type": "activation_limit",
        "max_activations": 2,
        "reset_scope": "unknown",
        "source_fragment": "max 2 times",
        "verification_status": "parsed_candidate",
    }


MEURSAULT = "blade-lineage-mentor-meursault"
OTHER_ALLY = "blade-lineage-salsu-yi-sang"


@pytest.fixture
def nightly_stroll_context():
    return PoiseSupportContext(
        ally_poise_potency={MEURSAULT: 2, OTHER_ALLY: 4},
        own_skill_or_coin_potency_gain=1,
        activations_in_limit_window=0,
    )


def test_nightly_stroll_calculates_candidate_bonus(
    nightly_stroll_pair, nightly_stroll_context
):
    result = assess_poise_support_pair(
        *nightly_stroll_pair, {"Pride": 3}, context=nightly_stroll_context
    )

    assert result["condition_checks"] == {
        "owned_requirement_met": True,
        "recipient_has_poise": True,
        "recipient_selected": True,
        "own_skill_or_coin_potency_gain_occurred": True,
        "activation_limit_available": True,
    }
    assert result["effect_status"] == "evaluated_candidate"
    assert result["effect_value"] == 2
    assert result["support_effect"]["mechanics_verified"] is False
    assert result["support_effect"]["target_standard_verified"] is False
    assert result["support_effect"]["potency_delta"] is None
    assert result["activation_limit"]["reset_scope"] == "unknown"


@pytest.mark.parametrize(
    ("resources", "overrides", "condition", "expected_check"),
    [
        pytest.param({"Pride": 2}, {}, "owned_requirement_met", False, id="low-pride"),
        pytest.param({}, {}, "owned_requirement_met", None, id="unknown-pride"),
        pytest.param(
            {"Pride": 3}, {"ally_poise_potency": {MEURSAULT: 0, OTHER_ALLY: 4}},
            "recipient_has_poise", False, id="recipient-without-poise",
        ),
        pytest.param(
            {"Pride": 3}, {"ally_poise_potency": {MEURSAULT: 2, OTHER_ALLY: 1}},
            "recipient_selected", False, id="positive-ally-has-less",
        ),
        pytest.param(
            {"Pride": 3}, {"ally_poise_potency": {MEURSAULT: 2, OTHER_ALLY: None}},
            "recipient_selected", None, id="other-ally-poise-unknown",
        ),
        pytest.param(
            {"Pride": 3}, {"ally_poise_potency": {MEURSAULT: 2, OTHER_ALLY: 0}},
            "recipient_selected", None, id="zero-poise-ally-filtering-unknown",
        ),
        pytest.param(
            {"Pride": 3}, {"own_skill_or_coin_potency_gain": 0},
            "own_skill_or_coin_potency_gain_occurred", False, id="no-own-potency-gain",
        ),
        pytest.param(
            {"Pride": 3}, {"own_skill_or_coin_potency_gain": None},
            "own_skill_or_coin_potency_gain_occurred", None, id="gain-event-unknown",
        ),
        pytest.param(
            {"Pride": 3}, {"activations_in_limit_window": 2},
            "activation_limit_available", False, id="limit-exhausted",
        ),
        pytest.param(
            {"Pride": 3}, {"activations_in_limit_window": None},
            "activation_limit_available", None, id="applicable-count-unknown",
        ),
    ],
)
def test_nightly_stroll_checks_failed_and_unknown_conditions(
    nightly_stroll_pair, nightly_stroll_context, resources, overrides, condition,
    expected_check,
):
    result = assess_poise_support_pair(
        *nightly_stroll_pair, resources,
        context=replace(nightly_stroll_context, **overrides),
    )

    assert result["condition_checks"][condition] is expected_check
    if expected_check is False:
        assert (result["effect_status"], result["effect_value"]) == ("inactive_candidate", 0)
    else:
        assert (result["effect_status"], result["effect_value"]) == ("unknown", None)


@pytest.mark.parametrize(
    ("deployment_order", "expected_selection", "status", "bonus"),
    [
        (None, None, "unknown", None),
        ((MEURSAULT, OTHER_ALLY), True, "evaluated_candidate", 2),
        ((OTHER_ALLY, MEURSAULT), False, "inactive_candidate", 0),
    ],
)
def test_nightly_stroll_tie_uses_supplied_deployment_order(
    nightly_stroll_pair, nightly_stroll_context, deployment_order, expected_selection,
    status, bonus,
):
    context = replace(
        nightly_stroll_context,
        ally_poise_potency={MEURSAULT: 2, OTHER_ALLY: 2},
        deployment_order=deployment_order,
        activations_in_limit_window=1,
    )

    result = assess_poise_support_pair(*nightly_stroll_pair, {"Pride": 3}, context=context)

    assert result["condition_checks"]["recipient_selected"] is expected_selection
    assert result["condition_checks"]["activation_limit_available"] is True
    assert (result["effect_status"], result["effect_value"]) == (status, bonus)


def test_nightly_stroll_requires_numeric_evidence(nightly_stroll_pair, nightly_stroll_context):
    active, support = nightly_stroll_pair
    support["raw_clause_text"] = support["raw_clause_text"].replace("gains 2 more", "gains more")

    result = assess_poise_support_pair(
        active, support, {"Pride": 3}, context=nightly_stroll_context
    )

    assert (result["effect_status"], result["effect_value"]) == ("unknown", None)


@pytest.fixture
def bestow_clauses():
    # Both original clauses belong to the same passive in clause staging.
    source = {
        "source_component_key": "blade-lineage-salsu-yi-sang:passives:1",
        "source_group": "passives",
        "component_name": "Bestow",
        "source_url": "https://limbusdeck.com/en/database/identities/blade-lineage-salsu-yi-sang",
        "source_snapshot_sha256": (
            "fe12d8a18b6f9b0c40059e6dd7e5e181efe79cc6e457bf4835028e21ace4c9b0"
        ),
        "target_standard": {"identity_level": 65, "identity_uptie": 4},
    }
    requirement = {
        **source,
        "clause_index": 0,
        "raw_clause_text": "Support Bestow Pride x 3 Owned , Own 3+ Pride sin resources",
    }
    effect = {
        **source,
        "clause_index": 1,
        "bracket_marker": " Ally ",
        "raw_clause_text": (
            "Poise Count +1 1 ally that has the highest SP gains "
            "+1 more Poise Count from Skills effects"
        ),
        "candidate_roles": ["count_gain_candidate", "ally_poise_gain_amplification"],
    }
    return effect, requirement


@pytest.mark.parametrize(
    ("resources", "expected_status", "owned_met"),
    [
        ({"Pride": 3}, "active", True),
        ({"Pride": 2}, "inactive", False),
        ({}, "unknown", None),
    ],
)
def test_bestow_reuses_owned_check_with_split_provenance(
    nightly_stroll_pair, nightly_stroll_context, bestow_clauses,
    resources, expected_status, owned_met,
):
    active, nightly_stroll = nightly_stroll_pair
    bestow, requirement = bestow_clauses
    nightly_result = assess_poise_support_pair(
        active, nightly_stroll, resources, context=nightly_stroll_context
    )
    bestow_result = assess_poise_support_pair(
        active, bestow, resources, context=nightly_stroll_context,
        support_requirement_candidate=requirement,
    )

    assert bestow_result["resource_activation"] == nightly_result["resource_activation"]
    assert bestow_result["resource_activation"]["status"] == expected_status
    assert bestow_result["condition_checks"] == {"owned_requirement_met": owned_met}
    assert (bestow_result["effect_status"], bestow_result["effect_value"]) == ("unknown", None)
    assert bestow_result["activation_limit"] is None

    for result_key, clause in (
        ("support_effect", bestow),
        ("resource_requirement_effect", requirement),
    ):
        effect = bestow_result[result_key]
        assert effect["source_text"] == clause["raw_clause_text"]
        assert effect["source_url"] == clause["source_url"]
        assert effect["source_snapshot_sha256"] == clause["source_snapshot_sha256"]
        assert effect["source_component_key"] == clause["source_component_key"]
        assert effect["source_clause_index"] == clause["clause_index"]
        assert effect["mechanics_verified"] is False
        assert effect["target_standard_verified"] is False
        assert effect["potency_delta"] is None
        assert effect["count_delta"] is None


def test_bestow_missing_requirement_clause_stays_unknown(
    nightly_stroll_pair, nightly_stroll_context, bestow_clauses,
):
    active, _ = nightly_stroll_pair
    bestow, _ = bestow_clauses

    result = assess_poise_support_pair(
        active, bestow, {"Pride": 3}, context=nightly_stroll_context
    )

    assert result["resource_activation"]["status"] == "unknown"
    assert (result["effect_status"], result["effect_value"]) == ("unknown", None)


@pytest.mark.parametrize(
    "mismatch",
    [
        {"source_component_key": "blade-lineage-salsu-don-quixote:passives:1"},
        {
            "source_snapshot_sha256": (
                "0aac33a6d745f15065ca52e3ea64a8f0af6e3cf56c0266583622f7228a9762a7"
            )
        },
    ],
    ids=["component", "snapshot"],
)
def test_split_requirement_rejects_unrelated_evidence(
    nightly_stroll_pair, bestow_clauses, mismatch,
):
    active, _ = nightly_stroll_pair
    bestow, requirement = bestow_clauses

    with pytest.raises(ValueError, match="same passive source"):
        assess_poise_support_pair(
            active, bestow, {"Pride": 3},
            support_requirement_candidate={**requirement, **mismatch},
        )


FAUST = "blade-lineage-salsu-faust"
DON_QUIXOTE = "blade-lineage-salsu-don-quixote"
YI_SANG = "blade-lineage-salsu-yi-sang"


@pytest.fixture
def poise_report_inputs(nightly_stroll_pair, bestow_clauses):
    meursault, nightly_stroll = nightly_stroll_pair
    bestow, requirement = bestow_clauses
    faust = {
        "source_component_key": f"{FAUST}:skills:0",
        "source_group": "skills",
        "component_name": "Moonlit Blade Dance",
        "clause_index": 1,
        "bracket_marker": "On Use",
        "raw_clause_text": "Gain +2 Poise Count 2 .",
        "source_url": f"https://limbusdeck.com/en/database/identities/{FAUST}",
        "candidate_roles": ["count_gain_candidate"],
    }
    return {
        "active_sinners_by_slug": {MEURSAULT: "Meursault", FAUST: "Faust"},
        "support_sinners_by_slug": {DON_QUIXOTE: "Don Quixote", YI_SANG: "Yi Sang"},
        "interactions": [
            PoiseSupportInteraction(
                meursault, nightly_stroll,
                context=PoiseSupportContext(
                    ally_poise_potency={MEURSAULT: 2, FAUST: 4},
                    own_skill_or_coin_potency_gain=1,
                    activations_in_limit_window=0,
                ),
            ),
            PoiseSupportInteraction(
                faust, bestow,
                context=PoiseSupportContext(),
                support_requirement_candidate=requirement,
            ),
        ],
    }


def test_poise_interaction_report_preserves_mixed_statuses_and_provenance(
    poise_report_inputs,
):
    report = assess_poise_support_interactions(
        **poise_report_inputs, owned_resources={"Pride": 3}
    )
    nightly, bestow = report["interactions"]

    assert nightly["passive_name"] == "Nightly Stroll"
    assert nightly["support_identity"] == {"slug": DON_QUIXOTE, "sinner": "Don Quixote"}
    assert nightly["recipient_identity"] == {"slug": MEURSAULT, "sinner": "Meursault"}
    assert nightly["mechanic"] == "Poise"
    assert nightly["effect_type"] == "gain_amplification"
    assert all(nightly["condition_checks"].values())
    assert nightly["unknown_conditions"] == []
    assert nightly["effect_value"] == 2
    assert nightly["effect_unit"] == "poise_potency"

    assert bestow["support_identity"] == {"slug": YI_SANG, "sinner": "Yi Sang"}
    assert bestow["recipient_identity"] == {"slug": FAUST, "sinner": "Faust"}
    assert bestow["passive_name"] == "Bestow"
    assert bestow["resource_activation"]["status"] == "active"
    assert bestow["condition_checks"] == {"owned_requirement_met": True}
    assert bestow["effect_reason"] == "unsupported_effect_rule"
    assert bestow["unknown_conditions"] == ["effect_rule"]
    assert bestow["effect_value"] is None
    assert bestow["effect_unit"] is None

    bestow_input = poise_report_inputs["interactions"][1]
    for key, raw in (
        ("active_effect", bestow_input.active_candidate),
        ("support_effect", bestow_input.support_candidate),
        ("resource_requirement_effect", bestow_input.support_requirement_candidate),
    ):
        evidence = bestow["provenance"][key]
        assert evidence["source_text"] == raw["raw_clause_text"]
        assert evidence["source_url"] == raw["source_url"]
        assert evidence["source_clause_index"] == raw["clause_index"]
        assert evidence["source_snapshot_sha256"] == raw.get("source_snapshot_sha256")
        assert evidence["semantic_review_status"] == "pending"
    for row in (nightly, bestow):
        assert row["verification"] == {
            "mechanics_verified": False, "target_standard_verified": False
        }

    assert report["summary"]["resource_status_counts"] == {"active": 2}
    assert report["summary"]["effect_status_counts"] == {
        "evaluated_candidate": 1, "unknown": 1
    }
    assert report["summary"]["verified_total"] is None
    assert report["summary"]["aggregation_reason"] == "pair_effect_stacking_unverified"


def test_report_without_battle_or_resource_context_explains_unknowns(poise_report_inputs):
    poise_report_inputs["interactions"] = [
        replace(pair, context=None) for pair in poise_report_inputs["interactions"]
    ]

    report = assess_poise_support_interactions(**poise_report_inputs)

    for row in report["interactions"]:
        assert row["resource_activation"]["status"] == "unknown"
        assert row["resource_activation"]["reason"] == "Owned resources not provided"
        assert row["effect_reason"] == "missing_battle_context"
        assert set(row["unknown_conditions"]) == {"owned_requirement_met", "battle_context"}
        assert row["effect_value"] is None
    assert report["summary"]["verified_total"] is None


def test_report_leaves_poised_target_unknown_if_an_ally_is_missing(poise_report_inputs):
    nightly, bestow = poise_report_inputs["interactions"]
    poise_report_inputs["interactions"] = [
        replace(nightly, context=replace(nightly.context, ally_poise_potency={MEURSAULT: 2})),
        bestow,
    ]

    report = assess_poise_support_interactions(
        **poise_report_inputs, owned_resources={"Pride": 3}
    )

    row = report["interactions"][0]
    assert row["effect_status"] == "unknown"
    assert row["effect_reason"] == "unknown_conditions"
    assert row["unknown_conditions"] == ["recipient_selected"]
    assert row["effect_value"] is None
    assert report["summary"]["verified_total"] is None


def test_report_does_not_promote_a_candidate_only_total(poise_report_inputs):
    poise_report_inputs["interactions"] = poise_report_inputs["interactions"][:1]

    report = assess_poise_support_interactions(
        **poise_report_inputs, owned_resources={"Pride": 3}
    )

    assert report["interactions"][0]["effect_value"] == 2
    assert report["summary"]["effect_status_counts"] == {"evaluated_candidate": 1}
    assert report["summary"]["verified_total"] is None


@pytest.mark.parametrize(
    ("roster", "slug", "sinner", "message"),
    [
        ("support_sinners_by_slug", MEURSAULT, "Meursault", "both active and support"),
        ("support_sinners_by_slug", "lcb-sinner-meursault", "Meursault", "distinct known Sinners"),
        ("active_sinners_by_slug", "lcb-sinner-meursault", " meursault ", "distinct known Sinners"),
        ("support_sinners_by_slug", "lcb-sinner-yi-sang", "Yi Sang", "distinct known Sinners"),
    ],
    ids=["same-identity-both-roles", "same-sinner-both-roles", "duplicate-active", "duplicate-support"],
)
def test_report_rejects_duplicate_roster_sinners(
    poise_report_inputs, roster, slug, sinner, message,
):
    poise_report_inputs[roster][slug] = sinner

    with pytest.raises(ValueError, match=message):
        assess_poise_support_interactions(**poise_report_inputs)


def test_report_rejects_a_pair_outside_the_declared_roster(poise_report_inputs):
    del poise_report_inputs["support_sinners_by_slug"][YI_SANG]

    with pytest.raises(ValueError, match="active and support roster roles"):
        assess_poise_support_interactions(**poise_report_inputs)


def test_report_rejects_bench_identity_in_battle_context(poise_report_inputs):
    nightly, _ = poise_report_inputs["interactions"]
    poise_report_inputs["interactions"] = [
        replace(nightly, context=replace(nightly.context, deployment_order=(DON_QUIXOTE,)))
    ]

    with pytest.raises(ValueError, match="distinct active Identity slugs"):
        assess_poise_support_interactions(**poise_report_inputs)


def test_report_rejects_combat_passive_in_support_slot(poise_report_inputs):
    nightly, _ = poise_report_inputs["interactions"]
    combat = {
        **nightly.support_candidate,
        "source_component_key": f"{DON_QUIXOTE}:passives:0",
        "component_name": "Collective Breathing",
        "raw_clause_text": "Combat Collective Breathing Pride x 2 Res",
    }
    poise_report_inputs["interactions"] = [replace(nightly, support_candidate=combat)]

    with pytest.raises(ValueError, match="combat passive"):
        assess_poise_support_interactions(**poise_report_inputs)


HEATHCLIFF = "lcb-sinner-heathcliff"


@pytest.fixture
def poise_discovery_inputs(nightly_stroll_pair, bestow_clauses):
    active, nightly = nightly_stroll_pair
    bestow, requirement = bestow_clauses

    def support_snapshot(passive, text):
        return {
            "source_url": passive["source_url"],
            "source_snapshot": {"sha256": passive["source_snapshot_sha256"]},
            "target_standard": passive["target_standard"],
            "passives": [
                {"type": "combat"},
                {"type": "support", "name": passive["component_name"], "text": text},
            ],
        }

    # Excerpts from the saved Identity snapshots keep these tests independent
    # of the availability of the workspace's collected datasets.
    return {
        "active_sinners_by_slug": {MEURSAULT: "Meursault", HEATHCLIFF: "Heathcliff"},
        "support_sinners_by_slug": {DON_QUIXOTE: "Don Quixote", YI_SANG: "Yi Sang"},
        "identity_snapshots": {
            MEURSAULT: {
                "source_url": active["source_url"],
                "source_snapshot": {
                    "sha256": "29f6c29f4dacb0d2cb9a572e2defc077a629c3ff689a711cc86eeb1d07f5efe1",
                },
                "skills": [
                    {
                        "name": "Draw of the Sword",
                        "slot": 1,
                        "sin": "Pride",
                        "effects_text": (
                            "[On Use] Gain +2 Poise Count 1 . "
                            "[On Hit] Gain 1 Poise 2 . [On Hit] Gain 1 Poise"
                        ),
                    },
                    {"name": "Acupuncture", "slot": 2, "effects_text": "[On Use] Gain +3 Poise Count"},
                    {"name": "Yield My Flesh", "slot": 3, "effects_text": "[Clash Win] Gain 5 Poise"},
                ],
                "defense_skills": [{"name": "Overthrow", "text": "[On Hit] Gain 2 Poise"}],
            },
            HEATHCLIFF: {
                "skills": [
                    {"name": "Bat Bash", "slot": 1, "effects_text": "[On Hit] Inflict 3 Tremor"},
                    {
                        "name": "Smackdown",
                        "slot": 2,
                        "effects_text": "[On Use] Gain 1 Attack Power Up and Damage Up next turn",
                    },
                    {"name": "Upheaval", "slot": 3, "effects_text": "[On Hit] Trigger Tremor Burst"},
                ],
                "defense_skills": [{"name": "Counter", "text": "Counter Base Power 7"}],
            },
            DON_QUIXOTE: support_snapshot(nightly, nightly["raw_clause_text"]),
            YI_SANG: support_snapshot(
                bestow, f"{requirement['raw_clause_text']} [ Ally ] {bestow['raw_clause_text']}"
            ),
        },
    }


def _discovered_links(report):
    return {
        (row["recipient_identity"]["slug"], row["passive_name"]): row
        for row in report["interactions"]
    }


def test_poise_discovery_finds_supported_passives_and_preserves_evidence(poise_discovery_inputs):
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources={"Pride": 3}
    )
    links = _discovered_links(report)

    assert report["status_counts"] == {"potential": 2, "unknown": 2}
    for passive, unit, selector in (
        ("Nightly Stroll", "poise_potency", "least_poise"),
        ("Bestow", "poise_count", "highest_sp"),
    ):
        found = links[MEURSAULT, passive]
        assert found["status"] == "potential"
        assert found["rule"]["required_gain_unit"] == unit
        assert found["rule"]["recipient_selector"] == selector
        assert found["recipient_selection"] == "unknown"
        assert found["resource_activation"]["status"] == "active"
        assert "effect_value" not in found
        assert "score" not in found
        unmatched = links[HEATHCLIFF, passive]
        assert unmatched["skill_gain_evidence_complete"] is True
        assert unmatched["reason"] == "skill_gain_coverage_unverified"

        evidence = found["provenance"]
        support_effect = evidence["support_effect"]
        assert support_effect["source_snapshot_sha256"] == evidence["support_snapshot"]["sha256"]
        assert support_effect["conditions_status"] == "parsed_candidate"
        assert support_effect["mechanics_verified"] is False
        assert support_effect["target_standard_verified"] is False
        skill = evidence["matching_skill_effects"][0]
        assert skill["component_name"] == "Draw of the Sword"
        assert skill["effect"]["source_component_key"] == f"{MEURSAULT}:skills:0"
        assert skill["effect"]["source_clause_index"] is None
        assert skill["effect"]["source_snapshot_sha256"] == evidence["active_snapshot"]["sha256"]
        assert skill["effect"]["mechanics_verified"] is False
        assert all(fragment in skill["effect"]["source_text"] for fragment in skill["gain_fragments"])
    assert "score" not in report


@pytest.mark.parametrize(
    "description",
    [
        "UNKNOWN_FROM_SOURCE",
        "[On Use] Gain Poise from an unclear source",
        "[On Use] Apply 2 Poise to an ally",
        "1 . [On Hit] Gain 2 Poise next turn",
        "[Clash Lose] After getting hit, use 'To Claim Their Bones' Skill",
    ],
)
def test_discovery_leaves_unresolved_skill_evidence_unknown(poise_discovery_inputs, description):
    poise_discovery_inputs["identity_snapshots"][HEATHCLIFF]["skills"][0][
        "effects_text"
    ] = description
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources={"Pride": 3}
    )

    row = _discovered_links(report)[HEATHCLIFF, "Nightly Stroll"]
    assert row["status"] == "unknown"
    assert row["reason"] == "skill_gain_evidence_incomplete"
    assert row["skill_gain_evidence_complete"] is False
    assert row["provenance"]["matching_skill_effects"] == []


@pytest.mark.parametrize(
    ("description", "applicable", "unmatched"),
    [
        ("[On Use] Gain +2 Poise Count 1 .", "Bestow", "Nightly Stroll"),
        ("[On Hit] Gain 1 Poise", "Nightly Stroll", "Bestow"),
    ],
)
def test_discovery_does_not_mix_count_and_potency(
    poise_discovery_inputs, description, applicable, unmatched
):
    snapshots = poise_discovery_inputs["identity_snapshots"]
    # One explicit unit establishes only its own interaction.
    snapshots[MEURSAULT]["skills"] = [
        {"name": "Skill with explicit gain", "slot": 1, "effects_text": description},
        *snapshots[HEATHCLIFF]["skills"][1:],
    ]
    snapshots[MEURSAULT]["defense_skills"] = snapshots[HEATHCLIFF]["defense_skills"]
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources={"Pride": 3}
    )

    links = _discovered_links(report)
    assert links[MEURSAULT, applicable]["status"] == "potential"
    assert links[MEURSAULT, unmatched]["status"] == "unknown"
    assert links[MEURSAULT, unmatched]["provenance"]["matching_skill_effects"] == []


@pytest.mark.parametrize(
    ("resources", "activation_status"),
    [
        ({"Pride": 3}, "active"),
        ({"Pride": 2}, "inactive"),
        ({"Pride": 0}, "inactive"),
        (None, "unknown"),
        ({"Lust": 10}, "unknown"),
        ({"Pride": None}, "unknown"),
    ],
)
def test_discovery_keeps_owned_activation_separate(
    poise_discovery_inputs, resources, activation_status
):
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources=resources
    )
    links = _discovered_links(report)
    for passive in ("Nightly Stroll", "Bestow"):
        row = links[MEURSAULT, passive]
        assert (row["status"], row["reason"]) == ("potential", "matching_skill_gain")
        assert row["resource_activation"]["status"] == activation_status
        assert row["provenance"]["matching_skill_effects"]
        unmatched = links[HEATHCLIFF, passive]
        assert unmatched["status"] == "unknown"
        assert unmatched["resource_activation"]["status"] == activation_status


@pytest.mark.parametrize(
    ("slug", "message"),
    [(MEURSAULT, "both active and support"), ("lcb-sinner-meursault", "distinct known Sinners")],
)
def test_discovery_rejects_duplicate_sinners(poise_discovery_inputs, slug, message):
    poise_discovery_inputs["support_sinners_by_slug"][slug] = "Meursault"
    with pytest.raises(ValueError, match=message):
        discover_poise_support_interactions(**poise_discovery_inputs)


def test_discovery_requires_the_passive_rule_in_source_text(poise_discovery_inputs):
    passives = poise_discovery_inputs["identity_snapshots"][YI_SANG]["passives"]
    passives[1]["text"] = "Support Bestow Pride x 3 Owned"
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources={"Pride": 3}
    )

    row = _discovered_links(report)[MEURSAULT, "Bestow"]
    assert row["resource_activation"]["status"] == "active"
    assert (row["status"], row["reason"]) == ("unknown", "unsupported_or_missing_passive_rule")


def test_discovery_does_not_infer_absence_from_duplicate_skill_slots(poise_discovery_inputs):
    poise_discovery_inputs["identity_snapshots"][HEATHCLIFF]["skills"][2]["slot"] = 2
    report = discover_poise_support_interactions(
        **poise_discovery_inputs, owned_resources={"Pride": 3}
    )

    row = _discovered_links(report)[HEATHCLIFF, "Nightly Stroll"]
    assert (row["status"], row["reason"]) == ("unknown", "skill_gain_evidence_incomplete")


@pytest.mark.parametrize("group", ["skills", "defense_skills", None])
def test_discovery_keeps_missing_skill_groups_unknown(poise_discovery_inputs, group):
    snapshots = poise_discovery_inputs["identity_snapshots"]
    if group is None:
        del snapshots[HEATHCLIFF]
    else:
        del snapshots[HEATHCLIFF][group]

    report = discover_poise_support_interactions(**poise_discovery_inputs)

    row = _discovered_links(report)[HEATHCLIFF, "Nightly Stroll"]
    assert (row["status"], row["reason"]) == ("unknown", "skill_gain_evidence_incomplete")
    assert row["skill_gain_evidence_complete"] is False


@pytest.mark.parametrize(
    "source_metadata",
    [{"collection_issues": ["incomplete_attack_skills"]}, {"status": "needs_review"}],
)
def test_discovery_respects_collection_warnings(poise_discovery_inputs, source_metadata):
    snapshots = poise_discovery_inputs["identity_snapshots"]
    snapshots[HEATHCLIFF].update(source_metadata)
    snapshots[MEURSAULT].update(source_metadata)

    report = discover_poise_support_interactions(**poise_discovery_inputs)

    links = _discovered_links(report)
    unmatched = links[HEATHCLIFF, "Nightly Stroll"]
    assert (unmatched["status"], unmatched["reason"]) == (
        "unknown", "skill_gain_evidence_incomplete",
    )
    assert unmatched["skill_gain_evidence_complete"] is False
    matched = links[MEURSAULT, "Nightly Stroll"]
    assert matched["status"] == "potential"
    assert matched["skill_gain_evidence_complete"] is False


def test_discovery_uptie_field_cannot_prove_skill_coverage(poise_discovery_inputs):
    snapshot = poise_discovery_inputs["identity_snapshots"][HEATHCLIFF]
    snapshot.update(target_standard_verified_by_page=True, collection_issues=[])

    report = discover_poise_support_interactions(**poise_discovery_inputs)

    row = _discovered_links(report)[HEATHCLIFF, "Bestow"]
    assert (row["status"], row["reason"]) == ("unknown", "skill_gain_coverage_unverified")


def test_discovery_can_find_defense_skill_gain_with_incomplete_main_skills(poise_discovery_inputs):
    del poise_discovery_inputs["identity_snapshots"][MEURSAULT]["skills"]

    report = discover_poise_support_interactions(**poise_discovery_inputs)

    links = _discovered_links(report)
    row = links[MEURSAULT, "Nightly Stroll"]
    assert row["status"] == "potential"
    assert row["skill_gain_evidence_complete"] is False
    (skill,) = row["provenance"]["matching_skill_effects"]
    assert skill["effect"]["source_component_key"] == f"{MEURSAULT}:defense_skills:0"
    assert links[MEURSAULT, "Bestow"]["status"] == "unknown"


def test_poise_team_features_count_links_and_preserve_provenance(poise_discovery_inputs):
    result = build_poise_support_team_features(**poise_discovery_inputs)

    assert set(result) == {
        "features", "available_interaction_types", "sin_requirements", "interactions",
    }
    assert result["features"] == {
        "potential_poise_potency_interactions": 1,
        "potential_poise_count_interactions": 1,
        "unknown_interactions": 2,
        "not_applicable_interactions": 0,
        "verified_potential_interactions": 0,
        "candidate_potential_interactions": 2,
        "evaluated_interactions": 4,
        "unknown_interaction_fraction": 0.5,
    }
    assert result["available_interaction_types"] == [
        {"mechanic": "Poise", "effect_type": "gain_amplification", "gain_unit": unit}
        for unit in ("poise_count", "poise_potency")
    ]
    assert len(result["sin_requirements"]) == 2
    links = _discovered_links(result)
    for name in ("Nightly Stroll", "Bestow"):
        row = links[MEURSAULT, name]
        assert row["verification_status"] == "candidate"
        assert "score" not in row and "effect_value" not in row
        support_effect = row["provenance"]["support_effect"]
        requirements = result["sin_requirements"][support_effect["source_component_key"]]
        assert requirements["support_identity"] == row["support_identity"]
        assert requirements["passive_name"] == name
        assert requirements["conditions_status"] == "parsed_candidate"
        condition, = requirements["conditions"]
        assert condition == {
            "condition_type": "sin_resources_owned",
            "sin": "pride",
            "required_amount": 3,
            "source_fragment": "Pride x 3 Owned",
            "verification_status": "parsed_candidate",
        }
        assert condition["source_fragment"] in support_effect["source_text"]
        skill = row["provenance"]["matching_skill_effects"][0]
        assert skill["component_name"] == "Draw of the Sword"
        assert skill["effect"]["source_snapshot_sha256"]
        assert links[HEATHCLIFF, name]["verification_status"] is None


@pytest.mark.parametrize(("pride", "expected"), [(3, "active"), (2, "inactive"), (None, "unknown")])
def test_poise_team_features_keep_owned_activation_separate(poise_discovery_inputs, pride, expected):
    baseline = build_poise_support_team_features(**poise_discovery_inputs)
    result = build_poise_support_team_features(
        **poise_discovery_inputs, owned_resources={"Pride": pride}
    )

    for key in ("features", "available_interaction_types", "sin_requirements"):
        assert result[key] == baseline[key]
    for row, original in zip(result["interactions"], baseline["interactions"], strict=True):
        assert row["resource_activation"]["status"] == expected
        assert row == {**original, "resource_activation": row["resource_activation"]}


def test_poise_team_features_keep_missing_resource_and_skill_evidence_unknown(poise_discovery_inputs):
    snapshots = poise_discovery_inputs["identity_snapshots"]
    del snapshots[MEURSAULT]
    del snapshots[YI_SANG]
    nightly = snapshots[DON_QUIXOTE]["passives"][1]
    nightly["text"] = nightly["text"].replace("Pride x 3 Owned", "")

    result = build_poise_support_team_features(**poise_discovery_inputs)

    assert result["features"]["unknown_interactions"] == 4
    assert result["features"]["unknown_interaction_fraction"] == 1.0
    assert result["features"]["not_applicable_interactions"] == 0
    assert result["available_interaction_types"] == []
    requirement, = result["sin_requirements"].values()
    assert requirement["conditions_status"] == "unparsed"
    assert requirement["conditions"] is None
    assert all(row["resource_activation"]["status"] == "unknown" for row in result["interactions"])


def test_poise_team_features_have_stable_shape_for_empty_reports():
    report = build_poise_support_team_features(
        {}, active_sinners_by_slug={MEURSAULT: "Meursault"}, support_sinners_by_slug={}
    )

    assert report == {
        "features": {
            "potential_poise_potency_interactions": 0,
            "potential_poise_count_interactions": 0,
            "unknown_interactions": 0,
            "not_applicable_interactions": 0,
            "verified_potential_interactions": 0,
            "candidate_potential_interactions": 0,
            "evaluated_interactions": 0,
            "unknown_interaction_fraction": None,
        },
        "available_interaction_types": [],
        "sin_requirements": {},
        "interactions": [],
    }


def test_poise_team_features_reject_duplicate_sinners(poise_discovery_inputs):
    poise_discovery_inputs["support_sinners_by_slug"]["lcb-sinner-meursault"] = "Meursault"

    with pytest.raises(ValueError, match="distinct known Sinners"):
        build_poise_support_team_features(**poise_discovery_inputs)


@pytest.mark.parametrize("target_verified", [True, False])
def test_poise_team_features_count_only_reported_negatives_and_verified_links(
    poise_discovery_inputs, monkeypatch, target_verified
):
    # Simulate reviewed discovery output solely to test aggregation.
    discovery = discover_poise_support_interactions(**poise_discovery_inputs)
    links = _discovered_links(discovery)
    nightly = links[MEURSAULT, "Nightly Stroll"]["provenance"]
    effects = (
        nightly["support_effect"],
        *(skill["effect"] for skill in nightly["matching_skill_effects"]),
    )
    for effect in effects:
        effect.update(
            mechanics_verified=True,
            target_standard_verified=target_verified,
            semantic_review_status="verified",
        )
    links[HEATHCLIFF, "Bestow"].update(
        status="not_applicable", reason="reviewed_skill_gain_absent"
    )
    discovery["status_counts"] = {"potential": 2, "unknown": 1, "not_applicable": 1}
    monkeypatch.setattr(
        support_effect_utility, "discover_poise_support_interactions", lambda *a, **kw: discovery
    )

    report = build_poise_support_team_features(**poise_discovery_inputs)

    expected_status = "verified" if target_verified else "candidate"
    assert _discovered_links(report)[MEURSAULT, "Nightly Stroll"]["verification_status"] == expected_status
    assert report["features"]["verified_potential_interactions"] == (1 if target_verified else 0)
    assert report["features"]["candidate_potential_interactions"] == (1 if target_verified else 2)
    assert report["features"]["not_applicable_interactions"] == 1
    assert report["features"]["unknown_interaction_fraction"] == 0.25
