from collections import Counter

import pytest

from scripts import build_catalog_effects_staging as staging
from src.data_import.limbusdeck_parser import labeled_effect_rows
from src.mechanics.recommendation_evidence import ammunition_component_evidence, ammunition_pattern
from src.mechanics.resource_rules import assess_resource_instruction
from src.mechanics.status_dictionary import load_status_dictionary
from src.recommender import team_mechanical_analysis as analysis


@pytest.fixture(scope="module")
def dictionary():
    return load_status_dictionary(staging.ROOT)


def identity(slug, dictionary, group="skills"):
    root = staging.ROOT
    snapshot = staging.read_json(root / staging.IDENTITY_RUN / f"{slug}.json")
    source = snapshot["source_snapshot"]
    dictionary.register_entity(root, source["html_file"], source["sha256"], snapshot["source_url"])
    entity_type, text_key = {"skills": ("identity_skill", "effects_text"), "passives": ("identity_passive", "text"),
                             "defense_skills": ("identity_defense_skill", "text")}[group]
    return list(ammunition_component_evidence(slug, snapshot, group, snapshot[group], entity_type, text_key,
                                             dictionary, ammunition_pattern(dictionary)))


def ego(slug, dictionary, group):
    root = staging.ROOT
    snapshot = staging.read_json(root / staging.EGO_RUN / "json" / f"{slug}.json")["parsed"]
    dictionary.register_entity(root, staging.EGO_RUN / "html" / f"{slug}.html", snapshot["source_html_sha256"], snapshot["source_url"])
    return list(ammunition_component_evidence(slug, snapshot, group, [snapshot[group]],
                                             "ego_passive" if group == "passive" else "ego_skill",
                                             "description_raw", dictionary, ammunition_pattern(dictionary)))


def instructions(rows, kind):
    return [effect["effect"]["conditions"][-1] for row in rows for effect in row["effects"]
            if effect["effect"]["conditions"][-1]["condition_type"] == kind]


def test_glossary_keeps_separate_stocks_counters_and_reload_variants(dictionary):
    base = dictionary.resolve("Spore Round -Base-")
    buckshot = dictionary.resolve("Spore Round -Buckshot-")
    assert base["mechanic_id"] != buckshot["mechanic_id"]
    assert (base["resource_profile"]["capacity"], buckshot["resource_profile"]["capacity"]) == (10, 6)
    assert base["resource_profile"]["initial_stock"] is None
    assert dictionary.resolve("Reload") is None
    [germination] = [rule for rule in dictionary.resolve("Reload -Germination-")["rules"] if rule["event"] is None]
    assert germination["resources"] == [base["mechanic_id"], buckshot["mechanic_id"]]
    assert germination["cost"]["rounding"] == "down" and germination["target_stock"] == "maximum"
    [generic] = [rule for rule in dictionary.records["status:FullReload"]["rules"] if rule["event"] is None]
    assert generic["resources"] == [] and generic["resource_selector"] == "currently_owned_ammo"
    magic = dictionary.resolve("Magic Bullet")
    assert magic["resource_profile"]["stock"] == "not_applicable"
    assert any(rule["action"] == "counter_changes_by_skill" for rule in magic["rules"])
    assert dictionary.resolve("Ashen Bullet")["resource_profile"]["external_refill"] == "named_exceptions"


def test_real_numbered_coins_and_explicit_stock_keep_actual_spend_unknown(dictionary):
    rows = identity("full-stop-office-rep-hong-lu", dictionary)
    skill = next(row for row in rows if row["source_component_key"].endswith(":skills:2"))
    coin_spends = instructions([skill], "resource_spend")
    assert [(row["coin_index"], row["mode"]) for row in coin_spends] == [(1, "fixed"), (2, "up_to")]
    fixed, up_to = coin_spends
    assert fixed["trigger"] is None and fixed["requested_amount"] == 1
    assert up_to["max_spend"] == 2 and up_to["actual_spent"] is None
    assert {row["measurement"] for row in instructions([skill], "resource_dependency")} == {"planned_spend", "actual_spent"}
    assert assess_resource_instruction(fixed, {"status:Bullet": 1})["available"] == "sufficient"
    assert assess_resource_instruction(up_to, {"status:Bullet": 1})["available_upper_bound"] == 1
    assert assess_resource_instruction(fixed, {"status:BulletHole": 5})["available"] == "unknown"
    result = assess_resource_instruction(fixed, {"status:Bullet": 0})
    assert result["available"] == "insufficient" and result["outcome"] == "unknown"
    assert result["actual_spent"] is None
    assert all(entry["effect"]["source_snapshot_sha256"] and entry["source_html"] for entry in skill["effects"])
    assert not labeled_effect_rows(b"<p>2 . Spend 1 Ammo</p>", "2 . Spend 1 Ammo", 2)


