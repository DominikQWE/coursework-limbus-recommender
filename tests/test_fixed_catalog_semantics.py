import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.recommendation_evidence import component_effects, ego_effects, team_evidence
from src.mechanics.scaling_effect_candidates import status_unit_evidence
from src.mechanics.skill_effect_candidates import FIXED_EFFECT_PREFIX
from src.recommender import team_mechanical_analysis as analysis


@pytest.fixture(scope="module")
def parser_options():
    source = staging.read_json(staging.ROOT / staging.STATUS_RUN)
    return {"named_statuses": tuple(row["name"] for row in source["records"]), "include_quantified_status": True,
            "include_scaling": True, "resource_units": status_unit_evidence(source, staging.STATUS_RUN.as_posix())}


def identity(slug, options, group="skills", *, fixed=True):
    source = staging.read_json(staging.ROOT / staging.IDENTITY_RUN / f"{slug}.json")
    entity_type = {"skills": "identity_skill", "defense_skills": "identity_defense_skill", "passives": "identity_passive"}
    return component_effects(slug, source, source[group], group=group, entity_type=entity_type[group],
                             text_key="effects_text" if group == "skills" else "text",
                             include_fixed_semantics=fixed, **options)


def ego(slug, options):
    stored = staging.read_json(staging.ROOT / staging.EGO_RUN / "json" / f"{slug}.json")
    return [row["effect"] for row in ego_effects({**stored["parsed"], "source_slug": slug}, {},
                                                include_fixed_semantics=True, **options)]


def fixed_rows(rows):
    return [row for row in rows if row.effect_id.startswith(FIXED_EFFECT_PREFIX)]


def condition(row, kind):
    return next(gate for gate in row.conditions if gate["condition_type"] == kind)


def test_ego_keeps_separate_self_and_attack_target_and_explicit_ally_count(parser_options):
    rows = ego("yearning-mircalla-meursault", parser_options)
    bleed = [row for row in rows if row.source_text == "[On Hit] Inflict 3 Bleed on self and the target"]
    assert len(bleed) == 4  # The text occurs on two distinct coins.
    assert {(row.recipient, row.recipient_selector) for row in bleed} == {("self", None), ("target", "target")}
    assert all(row.other_value == 3 and row.other_value_unit == "source_value" for row in bleed)
    assert all(row.count_delta is None and row.potency_delta is None for row in bleed)
    assert len({row.effect_id for row in bleed}) == 4

    rows = fixed_rows(ego("blind-obsession-ishmael", parser_options))
    [grant] = [row for row in rows if row.mechanic == "Poise" and row.count_delta == 2]
    assert grant.recipient == "ally" and grant.recipient_selector == "1 random ally"
    assert grant.trigger == "on_hit" and grant.source_group == "awakening"
    assert grant.source_snapshot_sha256 and not grant.mechanics_verified and not grant.target_standard_verified


def test_two_status_thresholds_in_ego_passive_keep_count_and_potency_separate(parser_options):
    [first, second] = [row for row in fixed_rows(ego("bygone-days-yi-sang", parser_options)) if row.source_group == "passive"]
    assert first.source_text == second.source_text and first.effect_id != second.effect_id
    assert [row.other_value for row in (first, second)] == [1, 1]
    assert all(row.other_value_unit == "clash_power" and row.trigger is None for row in (first, second))
    gates = [condition(row, "target_status_at_least") for row in (first, second)]
    assert [(gate["amount"], gate["unit"], gate["target_scope"]) for gate in gates] == [
        (6, "potency", "target"), (4, "count", "target"),
    ]
    assert {"condition_type": "ego_passive_active"} in first.conditions


def test_fixed_bonuses_keep_self_stock_separate_from_a_fixed_spend_and_scaling(parser_options):
    rows = identity("lce-ego-aedd-gregor", parser_options)
    [consume, benefit] = [row for row in fixed_rows(rows) if "consume 5 Charge Count" in row.source_text]
    assert (consume.effect_type, consume.other_value, consume.other_value_unit) == ("consume", 5, "count")
    assert consume.count_delta is None and benefit.other_value_unit == "base_power" and benefit.other_value == 1
    assert consume.conditions == benefit.conditions
    assert condition(benefit, "self_status_at_least")["amount"] == 10
    spend = condition(benefit, "resource_spend")
    assert spend["requested_amount"] == 5 and spend["current_stock"] is spend["actual_spent"] is None
    assert benefit.source_text.startswith("[On Use]") and benefit.source_snapshot_sha256

    slug = "electric-screaming-meursault"
    rows = ego(slug, parser_options)
    [scaled] = [row for row in rows if any("operands" in entry and staging._uses_spend([entry]) for entry in row.conditions)]
    assert scaled.source_group == "corrosion" and scaled.effect_id.startswith("scaling-status-")


