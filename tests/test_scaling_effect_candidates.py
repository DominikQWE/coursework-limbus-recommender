from collections import defaultdict

import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.recommendation_evidence import component_effects, ego_effects, team_evidence
from src.recommender import team_mechanical_analysis as analysis


def scaled(rows):
    return [row for row in rows if row.effect_id.startswith("scaling-status-")]


def scale(effect):
    return next(row for row in effect.conditions if "step" in row)


def parse(text, *, group="skills", named=()):
    return scaled(component_effects(
        "fixture", {"source_url": "https://example.test", "source_snapshot": {"sha256": "a" * 64}},
        [{"effects_text": text}], group=group, entity_type="identity_skill", text_key="effects_text",
        named_statuses=named, include_scaling=True,
    ))


def test_explicit_step_power_cap_and_unknown_fields_survive_round_trip():
    text = "[On Use] Coin Power +2 for every 3 Sinking Count on the main target (max +6) 1 ."
    [effect] = parse(text)
    row = scale(effect)
    assert (row["step"], row["bonus_per_step"], row["max_bonus"]) == (3, 2, 6)
    assert row["output_unit"] == "coin_power" and row["operands"][0]["unit"] == "count"
    assert row["operands"][0]["target_scope"] == "main target"
    assert row["rounding"] is None and row["evaluation_timing"] is None
    assert effect.source_text == text and effect.source_snapshot_sha256 == "a" * 64
    assert (effect.source_component_key, effect.trigger, effect.recipient) == ("fixture:skills:0", "on_use", "self")
    assert not effect.mechanics_verified and not effect.target_standard_verified
    assert MechanicEffect(**effect.to_dict()) == effect == parse(text)[0]
    [uncapped] = parse("[On Hit] Deal +0.5% damage for every Burn on target")
    assert scale(uncapped)["max_bonus"] is None and scale(uncapped)["operands"][0]["unit"] is None
    assert scale(uncapped)["step_source"] == "per_unit_wording"
    assert scale(uncapped)["field_status"]["max_bonus"] == "unknown"
    assert scale(uncapped)["field_status"]["operands"][0]["unit"] == "unknown"


def test_distinct_operands_mixed_conditions_and_scope():
    [effect] = parse(
        "[On Use] If target has 4+ Bleed Count, Final Power +1 for every 6 "
        "(Rupture Potency on self + Sinking Count on target) (max 2)"
    )
    assert effect.conditions[0] == {"condition_type": "target_status_at_least", "mechanic": "Bleed",
                                    "amount": 4, "unit": "count"}
    row = scale(effect)
    assert row["condition_type"] == "status_sum_scaling"
    assert [(item["mechanic"], item["unit"], item["recipient"]) for item in row["operands"]] == [
        ("Rupture", "potency", "self"), ("Sinking", "count", "target"),
    ]
    [resonance] = parse("[On Use] The final Coin gains Final Power +1 for every highest Reson. up to +4")
    assert scale(resonance)["operands"][0]["unit"] == "resonance"
    assert scale(resonance)["scope"] == "the_final_coin" and scale(resonance)["max_bonus"] == 4
    assert scale(resonance)["operands"][0]["resonance_type"] is None


@pytest.mark.parametrize("text", [
    "[On Use] Coin Power +1 for every 4 Tremor Potency on target (max 2 or 4)",
    "[On Use] Coin Power +1 for every 4 Tremor on target or for every 2 Burn on target (max 2)",
    "[On Use] Coin Power +1 for every 4 (Tremor - Burn) on target (max 2)",
    "[On Use] Coin Power +1 for every 4 Burn on target (max 10%)",
    "[On Use] Coin Power +1 for every 0 Sinking Count on target (max 2)",
    "[On Use] Coin Power +1 for every N Sinking Count on target (max 2)",
    "[On Use] Coin Power +1 for every 4 Poise Potency on self (max 2)",
])
def test_unknown_formulas_conflicting_scopes_and_poise_owned_rules_are_skipped(text):
    assert not parse(text)


def test_independent_bullets_keep_same_origin_and_distinct_ids():
    text = "[On Use] Apply the following effects: - Final Power +1 for every 6 Burn on all targets (max 4) " \
           "- Deal +1.5% damage for every 1 Burn on all targets (max 30%)"
    effects = parse(text, group="alternative_skills")
    assert len(effects) == 2 and len({row.effect_id for row in effects}) == 2
    assert all(row.source_text == text and row.source_group == "alternative_skills" for row in effects)
    assert [scale(row)["bonus_per_step"] for row in effects] == [1, 1.5]
    assert all(scale(row)["operands"][0]["target_scope"] == "all targets" for row in effects)


@pytest.mark.parametrize(("slug", "role", "mechanic", "unit", "cap"), [
    ("firefist-office-survivor-gregor", "support", "Burn", None, 20),
    ("liu-assoc-south-section-4-ishmael", "combat", "Burn", "count", 30),
])
def test_real_identity_passives_preserve_role_and_literal_units(slug, role, mechanic, unit, cap):
    snapshot = staging.read_json(staging.ROOT / staging.IDENTITY_RUN / f"{slug}.json")
    [effect] = scaled(component_effects(
        slug, snapshot, snapshot["passives"], group="passives", entity_type="identity_passive",
        text_key="text", include_scaling=True,
    ))
    assert effect.conditions[0] == {"condition_type": "identity_passive_active", "passive_role": role}
    assert (effect.mechanic, scale(effect)["operands"][0]["unit"], scale(effect)["max_bonus"]) == (mechanic, unit, cap)
    if role == "support":
        assert effect.recipient == "ally" and effect.trigger == "on_hit"
        assert any(row.get("activation_type") == "res" for row in effect.conditions)
    else:
        assert scale(effect)["output_damage_type"] == "blunt" and scale(effect)["output_sin"] is None