def test_source_specific_empty_stock_policies_and_partial_shortage(dictionary):
    rows = identity("full-stop-office-rep-hong-lu", dictionary, "passives")
    [policy] = instructions(rows, "resource_missing_policy")
    [fixed] = instructions([next(row for row in identity("full-stop-office-rep-hong-lu", dictionary)
                                 if row["source_component_key"].endswith(":skills:1"))], "resource_spend")
    assert assess_resource_instruction(fixed, {"status:Bullet": 0}, missing_rule=policy)["outcome"] == "continue_without_on_hit"
    capo = instructions(identity("the-thumb-east-capo-iiii-meursault", dictionary, "passives"), "resource_missing_policy")
    assert {row["resource_id"] for row in capo} == {"status:BulletPropellantAlly", "status:BulletPropellantSpecialAlly"}
    assert all(row["outcome"] == "continue_without_burn_on_hit" for row in capo)
    [reload] = instructions(identity("the-thumb-east-capo-iiii-meursault", dictionary, "passives"), "resource_reload")
    assert reload["amount"] == 8 and reload["resource_id"] == "status:BulletPropellantSpecialAlly"
    assert "is Staggered" in reload["requirement"] and reload["target_stock"] is None
    presence = next(row for row in instructions(identity("the-thumb-east-capo-iiii-meursault", dictionary, "passives"),
                                                "resource_stock_requirement") if row.get("owner") == "selected_ally")
    assert assess_resource_instruction(presence, {"status:Bullet": 0})["available"] == "unknown"
    assert assess_resource_instruction(presence, {"status:Bullet": 0}, buff_presence={"status:Bullet": True})["available"] == "requirement_met"
    lca = instructions(identity("lca-udjat-vanguard-team-3-leader-outis", dictionary), "resource_spend")[0]
    result = assess_resource_instruction(lca, {lca["resource_id"]: 1}, missing_rule=policy)
    assert lca["requested_amount"] == 2 and result["available"] == "insufficient" and result["outcome"] == "unknown"


def test_real_spore_passive_initial_stock_conversion_and_mid_skill_reload(dictionary):
    slug = "lobotomy-ego-hornet-alteration-meursault"
    rows = identity(slug, dictionary, "passives")
    initial = instructions(rows, "resource_initial_stock")
    assert {row["resource_id"]: row["amount"] for row in initial} == {
        "status:MeursaultSporeBulletLong": 10, "status:MeursaultSporeBulletShort": 6,
    }
    [conversion] = instructions(rows, "resource_conversion")
    assert conversion["trigger"] == "before_coin_use" and conversion["coin_index"] is None
    assert (conversion["input"]["amount"], conversion["sp_cost"], conversion["amount"]) == (2, 2, 1)
    assert conversion["input"]["resource_id"] != conversion["resource_id"]
    [policy] = instructions(rows, "resource_missing_policy")
    spend = instructions(identity(slug, dictionary), "resource_spend")[0]
    stock = {spend["resource_id"]: 0}
    assert assess_resource_instruction(spend, stock, missing_rule=policy)["outcome"] == "unknown"
    assert assess_resource_instruction(spend, stock, missing_rule=policy, event="mid_skill_exhaustion")["outcome"] == "unknown"
    outcome = assess_resource_instruction(spend, stock, missing_rule=policy, event="mid_skill_exhaustion",
                                          facts={"pool_exhaustion_confirmed": True})
    assert outcome["outcome"] == "cancel_subsequent_coins_and_reload"


