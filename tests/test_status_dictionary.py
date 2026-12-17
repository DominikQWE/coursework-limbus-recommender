from dataclasses import replace

import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.recommendation_evidence import component_effects, status_rule_dependencies, status_rule_sources
from src.mechanics.status_dictionary import load_status_dictionary
from src.recommender import team_mechanical_analysis as analysis


@pytest.fixture
def dictionary():
    return load_status_dictionary(staging.ROOT)


def staged_effects(run):
    return list(staging._pinned_effects(staging.ROOT, run))


def test_glossary_rules_keep_distinct_core_events_units_and_source_keys(dictionary):
    expected = {"Poise": ("Breath", "on_hit", "critical_chance"),
                "Bleed": ("Laceration", "attack_coin_toss", "fixed_damage"),
                "Burn": ("Combustion", "turn_end", "fixed_damage"),
                "Rupture": ("Burst", "hit_by_attack", "fixed_damage"),
                "Sinking": ("Sinking", "hit_by_attack", "fixed_sp_damage"),
                "Tremor": ("Vibration", "tremor_burst_from_skill", "raise_stagger_threshold"),
                "Charge": ("Charge", "skill_specific", "resource_use")}
    for name, (tag, event, action) in expected.items():
        definition = dictionary.resolve(name)
        assert definition["source_key"] == definition["source"]["html_anchor"] == tag
        assert definition["source_text"] and definition["source"]["sha256"] and definition["icon_url"] is None
        assert (definition["rules"][0]["event"], definition["rules"][0]["action"]) == (event, action)
    assert dictionary.resolve("Charge")["unit_evidence"]["potency"]["mechanic_id"] == "status:ChargeNoirAlly"
    assert dictionary.resolve("Poise")["rules"][0]["multiplier"] is None
    assert [rule.get("condition") for rule in dictionary.resolve("Sinking")["rules"][:2]] == ["has_sp", "no_sp"]
    assert dictionary.resolve("Attack Power Up")["rules"][0]["parameter"] == "final_power"
    assert dictionary.resolve("Offense Level Up")["rules"][0]["based_on"] == "potency"
    assert dictionary.resolve("SP") == dictionary.resolve("Sanity")
    assert dictionary.resolve("Bloodfeast")["rules"][0]["pool"] == "shared"
    assert dictionary.resolve("Bloodfeast") != dictionary.resolve("Bloodfeast Consumed")
    assert dictionary.resolve("Nails")["related"][0]["mechanic_id"] == "status:Laceration"


def test_pinned_entity_payload_keeps_same_named_charge_variants_ambiguous(dictionary):
    root = staging.ROOT
    slug = "haute-couture-alteration-shop-rodion"
    snapshot = staging.read_json(root / staging.IDENTITY_RUN / f"{slug}.json")
    hint = snapshot["source_snapshot"]
    dictionary.register_entity(root, hint["html_file"], hint["sha256"], snapshot["source_url"])
    assert dictionary.entity_keys[hint["sha256"]]["inertia of drifting"] == {"status:ChargeKhaki", "status:ChargeKhakiAlly"}
    source = next(row for row in staged_effects(staging.PREVIOUS_FIXED_RUN) if row.mechanic == "Inertia of Drifting")
    assert dictionary.resolve(source.mechanic, hint["sha256"]) is None
    assert dictionary.effect_references(source)["definition_match_status"] == "ambiguous"
    assert not dictionary.compatible(source.mechanic, source, source)
    assert not dictionary.compatible("Charge", source, replace(source, mechanic="Pulsation"))


def test_serialized_glossary_reference_resolves_to_the_pinned_html_text(dictionary):
    root = staging.ROOT
    slug = "dawn-office-rep-gregor"
    snapshot = staging.read_json(root / staging.IDENTITY_RUN / f"{slug}.json")
    hint = snapshot["source_snapshot"]
    dictionary.register_entity(root, hint["html_file"], hint["sha256"], snapshot["source_url"])
    effect = dictionary.resolve("Blazing Sunset", hint["sha256"])
    assert effect["source"]["serialized_reference"] == "$38"
    assert "remove the first Stagger Threshold" in effect["source_text"]
    assert (hint["sha256"], effect["mechanic_id"]) not in dictionary.conflicts


