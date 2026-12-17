from fractions import Fraction

import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics import combat_rules
from src.mechanics.recommendation_evidence import ammunition_pattern, execution_component_evidence
from src.mechanics.skill_execution import assess_execution, execution_instruction
from src.mechanics.status_dictionary import load_status_dictionary
from src.recommender import team_mechanical_analysis as analysis


def test_signed_power_uses_the_hitting_prefix_or_remaining_clash_coins():
    assert combat_rules.nominal_all_heads(3, 4, 2) == 11
    assert combat_rules.nominal_all_heads(20, -8, 1) == 12
    assert combat_rules.nominal_all_heads(20, -8, None) is None
    coins = [(True, -8), (False, -8), (True, 4)]
    assert combat_rules.skill_power(20, coins[:2], base_delta=1, final_delta=2, phase="attack") == 15
    assert combat_rules.skill_power(20, coins, base_delta=1, final_delta=2, phase="clash", clash_delta=3,
                                    own_offense=68, opposing_offense=62) == 24
    assert combat_rules.skill_power(20, coins, base_delta=1, final_delta=2, phase="attack", clash_delta=3,
                                    own_offense=68, opposing_offense=62) == 19
    assert combat_rules.skill_power(20, coins, base_delta=None, final_delta=0, phase="attack") is None
    assert combat_rules.skill_power(20, [(None, 4)], base_delta=0, final_delta=0, phase="attack") is None
    assert combat_rules.skill_power(20, [(False, None)], base_delta=0, final_delta=0, phase="attack") == 20
    assert combat_rules.skill_power(2, [(True, -4)], base_delta=0, final_delta=0, phase="attack") == 0
    assert combat_rules.skill_power(2, [(True, -4)], base_delta=0, final_delta=0, phase="clash", clash_delta=3,
                                    own_offense=65, opposing_offense=65) is None


def test_level_sp_and_selected_coin_boundaries():
    assert combat_rules.skill_level(65, -2) == 63
    assert combat_rules.skill_level(None, -2) is None
    assert [combat_rules.clash_level_bonus(65, level) for level in (59, 60, 63, 68, None)] == [2, 1, 0, 0, None]
    assert [combat_rules.heads_probability(sp) for sp in (-45, 0, 45, 46, None)] == [
        Fraction(1, 20), Fraction(1, 2), Fraction(19, 20), None, None,
    ]
    assert combat_rules.clash_coin_outcome("ordinary", "loss") == "remove_selected_coin"
    assert combat_rules.clash_coin_outcome("unbreakable", "loss") == "retain_selected_coin"
    assert combat_rules.clash_coin_outcome("unbreakable", "tie") == "reroll_without_loss"
    assert combat_rules.clash_coin_outcome("unknown", "loss") is None
    assert combat_rules.effective_coin_power(-8, cracked=False, paralyzed=False) == -8
    assert combat_rules.effective_coin_power(-8, cracked=True, paralyzed=False) == 1
    assert combat_rules.effective_coin_power(-8, cracked=False, paralyzed=True) == 0
    assert combat_rules.effective_coin_power(-8, cracked=True, paralyzed=True) is None


def test_damage_uses_independent_resistances_and_unknowns():
    assert combat_rules.damage_level_term(70, 65) == Fraction(1, 6)
    assert combat_rules.damage_level_term(65, 70) == Fraction(-1, 6)
    assert [combat_rules.resistance_term(r) for r in (-1, 0, 0.5, 1, 2, None)] == [
        Fraction(-1, 2), Fraction(-1, 2), Fraction(-1, 4), 0, 1, None,
    ]
    assert combat_rules.critical_damage_term(False) == 0
    assert combat_rules.critical_damage_term(None) is None
    inputs = dict(offense=70, defense=65, physical_resistance=0.5, sin_resistance=1.5, critical_hit=True,
                  other_static=0, dynamic=Fraction(1, 10), staggered=False)
    assert combat_rules.normal_coin_damage(20, **inputs) == Fraction(1067, 30)
    assert combat_rules.normal_coin_damage(20, **{**inputs, "staggered": True}) is None
    assert combat_rules.normal_coin_damage(20, **{**inputs, "sin_resistance": None}) is None
    assert combat_rules.normal_coin_damage(20, **{**inputs, "dynamic": None}) is None


@pytest.fixture(scope="module")
def definitions():
    return load_status_dictionary(staging.ROOT)