def test_compound_fixed_actions_preserve_faction_selector_and_shared_cap(parser_options):
    slug = "haute-couture-le-noir-brand-manager-don-quixote"
    before = {row.effect_id: row for row in identity(slug, parser_options, fixed=False)}
    after = identity(slug, parser_options)
    assert all(row == before[row.effect_id] for row in after if row.effect_id in before)
    assert after == identity(slug, parser_options)
    fixed = fixed_rows(after)
    compound = [row for row in fixed if row.source_text.startswith("[Combat Start] Apply 2 Offense Level Up")]
    assert len(compound) == 4 and len({row.source_text for row in compound}) == 1
    assert {(row.recipient, row.mechanic) for row in compound} == {
        (recipient, mechanic) for recipient in ("self", "ally") for mechanic in ("Offense Level Up", "Defense Level Up")
    }
    assert all((row.potency_delta or row.count_delta or row.other_value) == 2
               and condition(row, "activation_limit")["period"] == "turn" for row in compound)
    assert {row.recipient_selector for row in compound} == {None, '1 other "Le Noir" allied Identity with the fastest Speed'}
    bonuses = [row for row in fixed if "Coin Power +1 and deal +40% damage" in row.source_text]
    assert len(bonuses) == 4 and {row.other_value_unit for row in bonuses} == {"coin_power", "damage_percent"}
    assert all(condition(row, "self_status_at_least")["unit"] == "potency" for row in bonuses)


def test_passives_and_ego_distinguish_owned_resonance_and_absolute_resonance(parser_options):
    [combat] = fixed_rows(identity("hook-office-fixer-hong-lu", parser_options, "passives"))
    [support] = fixed_rows(identity("cinq-assoc-west-section-3-meursault", parser_options, "passives"))
    assert condition(combat, "identity_passive_active")["passive_role"] == "combat"
    assert condition(support, "identity_passive_active")["passive_role"] == "support"
    assert condition(combat, "sin_requirement")["activation_type"] == "owned"
    assert condition(support, "sin_requirement")["activation_type"] == "res"
    assert combat.trigger == "on_kill" and combat.recipient == "self"
    assert support.trigger == "clash_win" and support.recipient_selector == "The fastest ally"
    assert condition(support, "activation_limit")["count"] == 2
    weights = [row for row in fixed_rows(ego("92-sinclair", parser_options)) if row.other_value_unit == "attack_weight"]
    assert {condition(row, "sin_requirement")["activation_type"] for row in weights} == {"res", "absolute_res"}
    assert all(condition(row, "sin_requirement")["sin"] == "Lust" for row in weights)


def test_same_target_links_use_only_matching_dimension_and_never_use_self_application(parser_options):
    [consumer] = [row for row in fixed_rows(identity("the-prince-of-la-manchaland-meursault", parser_options))
                  if "3+ Bleed Count" in row.source_text and row.other_value_unit == "final_power"]
    bleed_count = next(row for row in identity("lobotomy-ego-hornet-alteration-meursault", parser_options)
                       if row.mechanic == "Bleed" and row.count_delta == 2)
    ego_bleed = [row for row in ego("yearning-mircalla-meursault", parser_options)
                 if row.source_text == "[On Hit] Inflict 3 Bleed on self and the target"]
    owner = {"id_code": "consumer", "name": "The Prince"}
    supplier = {"id_code": "supplier", "name": "Hornet Alteration"}
    observations = [{"identity": supplier, "effect": row, "component_name": "Source"} for row in [bleed_count, *ego_bleed]]
    result = team_evidence(consumer, owner, observations, include_quantified_status=True)
    assert result["requires_same_target"] and result["activation"] == "unknown"
    assert [partner["effect_id"] for partner in result["partners"]] == [bleed_count.effect_id]