def test_only_scoped_definition_and_review_fill_unknown_units(dictionary):
    scaling = [*staged_effects(staging.PREVIOUS_SCALING_RUN), *staged_effects(staging.PREVIOUS_RESOURCE_RUN)]
    arrows = [row for row in scaling if "Arrow - Shi spent" in row.source_text]
    assert len(arrows) == 2
    for row in arrows:
        refined = dictionary.refine_effect(row, {})
        [operand] = refined.conditions[0]["operands"]
        assert operand["unit"] == "arrow" and operand["measurement"] == "actual_spent"
        assert operand["unit_evidence"]["mechanic_id"] == "status:ArrowShiFau"
        assert operand["actual_spent"] is operand["current_stock"] is None
        assert refined.effect_id == row.effect_id and row.conditions[0]["operands"][0]["unit"] is None

    fixed = staged_effects(staging.PREVIOUS_FIXED_RUN)
    reviews = analysis.reviewed_catalog_thresholds(staging.ROOT)
    reviewed = next(row for row in fixed if row.source_component_key == "blade-lineage-mentor-meursault:skills:0"
                    and row.source_text.startswith("At 5+ Poise"))
    [gate] = dictionary.refine_effect(reviewed, reviews).conditions
    assert gate["unit"] == "potency" and gate["unit_evidence"]["basis"] == "reviewed_component_excerpt"
    stale = replace(reviewed, source_snapshot_sha256="a" * 64)
    assert dictionary.refine_effect(stale, reviews) == stale
    unclear = next(row for row in scaling if "for every 2 Charge on self" in row.source_text)
    assert dictionary.refine_effect(unclear, reviews) == unclear
    assert not reviewed.mechanics_verified and not reviewed.target_standard_verified


def test_real_team_report_projects_separate_policy_for_sinking_amplification_and_ego(dictionary):
    active = tuple({"blade-lineage-salsu-faust": "wuthering-heights-butler-faust",
                    "lcb-sinner-gregor": "wuthering-heights-chief-butler-outis"}.get(slug, slug)
                   for slug in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-gregor" if slug == "lcb-sinner-outis" else slug for slug in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [{"sinner": "Meursault", "source_slug": "electric-screaming-meursault"}],
                                   include_catalog_effects=True)["catalog_status_evidence"]
    links = [link for row in report["effects"] for link in row["interaction"].get("definition_dependencies", [])
             if link["source_mechanic_id"] == "status:EchoOfMansion"]
    assert links and all(link["requires_same_target"] and link["requires_additional_application"] for link in links)
    assert all(link["rule"]["chance_percent"] == 50 and link["activation"] == "unknown" for link in links)
    assert report["mechanic_definitions"]["status:Sinking"]["source_rule_status"] == "structured_from_text"
    ego_spend = next(row for row in report["effects"] if row["effect"]["source_entity_type"] == "ego_skill"
                     and staging._uses_spend(row["effect"]["conditions"]))
    assert "status:Charge" in {ego_spend["mechanic_definition_id"], *ego_spend["related_definition_ids"]}
    assert ego_spend["interaction"]["tradeoff"] == "spends_resource" and ego_spend["interaction"]["activation"] == "unknown"


def test_nails_dependency_uses_bleed_count_only_on_same_target(dictionary):
    fixed = staged_effects(staging.PREVIOUS_FIXED_RUN)
    source = next(row for row in fixed if row.mechanic == "Nails")
    consumer = next(row for row in fixed if row.source_component_key.startswith("kurokumo-clan-wakashu-ryoshu:")
                    and row.mechanic == "Bleed" and row.effect_type == "conditional_benefit")
    owner = {"id_code": "ryoshu", "name": "Ryoshu"}
    supplier = {"id_code": "heathcliff", "name": "Heathcliff"}
    observation = {"effect": source, "identity": supplier, "component_name": "Base Skill"}
    sources = status_rule_sources([observation], dictionary)
    [link] = status_rule_dependencies(consumer, owner, sources, dictionary)
    assert link["requires_same_target"] and link["rule"]["event"] == "turn_start" and link["rule"]["unit"] == "count"
    assert link["activation"] == "unknown" and not link["requires_additional_application"]
    wrong_recipient = {**observation, "effect": replace(source, recipient="self")}
    assert not status_rule_dependencies(consumer, owner, status_rule_sources([wrong_recipient], dictionary), dictionary)


def test_read_only_catalog_measurement_resolves_fields_and_checks_published_builds():
    report = staging.audit_mechanic_definitions(staging.ROOT)
    assert report["initial_glossary_records"] == report["html_anchors"] == 437
    assert report["new_combat_definitions"] >= 7 and report["definitions_with_structured_rules"] > 7
    assert report["unknown_before"]["operand"] - report["unknown_after"]["operand"] == 2
    assert report["resolved_mechanics"]["Poise"] == 7 and report["resolved_mechanics"]["Arrow - Shi"] == 2
    assert report["published_builds"]["checked"] == 89
    assert report["published_builds"]["examples"]["status:EchoOfMansion"]["requires_same_target"]