def test_registry_preserves_modifier_axes_sources_and_readiness(definitions):
    pierce = definitions.resolve("Pierce Power Up")["rules"][-1]
    assert pierce["parameter"] == "final_power" and pierce["skill_filter"] == {"axis": "physical_type", "value": "pierce"}
    assert pierce["source"]["html_anchor"] == "PenetrateResultUp"
    pierce_fragility = definitions.resolve("Pierce Fragility")["rules"][-1]
    assert pierce_fragility["arithmetic"] == {"multiplier": 10} and pierce_fragility["maximum_amount"] == 100
    assert pierce_fragility["skill_filter"] == {"axis": "physical_type", "value": "pierce"}
    protection = definitions.resolve("Protection")["rules"][0]
    assert protection["damage_layer"] == "dynamic" and protection["direction"] == "decrease"
    assert definitions.resolve("Shield")["units"] == ["hp"]
    assert definitions.resolve("Haste")["rules"][0]["direction"] == "increase"
    assert definitions.resolve("Bind")["rules"][0]["direction"] == "decrease"
    guard = definitions.resolve("Clashable Guard")["rules"]
    assert guard[0]["event"] == "clash_win" and guard[1]["guard_power_exclusions"] == ["resonance", "level_disparity"]
    [chance] = definitions.resolve("Sanity")["rules"]
    assert chance["domain"] == [-45, 45] and chance["implementation"].endswith(".heads_probability")
    profile = definitions.resolve("Sanity")["definition_profile"]
    assert profile["runtime_inputs"] == ["sp"] and profile["rule_completeness"] == "partial"
    assert profile["independent_verification"] == profile["battle_observation"] == "unknown"
    assert definitions.resolve("Counter")["definition_profile"]["units"] == "not_applicable"


def test_registry_projects_batch_without_flattening_faction_conditions(definitions):
    load = next(rule for rule in definitions.resolve("Load")["rules"] if rule["action"] == "modify_outgoing_damage")
    assert load["condition"] == {"skill_consumed": "status:Charge", "unit": "count"}
    assert (load["percent_per_value"], load["max_percent"]) == (2.5, 15)
    assert load["replacement"]["condition"] == {"unit_faction": "W Corp. employee"}
    assert (load["replacement"]["percent_per_value"], load["replacement"]["max_percent"]) == (5, 30)
    wedge = definitions.records["status:WedgeMarkGreen"]["rules"]
    assert any(rule.get("mechanic_id") == "status:Vibration" and rule.get("unit") == "count" for rule in wedge)
    [expiry] = [rule for rule in wedge if rule["action"] == "expire"]
    assert expiry["condition"] == {"side": "enemy", "faction": "Wedge Office", "presence": False}
    gaze = "status:GazePersonality"
    below_cap = definitions.project_status(gaze, event="turn_end", state={"value": 6})
    at_cap = definitions.project_status(gaze, event="turn_end", state={"value": 7})
    assert [row["rule"] for row in below_cap if row["result"] and row["result"]["status"] == "applicable"] == ["expire"]
    [conversion] = [row["result"] for row in at_cap if row["result"] and row["result"]["status"] == "applicable"]
    assert conversion["action"] == "convert_status" and conversion["output_id"] == "status:ContemptPersonality"


@pytest.fixture(scope="module")
def team_catalog():
    active = ("cinq-assoc-west-section-3-meursault", "dawn-office-fixer-faust", "lcb-sinner-ryoshu",
              "the-pequod-captain-ishmael", "cinq-assoc-east-section-3-hong-lu", "lcb-sinner-rodion", "dawn-office-rep-gregor")
    return analysis.analyze_team(active, analysis.PILOT_SUPPORT, [{"sinner": "Meursault", "source_slug": "hollow-meursault"}],
                                 include_catalog_effects=True)["catalog_status_evidence"]


def execution_rows(team_catalog, key):
    return [row["effect"] for row in team_catalog["execution_evidence"]["effects"] if row["effect"]["source_component_key"] == key]