def test_ego_uses_distinct_skill_and_coin_scopes_and_recovery(dictionary):
    awakening = ego("hollow-meursault", dictionary, "awakening")
    [spend] = instructions(awakening, "resource_spend")
    assert spend["scope"] == "coin" and spend["coin_index"] == 1 and spend["resource_id"] == "status:BulletHole"
    [reuse] = instructions(awakening, "resource_stock_requirement")
    assert reuse["coin_index"] == 1 and reuse["trigger"] == "current_coin_attack_end" and reuse["bound"] == "1+"
    assert assess_resource_instruction(reuse, {"status:BulletHole": 1})["outcome"] == "reuse_coin"
    assert assess_resource_instruction(reuse, {"status:BulletHole": 0})["available"] == "requirement_not_met"
    [refill] = instructions(awakening, "resource_refill")
    assert refill["cost_formula"] == {"multiplier": 3, "base": 5, "subtract": "current_stock"}
    [skill_spend] = instructions(ego("hollow-faust", dictionary, "corrosion"), "resource_spend")
    assert skill_spend["scope"] == "skill" and skill_spend["mode"] == "all" and skill_spend["trigger"] == "before_attack"
    rodion = identity("the-house-of-spiders-the-thumb-nursefather-rodion", dictionary, "defense_skills")
    [reload] = [row for row in instructions(rodion, "resource_reload") if row.get("resource_id") == "status:AccelBullet"]
    assert assess_resource_instruction(reload, {"status:AccelBullet": 2})["projected_stock"] == 5
    assert assess_resource_instruction(reload, {"status:AccelBullet": 5})["available"] == "requirement_not_met"


def test_other_registry_families_keep_pool_mechanic_and_provenance_separate(dictionary):
    conversion = dictionary.resolve("Amplitude Conversion")
    entanglement = dictionary.resolve("Amplitude Entanglement")
    assert conversion["rules"][0]["preserve"] == entanglement["rules"][0]["preserve"] == ["potency", "count"]
    assert entanglement["rules"][0]["output"] == "Tremor - Superposition"
    assert entanglement["rules"][0]["output_id"] == dictionary.resolve("Tremor - Superposition")["mechanic_id"]
    assert entanglement["rules"][-1]["output_id"] == "status:Vibration"
    assert dictionary.resolve("Bloodfeast")["resource_profile"]["scope"] == "shared"
    assert dictionary.resolve("Bloodfeast Consumed (shared)")["resource_profile"]["stock"] == "not_applicable"
    assert dictionary.resolve("Charge")["resource_profile"]["capacity_by_unit"] == {"count": 20}
    assert dictionary.resolve("Unbreakable Coin")["rules"][-1]["action"] == "set_coin_power"
    assert dictionary.resolve("Assist Attack")["rules"][0]["same_target"]
    assert conversion["source"]["sha256"] and conversion["independent_verification"] == "unknown"
    assert any(rule["action"] == "halve" for rule in dictionary.resolve("Nails")["rules"])
    assert len(dictionary.resolve("Tremor - Chain")["rules"]) == len({str(rule) for rule in dictionary.resolve("Tremor - Chain")["rules"]})


def test_existing_team_report_includes_ammo_component_evidence_with_equipped_ego():
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT,
                                   [{"sinner": "Meursault", "source_slug": "hollow-meursault"}], include_catalog_effects=True)
    ammunition = report["catalog_status_evidence"]["resource_evidence"]
    assert ammunition["activation"] == "unknown"
    [spend] = instructions([row for row in ammunition["components"] if row["group"] == "awakening"], "resource_spend")
    assert spend["coin_index"] == 1 and "status:BulletHole" in ammunition["definitions"]


def test_read_only_registry_measurement_has_distinct_readiness_and_all_ammo_references(dictionary):
    report = staging.audit_mechanic_definitions(staging.ROOT)
    assert report["available_definitions"] == sum(report["registry_readiness"].values())
    assert report["first_structured_rule_definitions"] >= 25
    ammo = report["ammunition"]
    assert ammo["entity_counts"]["identity"] > ammo["entity_counts"]["ego"] > 1
    assert ammo["operations"]["resource_spend_coin"] > ammo["operations"]["resource_spend_skill"] > 0
    assert ammo["component_counts"]["support_passive"] > 0
    assert Counter(row["id"] for row in ammo["definitions"]).most_common(1)[0][1] == 1