def test_charge_stock_dependency_distinguishes_ally_supply_and_unrelated_self_gain(parser_options):
    gregor = identity("lce-ego-aedd-gregor", parser_options)
    consumer = next(row for row in fixed_rows(gregor) if row.effect_type == "consume")
    own_supply = next(row for row in gregor if row.effect_type == "gain" and row.count_delta)
    other_supply = next(row for row in identity("w-corp-l3-cleanup-agent-don-quixote", parser_options)
                        if row.effect_type == "gain" and row.count_delta)
    grant = next(row for row in fixed_rows(ego("telepole-don-quixote", parser_options))
                 if row.recipient == "all_allies" and row.mechanic == "Charge")
    restricted = next(row for row in fixed_rows(identity("haute-couture-le-noir-brand-manager-don-quixote", parser_options))
                      if row.recipient == "ally" and row.mechanic == "Charge")
    owner = {"id_code": "gregor", "name": "Gregor"}
    ally = {"id_code": "don", "name": "Don Quixote"}
    sources = [(owner, own_supply), (ally, other_supply), (ally, grant), (ally, restricted)]
    result = team_evidence(consumer, owner, [{"identity": unit, "effect": row, "component_name": "Source"}
                                            for unit, row in sources], include_quantified_status=True)
    assert {partner["effect_id"] for partner in result["partners"]} == {own_supply.effect_id, grant.effect_id}
    [pending] = result["recipient_selection_pending"]
    assert pending["effect_id"] == restricted.effect_id and pending["eligibility"] == "unknown"
    assert result["tradeoff"] == "spends_status" and result["activation"] == "unknown"


def test_alternative_branches_keep_unknowns_without_partial_fixed_claims(parser_options):
    rows = identity("dawn-office-rep-gregor", parser_options)
    assert not any("apply 1 additional Dawnherald" in row.source_text for row in fixed_rows(rows))
    defense = identity("haute-couture-the-crimson-god-of-le-rouge-sinclair", parser_options, "defense_skills")
    assert not any("3+/5+ Pulsation" in row.source_text for row in fixed_rows(defense))


def test_real_team_comparison_keeps_unverified_thresholds_as_candidate():
    roster = tuple("liu-assoc-south-section-5-hong-lu" if slug == "lcb-sinner-hong-lu" else slug
                   for slug in analysis.PILOT_ACTIVE)
    comparison = analysis.compare_identity_replacement(
        roster, analysis.PILOT_SUPPORT, analysis.PILOT_EGO,
        "lcb-sinner-rodion", "liu-assoc-south-section-4-director-rodion", include_mechanical_comparison=True,
    )["mechanical_comparison"]
    assert comparison["status"] == "insufficient_evidence"
    assert "no_distinct_verified_dependency" in comparison["reasons"]
    assert any(row["effect_id"].startswith(FIXED_EFFECT_PREFIX) and row["mechanic"] == "Burn"
               for row in comparison["gained"])


def test_fixed_delta_matches_pinned_catalog_and_checks_published_builds(tmp_path):
    root = staging.ROOT
    protected = [staging.PREVIOUS_RESOURCE_RUN / "mechanic_effects.jsonl", staging.IDENTITY_SEED, staging.BUILD_RUN]
    digests = {path: staging.sha((root / path).read_bytes()) for path in protected}
    rows, audit = staging.build_staging(root, include_fixed_semantics=True)
    delta = audit["fixed_semantics"]
    assert (audit["identity_snapshots"], audit["ego_snapshots"], delta["fragments_reviewed"]) == (197, 117, 6115)
    assert len(rows) == len({row["effect_id"] for row in rows}) == delta["emitted_effect_rows"]
    assert delta["refined_prior_records"] + delta["net_additional_effects"] == len(rows)
    assert delta["unresolved_fixed_cues"] and delta["effects_with_unknown_dimension"]
    assert delta["independently_verified_rows"] == 0
    assert {"skills", "defense_skills", "combat_passive", "support_passive", "awakening", "corrosion", "passive"} <= set(
        delta["effects_by_group"]
    )
    builds = delta["published_builds"]
    assert builds["builds_checked"] == 89
    assert {"Charge", "Bleed", "Sinking", "Tremor"} <= {mechanic for row in builds["coverage"]
                                                         for mechanic in row.get("dependency_mechanics", [])}
    assert all(row["deployment_and_activation"] == "unknown" for row in builds["coverage"])
    run, created = staging.publish_staging(tmp_path, rows, audit)
    assert created and staging.publish_staging(tmp_path, rows, audit) == (run, False)
    assert {path: staging.sha((root / path).read_bytes()) for path in protected} == digests