def test_real_components_supply_coin_scope_limit_and_unknown_replacement_key(team_catalog):
    [reuse, reuse_only] = execution_rows(team_catalog, "cinq-assoc-east-section-3-hong-lu:skills:0")
    instruction = reuse["conditions"][0]
    assert instruction["coin_index"] == instruction["source_coin_index"] == 1
    assert instruction["repeat_limit"] == 1 and instruction["limit_scope"] == "skill" and instruction["repeat_count"] is None
    assert instruction["condition_text"] == "If target has 3+ Nerve Strike - Hong Lu"
    assert assess_execution(instruction, event="on_hit", conditions_met=True, repeats_in_scope=0) == "eligible"
    assert assess_execution(instruction, event="on_hit", conditions_met=True, repeats_in_scope=1) == "blocked"
    assert assess_execution(instruction, event="on_hit", conditions_met=False, repeats_in_scope=0) == "blocked"
    assert reuse_only["conditions"][0]["effect_inheritance"] == "explicit_reuse_only"
    assert not reuse["mechanics_verified"] and not reuse["target_standard_verified"]
    [final] = execution_rows(team_catalog, "dawn-office-fixer-faust:skills:0")
    assert final["conditions"][0]["selector"] == "final_coin" and final["conditions"][0]["coin_index"] is None
    replacement = execution_rows(team_catalog, "dawn-office-fixer-faust:skills:2")[0]["conditions"][0]
    assert replacement["replacement_name"] == "Eject - High Noon" and replacement["replacement_component_key"] is None
    assert replacement["limit_scope"] == "turn"
    [defense] = execution_rows(team_catalog, "dawn-office-fixer-faust:defense_skills:0")
    gate = defense["conditions"][0]
    assert gate["blocking_condition_text"] == "If this unit has Overheated Coffin"
    state = dict(event="before_use", conditions_met=True, repeats_in_scope=0)
    assert assess_execution(gate, **state, blocking_condition_met=False) == "eligible"
    assert assess_execution(gate, **state, blocking_condition_met=True) == "blocked"
    assert assess_execution(gate, **state) == "unknown"
    [additional] = execution_rows(team_catalog, "dawn-office-rep-gregor:skills:0")
    addition = additional["conditions"][0]
    assert (addition["coin_index"], addition["amount"], addition["coin_kind"]) == (2, 1, "unbreakable")
    [whole_skill] = execution_rows(team_catalog, "cinq-assoc-west-section-3-meursault:skills:2")
    skill_reuse = whole_skill["conditions"][0]
    assert skill_reuse["repeat_count"] == 1 and skill_reuse["source_coin_index"] == 3
    assert assess_execution(skill_reuse, event="attack_end", conditions_met=True, is_reused_skill=True) == "blocked"
    assert assess_execution(skill_reuse, event="attack_end", conditions_met=True, is_reused_skill=False) == "eligible"
    assert execution_instruction("[On Hit] Reuse this Coin (once per Skill)", None) is None


def test_real_ego_reuse_requires_existing_ashen_bullet_stock_evidence(team_catalog):
    [reuse] = execution_rows(team_catalog, "hollow-meursault:awakening:0")
    instruction = reuse["conditions"][0]
    [gate] = [row["effect"]["conditions"][-1] for component in team_catalog["resource_evidence"]["components"]
              for row in component["effects"] if row["effect"]["effect_id"] == instruction["resource_evidence_id"]]
    assert instruction["repeat_limit"] == 4 and instruction["resource_id"] == "status:BulletHole"
    state = dict(event="current_coin_attack_end", conditions_met=True, repeats_in_scope=0, resource_instruction=gate)
    assert assess_execution(instruction, **state, stock={"status:BulletHole": 1}) == "eligible"
    assert assess_execution(instruction, **state, stock={"status:BulletHole": 0}) == "blocked"
    assert assess_execution(instruction, **state, stock={"status:Bullet": 1}) == "unknown"
    assert assess_execution(instruction, **{**state, "resource_instruction": None}, stock={"status:BulletHole": 1}) == "unknown"
    assert instruction["additional_cost"] is None


def test_source_scope_is_ignored_for_unpinned_component_html(definitions):
    slug = "cinq-assoc-east-section-3-hong-lu"
    raw = staging.read_json(staging.ROOT / staging.IDENTITY_RUN / f"{slug}.json")
    stale = {**raw, "source_snapshot": {**raw["source_snapshot"], "sha256": "0" * 64}}
    hint = stale["source_snapshot"]
    definitions.register_entity(staging.ROOT, hint["html_file"], hint["sha256"], stale["source_url"])
    assert not list(execution_component_evidence(slug, stale, "skills", stale["skills"], "identity_skill", "effects_text",
                                                 definitions, ammunition_pattern(definitions), {}))


def test_cancellation_links_to_existing_spore_policy_in_team_report():
    active = ("lobotomy-ego-hornet-alteration-meursault", *analysis.PILOT_ACTIVE[1:])
    report = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [], include_catalog_effects=True)["catalog_status_evidence"]
    [cancel] = report["execution_evidence"]["resource_cancellation_links"]
    assert cancel["scope"] == "subsequent_coins" and cancel["trigger"] == "mid_skill_exhaustion"
    assert any(row["effect"]["effect_id"] == cancel["resource_evidence_id"]
               for component in report["resource_evidence"]["components"] for row in component["effects"])