@pytest.mark.parametrize(("slug", "groups", "parameter"), [
    ("aedd-heathcliff", {"awakening", "corrosion"}, "missing_hp"),
    ("hex-nail-faust", {"passive"}, "negative_status_effects"),
])
def test_real_ego_scalings_keep_snapshot_and_phase(slug, groups, parameter):
    stored = staging.read_json(staging.ROOT / staging.EGO_RUN / "json" / f"{slug}.json")
    parsed = {**stored["parsed"], "source_slug": slug}
    rows = scaled([row["effect"] for row in ego_effects(parsed, {}, ("Haste",), include_scaling=True)])
    selected = [row for row in rows if scale(row)["operands"][0]["parameter"] == parameter]
    assert {row.source_group for row in selected} == groups
    assert all(row.source_snapshot_sha256 == parsed["source_html_sha256"] for row in selected)
    for row in selected:
        assert not row.target_standard_verified and not row.mechanics_verified
        if row.source_group == "corrosion":
            assert {"condition_type": "random_target"} in row.conditions
        if row.source_group == "passive":
            assert {"condition_type": "ego_passive_active"} in row.conditions


def test_scale_links_match_unit_target_and_ownership():
    [effect] = parse("[On Use] Clash Power +1 for every 3 (Bleed Potency on target + Charge Count on self) (max 2)")
    owner = {"id_code": "owner", "name": "Owner"}
    ally = {"id_code": "ally", "name": "Ally"}
    examples = [
        (ally, "good_bleed", "[On Hit] Inflict 2 Bleed Potency"),
        (ally, "wrong_count", "[On Hit] Inflict 2 Bleed Count"),
        (ally, "wrong_owner", "[On Use] Gain 4 Charge Count"),
        (ally, "good_charge", '[On Use] Apply +2 Charge Count on self and 1 other "Le Noir" allied Identity'),
    ]
    observations = [
        {"identity": actor, "effect": row, "component_name": label}
        for actor, label, text in examples
        for row in component_effects(label, {}, [{"effects_text": text}], group="skills",
                                     entity_type="identity_skill", text_key="effects_text")
    ]
    result = team_evidence(effect, owner, observations, include_quantified_status=True)
    assert result["activation"] == "unknown" and result["status"] == "candidate"
    assert [[row["component_name"] for row in item["partners"]] for item in result["scaling_operands"]] == [
        ["good_bleed"], ["good_charge"],
    ]
    assert result["scaling_operands"][0]["requires_same_target"]
    assert not result["scaling_operands"][1]["requires_same_target"]
    assert result["scaling_operands"][1]["partners"][0]["selector"]


def test_catalog_audit_tracks_651_and_preserves_predecessor(tmp_path):
    root = staging.ROOT
    old = root / staging.PREVIOUS_RUN / "mechanic_effects.jsonl"
    digest = staging.sha(old.read_bytes())
    effects, audit = staging.build_staging(root, include_scaling=True)
    counts = audit["scaling"]
    assert counts["starting_cohort"] == (
        counts["cohort_already_structured_by_poise"] + counts["cohort_with_new_scaling"] + counts["cohort_unresolved"]
    ) == 651
    assert counts["cohort_already_structured_by_poise"] > 0
    assert counts["all_cues_with_new_scaling"] < len(effects)
    assert len({row["effect_id"] for row in effects}) == len(effects)
    by_group = defaultdict(set)
    for row in effects:
        by_group[row["source_entity_type"]].add(row["source_component_key"].split(":")[0])
        assert MechanicEffect(**row).to_dict() == row
    assert len(by_group["identity_skill"]) > 20 and len(by_group["ego_skill"]) > 10
    by_build = {row["build_id"]: row for row in audit["published_builds"]["coverage"]}
    assert by_build["limbusdeck:classic-burn-no-thumb"]["candidate_dependency_count"] > 0
    assert by_build["limbusdeck:classic-sinking-no-key"]["candidate_dependency_count"] > 0
    assert audit["published_builds"]["builds_checked"] == 89
    run, created = staging.publish_staging(tmp_path, effects, audit)
    assert created and staging.publish_staging(tmp_path, effects, audit) == (run, False)
    assert staging.sha(old.read_bytes()) == digest


def test_analyzer_reports_scaling_only_in_opt_in_observations():
    replacements = {"blade-lineage-mentor-meursault": "edgar-family-heir-gregor",
                    "lcb-sinner-gregor": "lcb-sinner-meursault"}
    active = tuple(replacements.get(slug, slug) for slug in analysis.PILOT_ACTIVE)
    baseline = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [])
    opt_in = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [], include_catalog_effects=True)
    evidence = opt_in.pop("catalog_status_evidence")
    assert baseline == opt_in
    dependencies = [row for row in evidence["effects"] if row["effect"]["effect_id"].startswith("scaling-status-")]
    assert any(row["effect"]["source_component_key"].startswith("edgar-family-heir-gregor:")
               for row in dependencies)
