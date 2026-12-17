from fractions import Fraction
import hashlib

import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.combat_rules import poise_critical_probability
from src.mechanics.resource_rules import project_recipient_selection, project_sin_gate, source_ally_selection
from src.mechanics.skill_execution import assess_execution, execution_instruction
from src.mechanics.status_dictionary import StatusDictionary, load_status_dictionary
from src.recommender import team_mechanical_analysis as analysis


@pytest.fixture(scope="module")
def dictionary():
    return load_status_dictionary(staging.ROOT)


def test_complete_statuses_have_source_and_project_explicit_state(dictionary):
    haste = dictionary.resolve("status:Agility")
    assert haste == dictionary.by_source_key("#Agility") == dictionary.resolve("Haste")
    assert haste["readiness"] == "complete" and haste["remaining"] == []
    profile = haste["definition_profile"]
    assert profile["source_standard"] == "not_applicable" and profile["battle_observation"] == "unknown"
    assert profile["uncovered_clauses"] == [] and profile["runtime_inputs"] == ["count"]
    [known] = dictionary.project_status("status:Agility", event="stat_check", state={"count": 4})
    assert (known["result"]["amount"], known["result"]["parameter"]) == (4, "speed")
    [unknown] = dictionary.project_status("status:Agility", event="stat_check", state={})
    assert unknown["result"] is None
    [down] = dictionary.project_status("status:DefenseDown", event="stat_check", state={"potency": 2, "count": 9})
    assert (down["result"]["amount"], down["result"]["parameter"]) == (-2, "defense_level")
    [inactive] = dictionary.project_status("status:PenetrateResultUp", event="skill_roll", state={"count": 3},
                                           skill={"physical_type": "slash"})
    assert inactive["result"] == {"status": "inactive"}
    [pierce] = dictionary.project_status("status:PenetrateResultUp", event="skill_roll", state={"count": 3},
                                         skill={"physical_type": "pierce"})
    assert pierce["result"]["amount"] == 3 and pierce["result"]["parameter"] == "final_power"
    fragility = dictionary.resolve("Pierce Fragility")
    assert fragility["readiness"] == "complete"
    assert not fragility["definition_profile"]["uncovered_clauses"]
    [modifier] = _applicable([row["result"] for row in dictionary.project_status(
        fragility["mechanic_id"], event="incoming_skill_hit", state={"count": 3}, skill={"physical_type": "pierce"}
    )])
    assert (modifier["amount"], modifier["damage_layer"]) == (30, "dynamic")


def test_lifecycle_and_core_damage_keep_two_status_axes_separate(dictionary):
    rift = dictionary.resolve("Dimensional Rift")
    assert rift["readiness"] == "complete"
    [projection] = dictionary.project_status(rift["mechanic_id"], event="turn_end", state={"stack": 3})
    result = projection["result"]
    assert result["mechanic_id"] == "status:Burst" and (result["amount"], result["unit"], result["then"]) == (3, "count", "expire")
    [bleed] = dictionary.project_status("status:Laceration", event="attack_coin_toss", state={"potency": 5, "count": 2})
    assert bleed["result"]["amount"] == 5 and bleed["result"]["then"] == {"action": "decrease", "unit": "count", "amount": 1}
    sinking = dictionary.project_status("status:Sinking", event="hit_by_attack", state={"potency": 3, "has_sp": False})
    assert [row["result"]["status"] for row in sinking] == ["inactive", "applicable"]
    assert sinking[-1]["result"]["affinity"] == "gloom" and sinking[-1]["result"]["amount"] == 3
    assert all(row["result"] is None for row in dictionary.project_status("status:Sinking", event="hit_by_attack", state={"potency": 3}))
    assert poise_critical_probability(3) == Fraction(3, 20) and poise_critical_probability(21) is None
    chain = dictionary.resolve("Tremor - Chain")
    inherited = next(rule for rule in chain["rules"] if rule["action"] == "share_unit_interaction")
    assert inherited["mechanic_id"] == "status:Vibration" and inherited["axes"] == ["potency", "count"]
    assert inherited["same_stock"] is None and chain["readiness"] == "partial"
    scabbard = dictionary.resolve("Resentful Scabbard")
    [gain] = _applicable(_project(dictionary, scabbard["mechanic_id"], "ally_or_self_hp_damage", hp_damage_taken=12))
    assert (gain["mechanic_id"], gain["unit"], gain["amount"]) == ("status:GrudgePersonal", "stack", 12)
    assert scabbard["readiness"] == "partial" and scabbard["definition_profile"]["uncovered_clauses"]
    ammo = dictionary.resolve("Scorch Propellant Ammo")
    [spend] = [rule for rule in ammo["rules"] if rule["action"] == "spend"]
    assert ammo["resource_profile"]["capacity"] == 15 and ammo["resource_profile"]["unit"] == "stack"
    assert spend["amount"] is None and spend["source_text"] == "Consumed when using certain Skills"


def test_sin_gates_use_stock_or_selected_chain_and_preserve_unknown(dictionary):
    assert project_sin_gate("owned", affinity="Wrath", minimum=2, stock={"Wrath": 2}) is True
    assert project_sin_gate("owned", affinity="Wrath", minimum=2, stock={"Wrath": 1}) is False
    assert project_sin_gate("owned", affinity="Wrath", minimum=2, stock={"Lust": 3}) is None
    selection = ["Wrath", "Lust", "Wrath"]
    assert project_sin_gate("resonance", affinity="Wrath", minimum=2, selected_skills=selection) is True
    assert project_sin_gate("absolute_resonance", affinity="Wrath", minimum=2, selected_skills=selection) is False
    assert project_sin_gate("absolute_resonance", affinity="Wrath", minimum=2, selected_skills=["Lust", "Wrath", "Wrath"]) is True
    assert project_sin_gate("resonance", affinity="Wrath", minimum=2, selected_skills=["Wrath", None]) is None
    assert dictionary.resolve("Absolute Resonance")["mechanic_id"] == "combat:sin_absolute_resonance"


def test_source_badges_and_concrete_keys_preserve_namespaces(dictionary):
    charge = dictionary.classify_tag("Charge (Boost)", "component_badge")
    assert charge["mechanic_id"] == "status:Charge" and charge["category"] == "resource_status"
    assert charge["role_hint"] == "boost" and "effect_type" not in charge
    assert dictionary.classify_tag("Pierce", "component_badge")["category"] == "physical_damage"
    assert dictionary.classify_tag("Wrath", "component_badge")["category"] == "sin_affinity"
    for value, category in (("Burn + Tremor", "build_theme"), ("The Index", "faction"), ("Burn", "trait")):
        assert dictionary.classify_tag(value, category)["mechanic_id"] is None
    raw_name = "Inertia of Drifting"
    assert dictionary.classify_tag(raw_name, "tooltip")["resolution"] == "ambiguous"
    assert dictionary.classify_tag(raw_name, "component_badge")["resolution"] == "ambiguous"
    assert dictionary.classify_tag(raw_name, "tooltip", source_key="ChargeKhaki")["mechanic_id"] == "status:ChargeKhaki"
    assert dictionary.classify_tag(raw_name, "tooltip", source_key="ChargeKhakiAlly")["mechanic_id"] == "status:ChargeKhakiAlly"
    assert dictionary.classify_tag("Burn", "tooltip", source_key="Breath")["resolution"] == "conflicting_key_and_label"


def test_icon_pairing_requires_matching_key_heading_and_single_asset(dictionary):
    html = ('<li id="Breath"><article><div><h2><img src="/assets/poise.png" alt="Poise">Poise</h2></div></article></li>'
            '<li id="Burst"><article><div><h2><img src="/assets/site.svg" alt="Brand">Rupture</h2></div></article></li>')
    glossary = {**dictionary.glossary, "records": [row for row in dictionary.glossary["records"] if row["tag"] in {"Breath", "Burst"}]}
    glossary = {**glossary, "source_html_sha256": hashlib.sha256(html.encode()).hexdigest()}
    example = StatusDictionary(glossary, staging.STATUS_RUN, html.encode())
    evidence = example.resolve("Poise")["icon_evidence"]
    assert evidence["mechanic_id"] == "status:Breath" and evidence["source_key"] == "Breath"
    assert evidence["url"].endswith("/assets/poise.png")
    assert example.resolve("Rupture")["icon_url"] is None


def test_pinned_catalog_projection_returns_tag_and_trigger_evidence():
    active = ("the-index-proselyte-paper-slip-faust", *[slug for slug in analysis.PILOT_ACTIVE if slug != "blade-lineage-salsu-faust"])
    report = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [{"sinner": "Meursault", "source_slug": "hollow-meursault"}],
                                   include_catalog_effects=True)["catalog_status_evidence"]
    factions = [row for row in report["tag_evidence"]["identity"][active[0]] if row["category"] == "faction"]
    assert {row["label"] for row in factions} >= {"The Fingers", "The Index"}
    assert all(row["source_snapshot_sha256"] and row["source_href"] and row["mechanic_id"] is None for row in factions)
    prescript = report["tag_evidence"]["definitions"]["status:IndexPrescriptFaust_0"]
    [goal] = [rule for rule in prescript["rules"] if rule["action"] == "qualify_prescript_goal"]
    assert prescript["readiness"] == "complete" and goal["source"]["sha256"]
    assert "any" in goal["condition_tree"]["all"][1]
    ego = report["tag_evidence"]["ego"]["hollow-meursault"]
    assert any(row["label"] == "Pride" and row["category"] == "sin_affinity" and row["component"] == "awakening:0" for row in ego)
    assert any(row["label"] == "Ashen Bullet" and row["mechanic_id"] == "status:BulletHole" for row in ego)
    effects = [row for row in report["effects"] if row["event_definition_id"] == "combat:event_on_hit"]
    assert effects and report["mechanic_definitions"][effects[0]["event_definition_id"]]["rules"][0]["event_scope"] == "coin"


def test_core_count_is_an_independent_projection_input(dictionary):
    def applicable(key, event, state):
        return [row["result"] for row in dictionary.project_status(key, event=event, state=state)
                if row["result"] and row["result"]["status"] == "applicable"]

    for key, event in (("Laceration", "attack_coin_toss"), ("Combustion", "turn_end"), ("Burst", "hit_by_attack")):
        identifier = f"status:{key}"
        [projection] = applicable(identifier, event, {"potency": 6, "count": 1})
        assert (projection["amount"], projection["remaining_count"]) == (6, 0)
        assert not applicable(identifier, event, {"potency": 6, "count": 0})
        [unknown_count] = applicable(identifier, event, {"potency": 6})
        assert unknown_count["remaining_count"] is None
    [sinking] = applicable("status:Sinking", "hit_by_attack", {"potency": 8, "count": 4, "has_sp": True})
    assert (sinking["action"], sinking["remaining_count"]) == ("fixed_sp_damage", 3)
    [spent] = applicable("status:Breath", "on_hit", {"critical_hit": True, "count": 2})
    assert spent["remaining_count"] == 1
    assert not applicable("status:Breath", "on_hit", {"critical_hit": False, "count": 2})
    [decay] = applicable("status:Breath", "turn_end", {"count": 2})
    assert decay["remaining_count"] == 1
    [charge] = applicable("status:Charge", "turn_end", {"count": 20})
    assert (charge["remaining_count"], charge["maximum"]) == (19, 20)
    [threshold] = applicable("status:Vibration", "tremor_burst_from_skill", {"potency": 5, "count": 3})
    assert threshold["action"] == "raise_stagger_threshold" and threshold["amount"] == 5


def test_conversions_preserve_axes_and_superposition_dispatch_is_exclusive(dictionary):
    state = {"current_variant": "status:Vibration", "incoming_variant": "status:VibrationEcho", "potency": 12, "count": 3}
    [conversion] = dictionary.project_status("status:Switch_Vibration", event="amplitude_conversion", state=state)
    assert conversion["result"]["preserved"] == {"potency": 12, "count": 3}
    assert conversion["result"]["variants"]["incoming_variant"] == "status:VibrationEcho"
    [unsupported] = dictionary.project_status("status:Switch_Vibration", event="amplitude_conversion",
                                              state={**state, "incoming_variant": "status:Charge"})
    assert unsupported["result"] == {"status": "inactive"}
    [same_variant] = dictionary.project_status("status:Switch_Vibration", event="amplitude_conversion",
                                               state={**state, "incoming_variant": "status:Vibration"})
    assert same_variant["result"] == {"status": "inactive"}
    [missing] = dictionary.project_status("status:Switch_Vibration", event="amplitude_conversion", state={**state, "count": None})
    assert missing["result"] is None
    superposed = {**state, "current_variant": "derived:tremor_superposition"}
    [ordinary] = dictionary.project_status("status:Switch_Vibration", event="amplitude_conversion", state=superposed)
    assert ordinary["result"] == {"status": "inactive"}
    rows = dictionary.project_status("derived:tremor_superposition", event="amplitude_conversion", state=superposed)
    [redirect] = [row["result"] for row in rows if row["result"]["status"] == "applicable"]
    assert redirect["output_id"] == "status:FusionVibration"
    rows = dictionary.project_status("status:FusionVibration", event="amplitude_entanglement", state=state)
    [fusion] = [row["result"] for row in rows if row["result"]["status"] == "applicable"]
    assert fusion["output_id"] == "derived:tremor_superposition" and fusion["preserved"] == {"potency": 12, "count": 3}


def test_compound_status_operations_project_each_change_once(dictionary):
    state = {"potency": 7, "count": 2}
    rows = dictionary.project_status("status:SinkingWhite", event="turn_end", state=state)
    [butterfly] = [row["result"] for row in rows if row["result"]["status"] == "applicable"]
    assert [(step["action"], step["unit"], step["amount"]) for step in butterfly["operations"]] == [
        ("set_value", "count", 0), ("generate", None, 7), ("set_value", "count", 7), ("set_value", "potency", 0),
    ]
    assert state == {"potency": 7, "count": 2}
    rows = dictionary.project_status("status:HighVoltageExoshell", event="turn_end", state={"stack": 4})
    [shell] = [row["result"] for row in rows if row["result"]["status"] == "applicable"]
    assert [(step["action"], step["mechanic_id"], step["amount"]) for step in shell["operations"]] == [
        ("generate", "status:Charge", 4), ("expire", "status:HighVoltageExoshell", None),
        ("expire_granted_shield", "combat:shield", None),
    ]
    assert all(step.get("after") == 0 for step in shell["operations"][1:])
    assert shell["operations"][-1]["granted_by"] == "status:HighVoltageExoshell"
    rows = dictionary.project_status("status:WideAreaRampage", event="coin_target_selection", state={"coin_index": 2})
    assert [row["result"]["status"] for row in rows] == ["inactive", "applicable"]
    assert rows[-1]["result"]["selector"] == "random_enemy_among_skill_targets"


def test_counter_projection_preserves_scope_and_mutually_exclusive_thresholds(dictionary):
    assert dictionary.resolve("Hysteria")["readiness"] == "complete"
    for sp, action in ((0, "decrease"), (-1, "increase")):
        rows = dictionary.project_status("status:HystericGauge", event="turn_end", state={"sp": sp})
        [active] = [row["result"] for row in rows if row["result"]["status"] == "applicable"]
        assert (active["action"], active["maximum"]) == (action, 3)
    state = {"count": 9, "bearer_spent_in_encounter": 29, "team_spent_in_encounter": 80}
    for identifier, amount in (("status:BloodDinner_Accumulation", 29), ("status:BloodDinner_Common_Accumulation", 80)):
        [row] = dictionary.project_status(identifier, event="counter_query", state=state)
        assert row["result"]["amount"] == amount and row["result"]["period"] == "encounter"
        assert row["result"]["resource_id"] == "status:BloodDinner"


def test_catalog_keeps_multiple_scaling_operands_and_affiliations_separate():
    snapshot = staging.read_json(staging.ROOT / staging.IDENTITY_RUN / "dawn-office-fixer-faust.json")
    dictionary = load_status_dictionary(staging.ROOT)
    source = snapshot["source_snapshot"]
    dictionary.register_entity(staging.ROOT, source["html_file"], source["sha256"], snapshot["source_url"])
    tags = dictionary.catalog_tags("identity", snapshot, ("skills",))
    assert {row["label"] for row in tags if row["category"] == "faction"} >= {"Fixer", "Dawn Office"}
    assert all(row["category"] != "trait" for row in tags)
    active = tuple("dawn-office-fixer-faust" if slug == "blade-lineage-salsu-faust" else slug for slug in analysis.PILOT_ACTIVE)
    report = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [], include_catalog_effects=True)["catalog_status_evidence"]
    rows = [row for row in report["effects"] if row["definition_match_status"] == "not_applicable_multiple_operands"]
    assert rows and any(set(row["related_definition_ids"]) >= {"status:Combustion", "status:Vibration"} for row in rows)
    assert all(row["mechanic_definition_id"] is None for row in rows)


def _project(dictionary, key, event, **facts):
    return [row["result"] for row in dictionary.project_status(key, event=event, state=facts)]


def _applicable(results):
    return [result for result in results if result and result["status"] == "applicable"]


def test_prescript_and_combo_preserve_nested_conditions(dictionary):
    def goal(**facts):
        return _project(dictionary, "status:IndexPrescriptFaust_0", "prescript_goal_check", **facts)

    [matched] = _applicable(goal(marked_skill=True, skill_used=True, target_hit=True))
    assert matched["action"] == "qualify_prescript_goal" and matched["recipient"] == "bearer"
    assert _applicable(goal(marked_skill=True, target_hit=True))
    assert {"status": "inactive"} in goal(marked_skill=False)
    assert None in goal(marked_skill=True, target_hit=False)

    state = {"pertinent_identity_on_field": True, "pertinent_identity_alive": True, "pertinent_identity_immobilized": False}
    assert None in _project(dictionary, "status:ComboSkill", "combo_activation_check", **state)
    assert not _applicable(_project(dictionary, "status:ComboSkill", "combo_activation_check", **state,
                                   pertinent_identity_staggered=True))
    assert _applicable(_project(dictionary, "status:ComboSkill", "combo_activation_check", **state,
                               pertinent_identity_corroded=False, pertinent_identity_staggered=False))


def test_talisman_application_requires_actual_count_spent(dictionary):
    def talisman(**facts):
        return _applicable(_project(dictionary, "status:Talisman", "on_hit", stack=5,
                                    target_rupture_count_before_spend=3, **facts))

    [pending] = talisman()
    assert pending["pending_operation_indices"] == [1]
    assert [step["action"] for step in pending["operations"]] == ["check_spend_requirement"]
    [unpaid] = talisman(target_rupture_count_actually_spent=0)
    assert len(unpaid["operations"]) == 1
    [paid] = talisman(target_rupture_count_actually_spent=1)
    request, application = paid["operations"]
    assert request["unit"] == "count" and request["amount"] == 1
    assert application["after"] == 0 and application["operation_index"] == 1
    assert (application["action"], application["recipient"], application["amount"], application["unit"]) == ("apply", "target", 2, None)


def test_time_moratorium_release_has_explicit_order_and_separate_counters(dictionary):
    [release] = _applicable(_project(dictionary, "status:TimeSuspend", "combat_end", count=1, stack=2, stored_damage=101))
    damage, burst = release["operations"]
    assert (damage["affinity"], damage["amount"]) == ("sloth", Fraction(1313, 10))
    assert (burst["action"], burst["amount"], burst["after"]) == ("trigger_burst", 2, 0)
    assert not _applicable(_project(dictionary, "status:TimeSuspend", "combat_end", count=2, stack=2, stored_damage=101))
    [reapply] = _applicable(_project(dictionary, "status:TimeSuspend", "active_time_moratorium_reapplied", stack=2, stored_damage=101))
    assert [step["action"] for step in reapply["operations"]] == ["status_damage", "trigger_burst", "expire"]
    assert reapply["operations"][2]["after"] == [0, 1] and "after" not in reapply["operations"][1]
    [end] = _applicable(_project(dictionary, "status:TimeSuspend", "turn_end"))
    assert [(step["action"], step["unit"]) for step in end["operations"]] == [("increase", "stack"), ("decrease", "count")]


def test_counter_scopes_and_fuel_conversion_preserve_runtime_evidence(dictionary):
    [counter] = _applicable(_project(dictionary, "status:CountSkillMidOutis", "shared_counter_check", counter_uses_this_turn=0,
                                    stamp_of_vengeance_used=True, turn_end=True, envy_absolute_resonance=6))
    assert (counter["amount"], counter["limit"], counter["limit_period"]) == (1, 1, "turn")
    assert not _applicable(_project(dictionary, "status:CountSkillMidOutis", "shared_counter_check", counter_uses_this_turn=1,
                                   stamp_of_vengeance_used=True))
    [after_zero] = _applicable(_project(dictionary, "status:CountSkillMidOutis", "counter_after_change", stack=0))
    assert after_zero["corresponding_skill"] == "Time to Unpack!"

    flags = {"healing_recipient_on_field": True, "ego_gift_healing": False}
    [feast] = _applicable(_project(dictionary, "status:DinnerField", "hp_healing_resolved", actual_hp_healed=108, **flags))
    assert (feast["amount"], feast["maximum"], feast["period"]) == (11, 999, "zone")
    [capped] = _applicable(_project(dictionary, "status:DinnerField", "hp_healing_resolved", actual_hp_healed=1200, **flags))
    assert capped["amount"] == 100
    assert not _applicable(_project(dictionary, "status:DinnerField", "hp_healing_resolved",
                                   actual_hp_healed=108, healing_recipient_on_field=True, ego_gift_healing=True))
    [reset] = _applicable(_project(dictionary, "status:DinnerField", "zone_change"))
    assert reset["action"] == "reset_value" and reset["amount"] is None

    [convert] = _applicable(_project(dictionary, "status:FirePunchFuel", "status_threshold_check", stack=50))
    assert convert["output_id"] == "status:FirePunchFuelOverheated"
    assert not _applicable(_project(dictionary, convert["output_id"], "status_threshold_check", stack=50))
    [revert] = _applicable(_project(dictionary, convert["output_id"], "status_threshold_check", stack=51))
    assert revert["output_id"] == "status:FirePunchFuel"
    [spent] = _applicable(_project(dictionary, convert["output_id"], "overheated_fuel_spent", actual_spent=6, stack=20))
    assert spent["resource_id"] == revert["output_id"] and spent["amount"] == 6


def test_shield_stagger_and_sniping_keep_exclusive_branches(dictionary):
    [shield] = _applicable(_project(dictionary, "status:NoirShieldUpDonQuixote", "turn_start", max_hp=253, stack=50))
    assert shield["amount"] == 25 and shield["mechanic_id"] == "combat:shield"
    assert not _applicable(_project(dictionary, "status:NoirShieldUpDonQuixote", "stagger_check", forced_stagger=True, stack=50))
    assert None in _project(dictionary, "status:NoirShieldUpDonQuixote", "stagger_check", stack=50)
    [stagger] = _applicable(_project(dictionary, "status:NoirShieldUpDonQuixote", "stagger_check", forced_stagger=False, stack=50))
    assert stagger["action"] == "prevent_stagger"
    [bloodfeast] = _applicable(_project(dictionary, "status:SwirlingBloodPersonality", "shield_bleed_damage_resolved",
                                         shield_bleed_damage=7, hp_damage_taken=12))
    assert (bloodfeast["mechanic_id"], bloodfeast["recipient"], bloodfeast["amount"]) == ("status:BloodDinner", "shared_battlefield", 7)
    [reversion] = _applicable(_project(dictionary, "derived:tremor_superposition", "turn_end",
                                      current_variant="derived:tremor_superposition", potency=12, count=3))
    assert reversion["output_id"] == "status:Vibration"
    assert reversion["output_axes"] == {"potency": None, "count": None}

    def sniping(**facts):
        return _applicable(_project(dictionary, "status:SnipingArrowMode", "combat_start", **facts))

    [expiration] = sniping(ego_skill_equipped_at_combat_start=True)
    assert expiration["action"] == "expire"
    [replacement] = sniping(ego_skill_equipped_at_combat_start=False)
    assert [step["action"] for step in replacement["operations"]] == ["replace_skill", "use_replaced_skill"]
    assert replacement["operations"][1]["after"] == 0
    assert sniping() == []


def test_explicit_skill_threshold_uses_known_values_and_keeps_compound_text():
    instruction = execution_instruction('[On Use] At 30 Fire Butterfly Coffin, activate as "Example" instead', None)
    assert instruction["condition_fact_label"] == "Fire Butterfly Coffin"
    assert assess_execution(instruction, event="on_use", condition_facts={"source_condition_value": 30}) == "eligible"
    assert assess_execution(instruction, event="on_use", condition_facts={"source_condition_value": 31}) == "blocked"
    assert assess_execution(instruction, event="on_use", condition_facts={}) == "unknown"
    compound = execution_instruction('[On Use] At 30 Fire Butterfly Coffin and 5 Burn, activate as "Example" instead', None)
    assert "condition_tree" not in compound
    assert assess_execution(compound, event="on_use", condition_facts={"source_condition_value": 30}) == "unknown"


def test_embers_and_holding_breath_keep_runtime_axes_separate(dictionary):
    key = "status:FaustFlameMothEmber"
    [reset] = _applicable(_project(dictionary, key, "hit_received", bearer_has_burn=False, hitting_skill_inflicts_burn=True))
    [lose] = _applicable(_project(dictionary, key, "hit_received", bearer_has_burn=True, hitting_skill_inflicts_burn=True))
    assert (reset["action"], reset["amount"], lose["action"], lose["amount"]) == ("set_value", 6, "decrease", 1)
    [pending] = _applicable(_project(dictionary, key, "embers_count_after_change", count=0))
    assert pending["pending_operation_indices"] == [2]
    [last] = _applicable(_project(dictionary, key, "embers_count_after_change", count=0, embers_potency_after_decrease=0))
    assert len(last["operations"]) == 2 and last["operations"][0]["count_decrement"] == 1
    [next_cycle] = _applicable(_project(dictionary, key, "embers_count_after_change", count=0, embers_potency_after_decrease=1))
    assert next_cycle["operations"][-1]["after"] == 1 and next_cycle["operations"][-1]["amount"] == 6

    key = "status:HoldingBreath"
    facts = {"bearer_poise_potency": 18, "bearer_poise_count": 5}
    [pending] = _applicable(_project(dictionary, key, "on_crit", **facts))
    assert pending["operations"][0]["amount"] == Fraction(18, 5)
    assert pending["operations"][0]["amount_basis"] == "unrounded_formula"
    assert pending["pending_operation_indices"] == [1, 2]
    [resolved] = _applicable(_project(dictionary, key, "on_crit", actual_poise_potency_spent=3, **facts))
    assert (resolved["operations"][1]["amount"], resolved["operations"][1]["unit"]) == (12, "percent")
    assert not _applicable(_project(dictionary, key, "on_crit", bearer_poise_potency=18, bearer_poise_count=4))


def _field_unit(unit_id, **facts):
    return {"unit_id": unit_id, "relation": "ally", "battle_role": "active", **facts}


@pytest.mark.parametrize(("clause", "winner"), [
    ("1 ally with the lowest HP", "wounded"),
    ("1 ally that has the lowest Max HP", "small"),
    ("1 ally with the lowest current HP percentage", "wounded"),
    ("1 ally that has the highest SP", "small"),
    ("1 ally with the slowest Speed", "small"),
    ("1 ally that has the lowest Charge Count", "wounded"),
])
def test_source_ally_rank_uses_the_exact_operand(clause, winner):
    roster = [
        _field_unit("wounded", hp=40, max_hp=200, sp=5, speed=7, status_stocks={"status:Charge": {"count": 2}}),
        _field_unit("small", hp=45, max_hp=100, sp=20, speed=3, status_stocks={"status:Charge": {"count": 6}}),
        _field_unit("support", battle_role="support", hp=0, max_hp=1, sp=45, speed=1, status_ids=[]),
    ]
    selection = source_ally_selection(clause)
    assert project_recipient_selection(selection, {"recipient_pool": roster})["selected_ids"] == [winner]
    assert project_recipient_selection(selection, {})["status"] == "unknown"
    assert source_ally_selection("1 ally with the lowest SP among other Le Noir allies") is None


def test_nebulizer_counts_own_status_and_other_allies_separately(dictionary):
    pool = [
        _field_unit("owner"),
        _field_unit("low", poise_skill_user=True, status_stocks={"status:Breath": {"potency": 1, "count": 12}}),
        _field_unit("tied-a", poise_skill_user=True, status_stocks={"status:Breath": {"potency": 7}}),
        _field_unit("tied-b", poise_skill_user=True, status_stocks={"status:Breath": {"potency": 7}}),
        _field_unit("other", poise_skill_user=False),
        _field_unit("reserve", poise_skill_user=True, battle_role="support"),
    ]
    state = {"bearer_id": "owner", "stack": 2, "recipient_pool": pool, "pride_absolute_resonance_active": True}
    [rule] = _applicable(_project(dictionary, "status:NebulizerInhale", "combat_start", **state))
    own_potency, own_count, allies_potency, allies_count = rule["operations"]
    assert [(row["unit"], row["amount"]) for row in rule["operations"]] == [("potency", 3), ("count", 3)] * 2
    assert own_potency["recipient_selection"] == own_count["recipient_selection"]
    assert own_count["recipient_selection"]["selected_ids"] == ["owner"]
    assert allies_potency["recipient_selection"] == allies_count["recipient_selection"] == {
        "status": "conditional", "selected_ids": ["low"], "candidate_ids": ["low", "tied-a", "tied-b"],
    }
    assert not _applicable(_project(dictionary, "status:NebulizerInhale", "combat_start",
                                   **{**state, "pride_absolute_resonance_active": False}))


def test_support_ally_and_faction_scope_reject_ineligible_targets(dictionary):
    pool = [
        _field_unit("late", deployment_order=5, can_be_targeted_by_skill=True, factions=["Heishou Pack"]),
        _field_unit("early", deployment_order=2, can_be_targeted_by_skill=True, factions=["Dawn Office"]),
        _field_unit("enemy", relation="enemy", deployment_order=1, can_be_targeted_by_skill=True, factions=["Heishou Pack"]),
        _field_unit("reserve", battle_role="support", deployment_order=0, can_be_targeted_by_skill=True, factions=["Heishou Pack"]),
    ]
    [auto] = _applicable(_project(dictionary, "status:SupportAlly", "skill_target_selection",
                                  auto_targeting=True, recipient_pool=pool))
    assert auto["recipient_selection"]["selected_ids"] == ["early"]
    [manual] = _applicable(_project(dictionary, "status:SupportAlly", "skill_target_selection",
                                    auto_targeting=False, regular_encounter=False, recipient_pool=pool, chosen_recipient_id="enemy"))
    assert manual["recipient_selection"]["status"] == "ineligible"
    [heishou] = _applicable(_project(dictionary, "status:HeishouSynergy", "status_active", stack=5, recipient_pool=[*pool, pool[0]]))
    assert heishou["operations"][1]["recipient_selection"]["selected_ids"] == ["late"]
    assert heishou["operations"][1]["mechanic_id"] == "status:AttackUp"


def test_random_recipients_and_qualifying_attack_targets(dictionary):
    pool = [_field_unit("owner"), *[_field_unit(key) for key in ("a", "b", "c", "d")]]
    [aroma] = _applicable(_project(dictionary, "status:AlriuneEGOThey", "tremor_burst_received", bearer_is_abnormality=False,
                                   bearer_id="owner", recipient_pool=pool))
    assert aroma["amount_range"] == [1, 2]
    assert aroma["recipient_selection"] == {"status": "conditional", "selected_ids": [], "candidate_ids": ["a", "b", "c", "d"]}
    enemies = [_field_unit(key, relation="enemy", hp=hp, attackable=can_hit)
               for key, hp, can_hit in (("primary", 1, True), ("protected", 2, False), ("a", 3, True), ("b", 8, True), ("c", 9, True))]
    [follow] = _applicable(_project(dictionary, "status:ForwardToTheKing", "on_hit", attack_weight=1, resulting_coin_value=21,
                                   hit_target_id="primary", recipient_pool=enemies))
    assert follow["amount"] == Fraction(21, 2)
    assert follow["recipient_selection"]["selected_ids"] == ["a", "b"]


def test_tibia_thresholds_and_amplification_use_the_same_recipient(dictionary):
    key = "status:TibiaPersonality"
    state = {"skill_category": "clashable_counter", "corpus_ingredient_potency": 5}
    powers = _applicable(_project(dictionary, key, "skill_roll", **state))
    assert len(powers) == 3 and sum(row["amount"] for row in powers) == 3
    [damage] = _applicable(_project(dictionary, key, "attack_hit", **state, target_is_enemy=True,
                                     target_status_ids=["status:Laceration", "status:RedApricotBlossom"]))
    assert damage["amount"] == 10
    applied = {**state, "applied_status_id": "status:Laceration", "applied_status_axis": "count", "hit_target_id": "target"}
    [bonus] = _applicable(_project(dictionary, key, "status_application", **applied, application_recipient_id="target"))
    assert bonus["requires_same_target"] and bonus["requires_additional_application"] and bonus["amount"] == 1
    assert not _applicable(_project(dictionary, key, "status_application", **applied, application_recipient_id="other"))
    assert None in _project(dictionary, key, "status_application", **applied)


def test_charged_sting_does_not_share_unrelated_stocks_or_repeat_loss(dictionary):
    key = "status:ChargedSting"
    qualifying = {"mechanic_id": "status:ChargeKhakiAlly", "unit": "count", "action": "consume"}
    actions = [qualifying, {**qualifying, "mechanic_id": "status:Charge"}]
    [bonus] = _applicable(_project(dictionary, key, "attack_hit", stack=5, attacking_skill_is_envy=True, skill_mechanic_actions=actions))
    assert bonus["amount"] == 40 and bonus["status_family"] == "status:Charge"
    assert not _applicable(_project(dictionary, key, "attack_hit", stack=5, attacking_skill_is_envy=True,
                                   skill_mechanic_actions=[{**qualifying, "mechanic_id": "status:FirePunchFuel", "unit": "stack"}]))
    assert None in _project(dictionary, key, "attack_hit", stack=5, attacking_skill_is_envy=True)
    state = {"bearer_was_hit_by_qualifying_skill": True, "attacking_skill_is_base_attack": True,
             "attacking_skill_inflicts_charged_sting": False, "skill_mechanic_actions": actions}
    [loss] = _applicable(_project(dictionary, key, "charged_sting_decay_check", **state, decay_window="attack_end",
                                  charged_sting_loss_already_resolved_for_hit=False))
    assert loss["amount"] == 1
    assert not _applicable(_project(dictionary, key, "charged_sting_decay_check", **state, decay_window="turn_end",
                                   charged_sting_loss_already_resolved_for_hit=True))
    assert not _applicable(_project(dictionary, key, "charged_sting_decay_check", decay_window="attack_end",
                                   charged_sting_loss_already_resolved_for_hit=False,
                                   **{**state, "attacking_skill_inflicts_charged_sting": True}))


def test_catalog_mechanic_effects_publish_source_selectors_on_real_roster():
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO,
                                   include_catalog_effects=True)["catalog_status_evidence"]
    rows = report["recipient_selection_evidence"]
    [row] = [item for item in rows if item["effect"]["source_component_key"] == "blade-lineage-salsu-yi-sang:passives:1"]
    assert row["effect"]["source_snapshot_sha256"] and row["effect"]["conditions_status"] == "parsed_candidate"
    [projection] = row["interaction"]["recipient_projection"]
    assert projection["rule"]["priorities"] == [{"field": "sp", "direction": "desc"}]
    assert projection["activation"] == "unknown" and projection["status"] == "conditional"
    assert len(projection["candidate_ids"]) == 7


@pytest.mark.parametrize(("build_id", "mechanic"), [
    ("limbusdeck:alteration-shop-rodion-charge-tremor", "status:PersonalityCharge"),
    ("limbusdeck:heishou-rupture-chapter10", "status:HeishouSynergy"),
])
def test_published_build_members_expose_source_mechanics(build_id, mechanic):
    examples = staging.read_json(staging.ROOT / staging.BUILD_RUN)
    members = [row for row in examples["build_members"] if row["build_id"] == build_id]
    slugs = [row["provenance"]["identity_source"]["source_slug"] for row in members]
    sinners = {row["sinner_id"] for row in members}
    sinner_slugs = "yi_sang faust don_quixote ryoshu meursault hong_lu heathcliff ishmael rodion sinclair outis gregor".split()
    support = [f"lcb-sinner-{sinner.replace('_', '-')}" for sinner in sinner_slugs if sinner not in sinners]
    report = analysis.analyze_team(slugs, support, [], include_catalog_effects=True)["catalog_status_evidence"]
    definition = report["tag_evidence"]["definitions"][mechanic]
    assert definition["rules"] and definition["source"]["sha256"]
    if mechanic == "status:PersonalityCharge":
        owner = next(row for row in report["recipient_selection_evidence"] if
                     row["effect"]["source_component_key"] == "haute-couture-alteration-shop-rodion:skills:1")
        [selection] = owner["interaction"]["recipient_projection"]
        assert selection["status"] == "conditional" and selection["activation"] == "unknown"
        assert selection["rule"]["coincident_application_count"] is None
        branches = selection["rule"]["include_selections"]
        assert branches[1]["priorities"][0]["predicate"]["value"] == mechanic
        pool = [_field_unit("rodion", hp=100, max_hp=100, deployment_order=2, mechanic_roles=[]),
                _field_unit("charge", hp=10, max_hp=100, deployment_order=3, mechanic_roles=[mechanic]),
                _field_unit("other", hp=80, max_hp=100, deployment_order=1, mechanic_roles=[])]
        projection = project_recipient_selection(selection["rule"], {"bearer_id": "rodion", "recipient_pool": pool})
        assert projection["selected_ids"] == ["rodion", "charge"]


def test_buffet_substitution_keeps_charge_and_actual_payment_separate(dictionary):
    state = {"skill_spend_mechanic_id": "status:Charge", "skill_spend_axis": "count", "skill_user_factions": ["Le Rouge"],
             "charge_count_shortfall": 3, "buffet_available": 5, "skill_user_id": "ally", "skill_execution_id": "skill-a"}
    [pending] = _applicable(_project(dictionary, "status:TransformSinclair", "skill_resource_check", **state))
    assert [(row["mechanic_id"], row["amount"]) for row in pending["operations"]] == [("status:DinnerField", 3)]
    receipt = _receipt("status:DinnerField", 3, owner="ally", execution_id="skill-a", origin="noble_dignity")
    [paid] = _applicable(_project(dictionary, "status:TransformSinclair", "resource_consumption_resolved",
                                 noble_dignity_buffet_spent=receipt, **state))
    assert (paid["mechanic_id"], paid["recipient"], paid["amount"]) == ("status:Charge", "skill_user", 3)
    assert not _applicable(_project(dictionary, "status:TransformSinclair", "resource_consumption_resolved",
                                   noble_dignity_buffet_spent={**receipt, "execution_id": "other-skill"}, **state))
    assert not _applicable(_project(dictionary, "status:TransformSinclair", "skill_resource_check",
                                   **{**state, "skill_spend_mechanic_id": "status:FirePunchFuel"}))
    assert not _applicable(_project(dictionary, "status:TransformSinclair", "skill_resource_check",
                                   **{**state, "skill_user_factions": ["Le Noir"]}))
    partial = _project(dictionary, "status:TransformSinclair", "skill_resource_check", **{**state, "buffet_available": 2})
    assert {"status": "unknown", "reason": "partial_payment_policy"} in partial
    assert not _applicable(partial)


def test_workshop_fuel_and_nerve_strike_keep_source_scope(dictionary):
    [fuel] = _applicable(_project(dictionary, "status:FirePunchFuel", "encounter_start", firefist_workshop_passive_active=True))
    assert fuel["amount"] == 100 and fuel["unit"] == "stack"
    conversion = _applicable(_project(dictionary, "status:FirePunchFuel", "status_threshold_check",
                                      firefist_workshop_passive_active=True, stack=50))
    [stock] = [row for row in conversion if row["action"] == "describe_conversion_stock"]
    assert stock["conversion_stock"] == {"unit": "stack", "source_quantity": "all", "destination_quantity": None}

    key = "status:DianxueHongLu"
    state = {"stack": 3, "marked_locus_id": "part-a", "status_inflicter_id": "hong-lu", "skill_actor_id": "hong-lu"}
    powers = _applicable(_project(dictionary, key, "skill_roll", skill_target_locus_id="part-a", **state))
    assert {row["parameter"] for row in powers} == {"clash_power", "base_power"}
    assert not _applicable(_project(dictionary, key, "skill_roll", skill_target_locus_id="part-b", **state))
    [replacement] = _applicable(_project(dictionary, key, "same_status_reapplied", new_mark_locus_id="part-a",
                                        new_inflicter_id="different", **state))
    assert replacement["action"] == "replace_mark" and replacement["preserved"] == {"stack": 3}


def test_source_selection_excludes_units_with_mark_and_keeps_random_options(dictionary):
    key = "status:UninvitedGuestPersonality"
    pool = [_field_unit("already-marked", status_ids=[key]), _field_unit("unmarked", status_ids=[]),
            _field_unit("unknown"), _field_unit("bearer", status_ids=[])]
    [transfer] = _applicable(_project(dictionary, key, "bearer_defeated", bearer_id="bearer", recipient_pool=pool))
    assert transfer["operations"][1]["after"] == 0
    assert transfer["operations"][1]["recipient_selection"] == {
        "status": "conditional", "selected_ids": [], "candidate_ids": ["unmarked", "unknown"],
    }
    [choice] = _applicable(_project(dictionary, "status:ThankyouDocentRodion", "turn_start", stack=3))
    assert choice["amount"] == 3 and choice["random"] and len(choice["choice_options"]) == 2
    assert dictionary.resolve("status:ThankyouDocentRodion")["readiness"] == "complete"


def test_resource_healing_and_transfer_keep_owner_and_ally_distinct(dictionary):
    pool = [_field_unit("owner", hp=100, max_hp=100, sp=0),
            _field_unit("low-hp", hp=25, max_hp=100, sp=15), _field_unit("low-sp", hp=50, max_hp=100, sp=-12)]
    state = {"bearer_id": "owner", "recipient_pool": pool, "from_bearer_base_skill": True}
    [heal_hp] = _applicable(_project(dictionary, "status:Emptiness", "resource_gain_resolved", **state, max_hp=215,
                                    red_eyes_gained=3, red_eyes_heals_this_turn=0, gained_resource_id="status:RedEyeFirst"))
    assert heal_hp["amount"] == Fraction(129, 20)
    assert heal_hp["recipient_selection"]["selected_ids"] == ["owner", "low-hp"]
    [heal_sp] = _applicable(_project(dictionary, "status:Emptiness", "resource_gain_resolved", **state,
                                    penitence_gained=3, penitence_heals_this_turn=1, gained_resource_id="status:PenanceFirst"))
    assert heal_sp["amount"] == Fraction(3, 2)
    assert heal_sp["recipient_selection"]["selected_ids"] == ["owner", "low-sp"]
    [transfer] = _applicable(_project(dictionary, "status:SheutFracture", "bearer_defeated",
                                     bearer_id="owner", recipient_pool=pool, stack=7))
    assert transfer["amount"] == 3 and transfer["recipient_selection"]["selected_ids"] == ["low-hp"]


@pytest.mark.parametrize("mechanic", ["BloodArmorPersonalityFirst", "BloodScissorPersonalityFirst", "BloodyHandGregFirst"])
def test_named_stock_stages_use_exclusive_thresholds_and_unknown_carryover(dictionary, mechanic):
    key = f"status:{mechanic}"
    def transitions(**state):
        return _project(dictionary, key, "status_stage_check", **state)

    assert not _applicable(transitions(current_stage=1, stage_threshold_value=9))
    [second] = _applicable(transitions(current_stage=1, stage_threshold_value=10))
    [third] = _applicable(transitions(current_stage=2, stage_threshold_value=24))
    [previous] = _applicable(transitions(current_stage=3, stage_threshold_value=19))
    assert (second["output_stage"], third["output_stage"], previous["output_stage"]) == (2, 3, 2)
    assert all(rule["mechanic_id"] == key and rule["conversion_stock"]["destination_quantity"] is None
               for rule in (second, third, previous))
    assert None in transitions(current_stage=2)
    assert not _applicable(transitions(current_stage=2, stage_threshold_value=11))
    [jump] = _applicable(transitions(current_stage=1, stage_threshold_value=21))
    assert jump["action"] == "unresolved_stage_transition" and jump["output_stage"] is None


def test_red_eyes_and_penitence_have_distinct_stages_and_preserve_the_stock(dictionary):
    [red] = _applicable(_project(dictionary, "status:RedEyeFirst", "resource_value_changed", current_stage=1, value=8))
    assert (red["output_stage"], red["destination_label"], red["preserved"]) == (2, "Red Eyes - Alert", {"value": 8})
    assert not _applicable(_project(dictionary, "status:RedEyeFirst", "resource_value_changed", current_stage=2, value=15))
    [penitence] = _applicable(_project(dictionary, "status:PenanceFirst", "resource_value_changed", current_stage=2, value=16))
    assert penitence["output_stage"] == 3 and penitence["mechanic_id"] == "status:PenanceFirst"
    [heal] = _applicable(_project(dictionary, "status:PenanceFirst", "on_hit", base_coin_gained_penance=True, current_stage=3))
    assert heal["amount"] == 6 and heal["unit"] == "sp"


def test_borrowed_time_stock_tick_and_next_turn_paths(dictionary):
    key = "status:TimeRentalTwoPersonality"
    outputs = _applicable(_project(dictionary, key, "turn_end", count=3, stack=4))
    bonus, tick = [row["operations"] for row in outputs]
    assert {row["mechanic_id"]: row["amount"] for row in bonus} == {
        "status:Agility": 2, "status:ParryingResultUp": 2, "status:Vulnerable": 2}
    assert tick[-1]["remaining_count"] == 2
    bind, tick = _applicable(_project(dictionary, key, "turn_end", count=1, stack=4))
    assert bind["mechanic_id"] == "status:Binding" and bind["amount"] == 6
    assert tick["operations"][-1]["remaining_count"] == 0
    assert not _applicable(_project(dictionary, key, "turn_start", pending_bind=3, pending_haste=3, stagger_check_scheduled=True))
    [result] = _applicable(_project(dictionary, key, "turn_start", pending_bind=3, pending_haste=2, stagger_check_scheduled=True))
    assert [row["action"] for row in result["operations"]] == ["expire", "apply_stagger"]
    [grant] = _applicable(_project(dictionary, key, "combat_start", borrowed_time_guard_owner="t-corp-class-3-vdcu-staff-outis",
                                     already_has_borrowed_time=False, borrowed_time_guard_grants_this_turn=0))
    assert (grant["amount"], grant["unit"], grant["at"]) == (4, None, "turn_end")


def test_overcharge_counts_and_barrier_shield_are_separate_resources(dictionary):
    [damage] = _applicable(_project(dictionary, "status:WOverCharge", "attack_hit", bearer_charge_potency=4))
    assert damage["amount"] == -25
    [turn_end] = _applicable(_project(dictionary, "status:WOverCharge", "turn_end"))
    assert [(row["mechanic_id"], row["amount"]) for row in turn_end["operations"][:2]] == [("status:Charge", 10), ("status:Enhancement", 2)]
    assert not _applicable(_project(dictionary, "status:WOverCharge", "hit_received", overcharge_hit_activations_this_turn=5))
    [expires] = _applicable(_project(dictionary, "status:WOverCharge", "turn_start", panicked=True))
    assert expires["action"] == "expire"
    facts = {"cca_overcharge_guard_active": True, "overcharge_guard_grants_this_turn": 0}
    [activate] = _applicable(_project(dictionary, "status:WOverCharge", "combat_start", bearer_charge_count=14, **facts))
    assert activate["at"] == "next_turn"
    assert not _applicable(_project(dictionary, "status:WOverCharge", "combat_start", bearer_charge_count=15, **facts))
    key = "status:ChargeForceField"
    for employee, amount in ((False, 6), (True, 10)):
        [shield] = _applicable(_project(dictionary, key, "barrier_granted", bearer_is_w_corp_employee=employee, charge_barrier_units=2))
        assert shield["amount"] == amount and shield["granted_by"] == key
    assert not _applicable(_project(dictionary, key, "barrier_shield_loss_resolved", barrier_units=2, bearer_is_w_corp_employee=True,
                                   shield_from_this_barrier_lost_since_last_debit=4))


def test_focusing_uses_only_charge_potency_and_has_one_conditional_debit(dictionary):
    key = "status:VibrationFocusing"
    state = {"count": 3, "potency": 15, "attacker_charge_status_stocks": {
        "status:Charge": {"potency": 3, "count": 17}, "status:ChargeKhakiAlly": {"potency": 2},
        "status:FirePunchFuel": {"potency": 100},
    }, "burst_was_from_skill_or_passive": True}
    [normal] = _applicable(_project(dictionary, key, "tremor_burst", burst_source_factions=[], **state))
    damage, debit = normal["operations"]
    assert (damage["amount"], damage["affinity"], debit["remaining_count"]) == (15, "sloth", 2)
    [noir] = _applicable(_project(dictionary, key, "tremor_burst", burst_source_factions=["Le Noir"], **state))
    assert noir["operations"] == [{"operation_index": 0, **{k: v for k, v in damage.items() if k != "operation_index"}}]
    [unknown] = _applicable(_project(dictionary, key, "tremor_burst", **state))
    assert unknown["pending_operation_indices"] == [1]
    capped = {**state, "attacker_charge_status_stocks": {"status:Charge": {"potency": 12}}}
    [rule] = _applicable(_project(dictionary, key, "tremor_burst", burst_source_factions=[], **capped))
    assert rule["operations"][0]["amount"] == 18
    assert None in _project(dictionary, key, "tremor_burst", **{**state, "attacker_charge_status_stocks": None})


def test_nails_and_camaraderie_spend_from_their_own_stocks_once(dictionary):
    nails = "status:NiddlePinGather"
    assert not _applicable(_project(dictionary, nails, "on_use", stack=14))
    [weight] = _applicable(_project(dictionary, nails, "on_use", stack=15))
    assert weight["amount"] == 1 and weight["parameter"] == "attack_weight"
    facts = {"attack_weight_granted_by_nails": 2, "nails_spend_already_applied_for_skill": False}
    assert not _applicable(_project(dictionary, nails, "attack_end", stack=29, **facts))
    assert None in _project(dictionary, nails, "attack_end", **facts)
    [spend] = _applicable(_project(dictionary, nails, "attack_end", stack=30, **facts))
    assert spend["amount"] == 30 and spend["mechanic_id"] == nails
    assert not _applicable(_project(dictionary, nails, "attack_end", stack=30,
                                   **{**facts, "nails_spend_already_applied_for_skill": True}))

    camaraderie = "status:ComboWedgeDawn"
    [four] = _applicable(_project(dictionary, camaraderie, "turn_start", stack=4, dashboard_has_camaraderie_skill=False))
    [five] = _applicable(_project(dictionary, camaraderie, "turn_start", stack=5, dashboard_has_camaraderie_skill=True))
    assert four["selector"] == "priority_leftmost_slot_bottom_row_base_skill"
    assert five["selector"] == "existing_camaraderie_skill" and four["corresponding_skill"] != five["corresponding_skill"]
    [spent] = _applicable(_project(dictionary, camaraderie, "attack_end", stack=5, skill_name=five["corresponding_skill"],
                                     camaraderie_spend_already_applied=False))
    assert spent["amount"] == 5 and spent["mechanic_id"] == camaraderie


def test_blooming_thorn_support_depends_on_actual_bleed_reduced_on_the_chosen_ally(dictionary):
    key = "status:BloomingThornsRodionFirst"
    roster = [_field_unit("victim", status_stocks={"status:Laceration": {"potency": 8}}),
              _field_unit("other", status_stocks={"status:Laceration": {"potency": 3}})]
    scope = {"rodion_support_passive_active": True, "owned_lust": 3, "owned_envy": 3, "recipient_pool": roster,
             "selected_ally_bleed_potency": 8, "selected_ally_id": "victim"}
    [pending] = _applicable(_project(dictionary, key, "turn_end", **scope))
    assert pending["pending_operation_indices"] == [1] and pending["operations"][0]["amount"] == 6
    assert pending["operations"][0]["recipient_selection"]["selected_ids"] == ["victim"]
    [wrong] = _applicable(_project(dictionary, key, "turn_end", **scope, bleed_reduced_ally_id="other", actual_bleed_potency_reduced=5))
    assert len(wrong["operations"]) == 1
    [paid] = _applicable(_project(dictionary, key, "turn_end", **scope, bleed_reduced_ally_id="victim", actual_bleed_potency_reduced=5))
    assert paid["operations"][1]["amount"] == 2 and paid["operations"][1]["mechanic_id"] == key


def test_status_component_transitions_are_available_in_team_evidence():
    active = tuple("wedge-office-rep-outis" if name == "lcb-sinner-ryoshu" else name for name in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-ryoshu" if name == "lcb-sinner-outis" else name for name in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [], include_catalog_effects=True)["catalog_status_evidence"]
    key = "status:ComboWedgeDawn"
    evidence = [row for row in report["effects"] if key in row.get("component_rule_definition_ids", [])]
    assert evidence and all(row["effect"]["source_component_key"].startswith("wedge-office-rep-outis:") for row in evidence)
    definition = report["mechanic_definitions"][key]
    assert any(rule["action"] == "request_spend" for rule in definition["rules"])
    assert any(rule["source"].get("sha256") and rule["action"] == "replace_skill" for rule in definition["rules"])


def _receipt(key, amount, *, unit="value", owner="bearer", change="change", action="consume", **context):
    return {"resource_id": key, "unit": unit, "amount": amount, "owner_id": owner, "change_id": change,
            "action": action, **context}


def test_sheut_maximum_uses_sinking_axes_and_an_independent_once_per_turn_grant(dictionary):
    key = "status:SheutFracture"
    state = {"stack": 10, "bearer_sinking_potency": 7, "bearer_sinking_count": 3,
             "sheut_fragility_grants_this_turn": 0, "sheut_reaction_already_resolved": False}
    [result] = _applicable(_project(dictionary, key, "max_stack_check", **state))
    fragility, damage, debit, expire = result["operations"]
    assert (fragility["mechanic_id"], damage["amount"], debit["remaining_count"], expire["after"]) == (
        "status:AzureTakeDamageUp", 7, 2, 1)
    assert sum(step["mechanic_id"] == "status:Sinking" for step in result["operations"] if step.get("mechanic_id")) == 1
    [repeat] = _applicable(_project(dictionary, key, "max_stack_check", **{**state, "sheut_fragility_grants_this_turn": 1}))
    assert all(step["operation_index"] != 0 for step in repeat["operations"])
    [unknown] = _applicable(_project(dictionary, key, "max_stack_check", **{**state, "bearer_sinking_count": None}))
    assert unknown["pending_operation_indices"] == [2]
    assert not _applicable(_project(dictionary, key, "max_stack_check", **{**state, "sheut_reaction_already_resolved": True}))


def test_naildle_uses_the_actual_stack_loss_only_for_its_bearer(dictionary):
    key = "status:NiddlePinAlly"
    loss = _receipt(key, 3, unit="stack", action="decrease", change="naildle-1")
    [result] = _applicable(_project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", stack_loss=loss))
    bleed, damage = result["operations"]
    assert (bleed["mechanic_id"], bleed["unit"], bleed["amount"]) == ("status:Laceration", "potency", 3)
    assert (damage["amount"], damage["affinity"], damage["resolved_change_id"]) == (9, "lust", "naildle-1")
    assert None in _project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", stack=10)
    for invalid in ({**loss, "owner_id": "other"}, {**loss, "resource_id": "status:Laceration"},
                    {**loss, "amount": 0}, {**loss, "action": "request_spend"}):
        assert not _applicable(_project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", stack_loss=invalid))
    assert not _applicable(_project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", stack_loss=loss,
                                   handled_resource_change_ids_for_projection=["naildle-1"]))
    turn_end = _applicable(_project(dictionary, key, "turn_end", stack=3, enemy_crimson_god_sinclair_on_field=True,
                                   bearer_still_has_naildle=True))
    assert [row["mechanic_id"] for row in turn_end if row["action"] == "apply"] == ["status:BoneNailSinclair"]


def test_skullbuster_separates_eligibility_requested_spend_and_actual_bonuses(dictionary):
    red, penance = "status:RedEyeFirst", "status:PenanceFirst"
    gate = {"resolved_source_component_key": "lobotomy-ego-red-eyes-and-penitence-ryoshu:skills:2", "penitence_value": 20}
    assert not _applicable(_project(dictionary, red, "before_use", red_eyes_value=14, **gate))
    [replacement] = _applicable(_project(dictionary, red, "before_use", red_eyes_value=15, **gate))
    assert replacement["corresponding_skill"] == "Serious Skullbuster"

    scope = {"resolved_skill_name": "Serious Skullbuster", "bearer_id": "bearer", "skill_execution_id": "skill-3"}
    [request] = _applicable(_project(dictionary, red, "on_use", red_eyes_value=18, penitence_value=19,
                                    skullbuster_spends_already_requested=False, **scope))
    assert [(op["mechanic_id"], op["amount"]) for op in request["operations"]] == [(red, 18), (penance, 19)]
    assert None in _project(dictionary, red, "resource_consumption_resolved", red_eyes_value=20, **scope)
    facts = {"skill_name": "Serious Skullbuster", "trigger": "on_use", "execution_id": "skill-3"}
    spent_red, spent_penance = _receipt(red, 17, change="red", **facts), _receipt(penance, 20, change="pen", **facts)
    [coin] = _applicable(_project(dictionary, red, "resource_consumption_resolved", red_eyes_spent=spent_red, **scope))
    [base] = _applicable(_project(dictionary, penance, "resource_consumption_resolved", penitence_spent=spent_penance, **scope))
    assert (coin["parameter"], coin["amount"], base["parameter"], base["amount"]) == ("coin_power", 3, "base_power", 4)
    [damage] = _applicable(_project(dictionary, red, "attack_hit", coin_index=3,
                                    red_eyes_spent=spent_red, penitence_spent=spent_penance, **scope))
    assert damage["amount"] == 148 and damage["resolved_change_ids"] == ["red", "pen"]
    for invalid in ({**spent_penance, "execution_id": "previous-skill"}, {**spent_penance, "change_id": "red"}):
        assert not _applicable(_project(dictionary, red, "attack_hit", coin_index=3,
                                       red_eyes_spent=spent_red, penitence_spent=invalid, **scope))
    [shield] = _applicable(_project(dictionary, penance, "turn_start", penitence_value=11, max_hp=215))
    assert shield["amount"] == Fraction(473, 20)


def test_cumulative_debits_ignore_other_pools_and_require_source_passive(dictionary):
    key = "status:BulletPropellantAlly"
    state = {"tiantui_grant_from_source_passive": True, "cumulative_tigermark_debits": {
        key: {"spent": 4}, "status:BulletPropellantSpecialAlly": {"spent": 4}, "status:Charge": {"spent": 40},
    }}
    [result] = _applicable(_project(dictionary, key, "passive_grant_check", **state))
    assert result["output_id"] == "status:HugeIrritationAlly"
    assert not _applicable(_project(dictionary, key, "passive_grant_check",
                                   **{**state, "cumulative_tigermark_debits": {"status:Charge": {"spent": 40}}}))
    assert None in _project(dictionary, key, "passive_grant_check", tiantui_grant_from_source_passive=True)


def test_zone_pool_credits_resolved_bleed_and_honors_kindred_priority(dictionary):
    key = "status:BloodDinner"
    [credit] = _applicable(_project(dictionary, key, "status_damage_resolved", resolved_status_damage=12,
                                    damage_source_status_id="status:Laceration", pool_damage_event_already_credited=False))
    assert (credit["amount"], credit["maximum"], credit["period"]) == (12, 999, "zone")
    assert not _applicable(_project(dictionary, key, "status_damage_resolved", resolved_status_damage=12,
                                   damage_source_status_id="status:Combustion", pool_damage_event_already_credited=False))
    assert not _applicable(_project(dictionary, key, "status_damage_resolved", resolved_status_damage=12,
                                   damage_source_status_id="status:Laceration", pool_damage_event_already_credited=True))
    assert not _applicable(_project(dictionary, key, "resource_spend_check", eligible_higher_kindred_still_awaits_spend=True))
    [reset] = _applicable(_project(dictionary, key, "zone_change"))
    assert reset["action"] == "reset_value" and reset["amount"] is None


def test_echo_projects_probability_without_claiming_a_confirmed_gain(dictionary):
    key = "status:EchoOfMansion"
    receipt = _receipt("status:Sinking", 2, unit="count", action="gain", origin="skill")
    [result] = _applicable(_project(dictionary, key, "resource_gain_resolved", sinking_gain=receipt, bearer_id="bearer"))
    assert result["action"] == "chance_to_grant_status" and result["probability_percent"] == 50
    assert not _applicable(_project(dictionary, key, "resource_gain_resolved",
                                   sinking_gain={**receipt, "origin": "status"}, bearer_id="bearer"))


def test_shared_poise_and_application_projections_preserve_axes_and_scope(dictionary):
    key = "status:FellBulletPersonality"
    [gain] = _applicable(_project(dictionary, key, "on_kill", source_activations_in_period=1))
    assert [(row["unit"], row["amount"]) for row in gain["operations"]] == [("potency", 3), ("count", 2)]
    assert not _applicable(_project(dictionary, key, "on_kill", source_activations_in_period=2))
    [delayed] = [result for result in _applicable(_project(dictionary, "status:SnakeStance", "turn_end")) if "operations" in result]
    assert [row["at"] for row in delayed["operations"]] == ["next_turn", "next_turn"]

    facts = {"from_bearer_base_skill": True, "applied_status_id": "status:Combustion", "applied_status_axis": "count",
             "hit_target_id": "target", "application_recipient_id": "target"}
    for identifier in ("status:Firstlight", "status:ObsessionAndGreedRodion"):
        [burn] = _applicable(_project(dictionary, identifier, "status_application", **facts))
        assert (burn["mechanic_id"], burn["unit"], burn["amount"]) == ("status:Combustion", "count", 1)
        changed = {**facts, "application_recipient_id": "other"}
        assert not _applicable(_project(dictionary, identifier, "status_application", **changed))


def test_ryoshu_resource_rules_are_linked_to_pinned_team_components():
    slug = "lobotomy-ego-red-eyes-and-penitence-ryoshu"
    active = tuple(slug if name == "lcb-sinner-ryoshu" else name for name in analysis.PILOT_ACTIVE)
    report = analysis.analyze_team(active, analysis.PILOT_SUPPORT, [], include_catalog_effects=True)["catalog_status_evidence"]
    keys = {"status:RedEyeFirst", "status:PenanceFirst"}
    evidence = [row for row in report["effects"] if row["effect"]["source_component_key"].startswith(slug)]
    assert keys <= {key for row in evidence for key in row["component_rule_definition_ids"]}
    assert any(rule["action"] == "replace_skill" for rule in report["mechanic_definitions"]["status:RedEyeFirst"]["rules"])


def test_uncovered_assessment_reconciles_the_registry_without_changing_readiness(dictionary):
    records = list(dictionary.records.values())
    report = staging._uncovered_clause_assessment(records)
    assert report["total"] == sum(len(row["definition_profile"]["uncovered_clauses"]) for row in records)
    assert report["total"] == sum(sum(row.values()) for row in report["matrix"].values())
    assert report["method"] == "provisional_clause_triage"


def test_full_reload_keeps_owned_ammo_and_its_capacity_separate(dictionary):
    key = "status:FullReload"
    ammo, charge = "status:Bullet", "status:Charge"
    stocks = {ammo: {"round": 2, "capacity": 7}, charge: {"count": 14, "capacity": 20}}
    [result] = _applicable(_project(dictionary, key, "reload", owned_ammo_ids=[ammo, ammo], ammo_stocks=stocks))
    assert result["reload"]["changes"] == [{"resource_id": ammo, "unit": "round", "stock_before": 2, "reset_to": 0,
                                            "refill_amount": 7, "stock_after": 7, "net_change": 5}]
    assert None in _project(dictionary, key, "reload", owned_ammo_ids=[ammo], ammo_stocks={ammo: {"round": 2}})
    assert None in _project(dictionary, key, "reload", owned_ammo_ids=[charge], ammo_stocks=stocks)
    ash = "status:BulletHole"
    assert None in _project(dictionary, key, "reload", owned_ammo_ids=[ash], ammo_stocks={ash: {"round": 1}})


def test_germination_refills_its_two_pools_and_field_test_only_tops_up_base(dictionary):
    key, base, buckshot = "status:MeursaultSporeBulletReloading", "status:MeursaultSporeBulletLong", "status:MeursaultSporeBulletShort"
    stocks = {base: {"stack": 2}, buckshot: {"stack": 3}}
    [result] = _applicable(_project(dictionary, key, "reload", ammo_stocks=stocks))
    reload = result["reload"]
    assert reload["sp_cost"] == 5
    assert [(row["stock_before"], row["stock_after"]) for row in reload["changes"]] == [(2, 10), (3, 6)]
    assert None in _project(dictionary, key, "reload", ammo_stocks={base: {"stack": 2}})
    source = "lobotomy-ego-hornet-alteration-meursault:skills:2"
    [partial] = _applicable(_project(dictionary, key, "before_use", resolved_source_component_key=source, ammo_stocks=stocks))
    [change] = partial["reload"]["changes"]
    assert (partial["reload"]["sp_cost"], change["reset_to"], change["stock_after"]) == (6, None, 5)
    assert not _applicable(_project(dictionary, key, "before_use", resolved_source_component_key=source, ammo_stocks={base: {"stack": 4}}))
    assert None in _project(dictionary, key, "before_use", resolved_source_component_key=source, ammo_stocks={base: {"stack": None}})
    empty_buckshot = {base: {"stack": 2}, buckshot: {"stack": 0}}
    [request] = _applicable(_project(dictionary, key, "before_coin_use", coin_spend_resource_id=buckshot, ammo_stocks=empty_buckshot))
    assert [(part["mechanic_id"], part["amount"]) for part in request["operations"]] == [("combat:sp", 2), (base, 2)]
    assert not _applicable(_project(dictionary, key, "before_coin_use", coin_spend_resource_id=buckshot, ammo_stocks=stocks))
    facts = {"coin_spend_resource_id": buckshot, "coin_index": 2, "skill_execution_id": "skill-1", "bearer_id": "bearer",
             "spore_conversion_sp_cost_resolved": True}
    spent = _receipt(base, 2, unit="stack", execution_id="skill-1", coin_index=2, origin="spore_buckshot_conversion")
    [converted] = _applicable(_project(dictionary, key, "resource_consumption_resolved", **facts, spore_base_conversion_spent=spent))
    assert (converted["mechanic_id"], converted["amount"]) == (buckshot, 1)
    assert not _applicable(_project(dictionary, key, "resource_consumption_resolved", **facts, spore_base_conversion_spent={**spent, "coin_index": 3}))


def test_reloading_lament_preserves_two_axes_and_uncertain_distribution(dictionary):
    key = "status:ReloadLament"
    stocks = {"status:BulletLament": {"potency": 6, "count": 3}}
    [reload] = _applicable(_project(dictionary, key, "reload", ammo_stocks=stocks, sp_for_reload_distribution=-1))
    assert reload["reload"]["sp_cost"] == 10 and reload["reload"]["shared_capacity"] == 20
    assert reload["reload"]["raw_probability_percent"] == {"potency": 70, "count": 30}
    assert reload["reload"]["range_each"] == [1, 19]
    assert all(row["stock_after"] is None for row in reload["reload"]["changes"])
    [resolved] = _applicable(_project(dictionary, key, "reload", ammo_stocks=stocks, resolved_reload_split={"potency": 7, "count": 13}))
    assert [row["stock_after"] for row in resolved["reload"]["changes"]] == [7, 13]
    assert None in _project(dictionary, key, "reload", ammo_stocks=stocks, resolved_reload_split={"potency": 0, "count": 20})


@pytest.mark.parametrize(("key", "identity", "skill"), [
    ("status:HeishouSupportProtect", "the-lord-of-hongyuan-hong-lu", "Lordsguard"),
    ("status:BuffetFriendShield", "haute-couture-the-crimson-god-of-le-rouge-sinclair", "La Garde"),
])
def test_unique_assist_defense_ranks_allies_and_redirects_after_its_own_receipt(dictionary, key, identity, skill):
    protected = _field_unit("protected", assist_defense_stacks=4, assist_defense_eligible=True)
    weaker = _field_unit("weaker", assist_defense_stacks=1, assist_defense_eligible=True)
    defender = _field_unit("bearer", assist_defense_stacks=2, assist_defense_eligible=True)
    state = {"protected_unit_id": "protected", "protected_identity_slug": identity, "enemy_unopposed_attack": True,
             "attack_already_redirected": False, "bearer_id": "bearer"}
    [selected] = _applicable(_project(dictionary, key, "before_unopposed_attack", **state, recipient_pool=[protected, weaker, defender]))
    assert selected["recipient_selection"]["selected_ids"] == ["bearer"]
    [tie] = _applicable(_project(dictionary, key, "before_unopposed_attack", **state,
                                 recipient_pool=[defender, {**weaker, "assist_defense_stacks": 2}]))
    assert tie["recipient_selection"]["selected_ids"] == []
    phase = {**state, "selected_defender_id": "bearer", "selected_assist_variant": key, "incoming_attack_id": "attack-1"}
    assert not _applicable(_project(dictionary, key, "assist_defense_selected", **phase, stack=0))
    assert None in _project(dictionary, key, "assist_defense_selected", **phase)
    [request] = _applicable(_project(dictionary, key, "assist_defense_selected", **phase, stack=1))
    assert request["amount"] == 1 and request["mechanic_id"] == key
    receipt = _receipt(key, 1, unit="stack", execution_id="attack-1")
    [reaction] = _applicable(_project(dictionary, key, "assist_defense_spend_resolved", **phase, assist_defense_spend=receipt))
    assert [step["action"] for step in reaction["operations"]] == ["redirect_attack", "copy_and_use_skill"]
    assert reaction["operations"][1]["copied_skill"] == skill
    for wrong in ({**receipt, "resource_id": "status:SupportProtect"}, {**receipt, "execution_id": "previous-attack"}, {**receipt, "amount": 2}):
        assert not _applicable(_project(dictionary, key, "assist_defense_spend_resolved", **phase, assist_defense_spend=wrong))
    assert not _applicable(_project(dictionary, key, "assist_defense_spend_resolved", **{**phase, "attack_already_redirected": True},
                                   assist_defense_spend=receipt))


def test_wound_transition_grants_destination_base_stack_and_burst_is_limited(dictionary):
    source, target = "status:HurtNightStiletto", "status:CriHurtNightStiletto"
    [transition] = [result for result in _applicable(_project(dictionary, source, "turn_end", stack=2)) if result["action"] == "convert_status"]
    assert (transition["output_id"], transition["amount"], transition["at"]) == (target, 3, "next_turn")
    assert all(result["action"] != "convert_status" for result in _applicable(_project(dictionary, source, "turn_end", stack=1)))
    [addition] = _applicable(_project(dictionary, target, "tremor_burst_received", wound_burst_activations_this_turn=1))
    assert (addition["mechanic_id"], addition["unit"], addition["amount"]) == ("status:Laceration", "count", 1)
    assert not _applicable(_project(dictionary, target, "tremor_burst_received", wound_burst_activations_this_turn=2))


def test_lodged_arrow_and_self_charge_use_canonical_recipient_and_actual_loss(dictionary):
    arrow, stock = "status:ArrowInTheEyeFau", "status:ArrowShiFau"
    pool = [_field_unit("wrong", identity_slug="lcb-sinner-faust"), _field_unit("faust", identity_slug="shi-east-section-3-faust")]
    [returned] = _applicable(_project(dictionary, arrow, "expiry", expiry_reason="retreat", stack=3, recipient_pool=pool))
    assert (returned["mechanic_id"], returned["amount"], returned["unit"]) == (stock, 3, "arrow")
    assert returned["recipient_selection"]["selected_ids"] == ["faust"]
    key = "status:SelfChargeAlly"
    receipt = _receipt(key, 2, unit="stack", action="decrease")
    [charge] = _applicable(_project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", self_charge_stack_loss=receipt))
    assert (charge["mechanic_id"], charge["unit"], charge["amount"]) == ("status:Charge", "count", 2)
    assert not _applicable(_project(dictionary, key, "resource_loss_resolved", bearer_id="bearer", self_charge_stack_loss=receipt,
                                   handled_resource_change_ids_for_projection=["change"]))


def test_sanctum_of_conservation_uses_own_hp_and_only_one_damage_branch(dictionary):
    key = "status:OathFieldDonQuixote"
    [shield] = _applicable(_project(dictionary, key, "on_use", skill_user_is_allied_identity=True, skill_user_max_hp=205,
                                   preservation_potency_on_don_quixote=8, allied_skill_user_received_oath_shield_this_turn=False))
    assert shield["amount"] == Fraction(41, 2)
    charge = _receipt("status:Charge", 2, unit="count", owner="attacker", execution_id="skill")
    state = {"target_is_enemy": True, "attacker_id": "attacker", "skill_execution_id": "skill", "attacker_is_allied_identity": True,
             "attacker_factions": ["Le Noir"]}
    [bonus] = _applicable(_project(dictionary, key, "attack_hit", **state, attacking_skill_charge_spent=charge))
    assert bonus["amount"] == 20
    [ordinary] = _applicable(_project(dictionary, key, "attack_hit", **{**state, "attacker_factions": []}, attacking_skill_charge_spent=charge))
    assert ordinary["amount"] == 10
    assert not _applicable(_project(dictionary, key, "attack_hit", **state, attacking_skill_charge_spent={**charge, "unit": "potency"}))


def test_cello_threshold_and_hollow_exception_do_not_double_apply(dictionary):
    cello = "status:StigmaWorkshopCelloCaseOne"
    [ordinary] = _applicable(_project(dictionary, cello, "turn_end", stack=28))
    assert (ordinary["unit"], ordinary["amount"]) == ("potency", 4)
    [maximum] = _applicable(_project(dictionary, cello, "turn_end", stack=30))
    assert [(step["unit"], step["amount"]) for step in maximum["operations"]] == [("potency", 5), ("count", 2)]
    ash = "status:BulletHole"
    assert not _applicable(_project(dictionary, ash, "resource_gain_attempt", is_external_resource_change=True,
                                   source_is_ego_skill=True, source_ego_name="Hollow"))
    [blocked] = _applicable(_project(dictionary, ash, "resource_gain_attempt", is_external_resource_change=True,
                                     source_is_ego_skill=False))
    assert blocked["action"] == "prevent_external_resource_change"


def test_team_catalog_links_mechanic_effects_to_reload_and_assist_components():
    replacements = {"blade-lineage-mentor-meursault": "lobotomy-ego-hornet-alteration-meursault",
                    "lcb-sinner-ryoshu": "lobotomy-ego-solemn-lament-yi-sang", "lcb-sinner-hong-lu": "the-lord-of-hongyuan-hong-lu"}
    active = tuple(replacements.get(slug, slug) for slug in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-ryoshu" if slug == "blade-lineage-salsu-yi-sang" else slug for slug in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [], include_catalog_effects=True)["catalog_status_evidence"]
    expected = {"status:MeursaultSporeBulletReloading": "lobotomy-ego-hornet-alteration-meursault",
                "status:ReloadLament": "lobotomy-ego-solemn-lament-yi-sang", "status:HeishouSupportProtect": "the-lord-of-hongyuan-hong-lu"}
    evidence = [*report["effects"], *report["recipient_selection_evidence"]]
    for key, slug in expected.items():
        assert any(row["effect"]["source_component_key"].startswith(f"{slug}:") and key in row.get("component_rule_definition_ids", [])
                   for row in evidence)
        assert any(rule.get("implementation") for rule in report["mechanic_definitions"][key]["rules"])


def test_bloodfeast_shares_stock_and_tracks_actual_spends_by_owner(dictionary):
    pool = "status:BloodDinner"
    stock = {"resource_id": pool, "amount": 12, "handled_change_ids": [], "spent_total": 0,
             "spent_by_owner": {"first": 0, "second": 0}, "spent_by_team": {"player": 0, "enemy": 0}}
    permission = {"source_component_can_use_pool": True, "eligible_higher_kindred_still_awaits_spend": False}
    request = {"action": "consume", "unit": "value", "mode": "fixed", "requested_amount": 8,
               "owner_id": "first", "owner_team_id": "player", "change_id": "spend-a"}
    assert dictionary.project_stock(pool, stock=stock, instruction=request, facts={}) is None
    delayed = dictionary.project_stock(pool, stock=stock, instruction=request,
                                       facts={**permission, "eligible_higher_kindred_still_awaits_spend": True})
    assert delayed["status"] == "ineligible" and delayed["state"] == stock
    first = dictionary.project_stock(pool, stock=stock, instruction=request, facts=permission)
    assert first["actual_spent"] == 8 and first["state"]["amount"] == 4
    assert dictionary.project_stock(pool, stock=first["state"], instruction=request, facts=permission)["status"] == "duplicate"
    next_request = {**request, "owner_id": "second", "owner_team_id": "enemy", "change_id": "spend-b"}
    short = dictionary.project_stock(pool, stock=first["state"], instruction=next_request, facts=permission)
    assert (short["status"], short["actual_spent"], short["state"]["spent_total"]) == ("insufficient", 0, 8)
    second = dictionary.project_stock(pool, stock=first["state"], instruction={
        **next_request, "mode": "up_to", "max_spend": 8,
    }, facts=permission)
    assert second["actual_spent"] == 4 and second["state"]["spent_total"] == 12
    assert second["state"]["spent_by_owner"] == {"first": 8, "second": 4}
    assert second["state"]["spent_by_team"] == {"player": 8, "enemy": 4}
    topped = {**stock, "spent_by_owner": {"first": 997, "second": 0}}
    capped_personal_display = dictionary.project_stock(pool, stock=topped, instruction=request, facts=permission)
    assert capped_personal_display["state"]["spent_by_owner"]["first"] == 1005
    [display] = _applicable(_project(dictionary, "status:BloodDinner_Accumulation", "counter_query", bearer_spent_in_encounter=1005))
    assert display["amount"] == 999
    assert dictionary.project_stock(pool, stock=second["state"], instruction={
        **next_request, "change_id": "spend-c",
    }, facts=permission)["status"] == "empty"
    assert dictionary.project_stock(pool, stock={**stock, "amount": None}, instruction=request, facts=permission) is None
    assert dictionary.project_stock("status:DinnerField", stock=stock, instruction=request, facts=permission) is None


def test_rose_wedge_uses_one_instance_for_death_or_expiry_and_damages_only_allies(dictionary):
    rose, blood = "status:RoseWedge", "status:BloodDinner"
    stock = {"resource_id": blood, "amount": 980, "handled_change_ids": []}
    units = [{"unit_id": unit, "relation": relation, "battle_role": role} for unit, relation, role in (
        ("bearer", "ally", "active"), ("other", "ally", "active"), ("enemy", "enemy", "active"), ("bench", "ally", "support"),
    )]
    facts = {"potency": 3, "bearer_id": "bearer", "rose_wedge_instance_id": "wedge-1",
             "recipient_pool": units, "shared_stocks": {blood: stock}}
    [resolved] = _applicable(_project(dictionary, rose, "expiry", **facts))
    projection = resolved["stock_projection"]
    assert (resolved["amount"], projection["receipt"]["amount"], projection["state"]["amount"]) == (30, 19, 999)
    [damage] = resolved["operations"]
    assert (damage["affinity"], damage["amount"], damage["recipient_selection"]["selected_ids"]) == ("lust", 6, ["other"])
    assert not _applicable(_project(dictionary, rose, "bearer_defeated", **{
        **facts, "shared_stocks": {blood: projection["state"]},
    }))
    [zero_potency] = _applicable(_project(dictionary, rose, "bearer_defeated", **{**facts, "potency": 0}))
    assert zero_potency["operations"][0]["amount"] == 1


def test_buffet_credits_actual_healing_with_per_event_and_stock_caps(dictionary):
    key = "status:DinnerField"
    stock = {"resource_id": key, "amount": 996, "handled_change_ids": []}
    facts = {"healing_recipient_on_field": True, "ego_gift_healing": False, "actual_hp_healed": 31,
             "healing_event_id": "heal-1", "shared_stocks": {key: stock}}
    [gain] = _applicable(_project(dictionary, key, "hp_healing_resolved", **facts))
    assert gain["amount"] == 4 and gain["stock_projection"]["receipt"]["amount"] == 3
    assert not _applicable(_project(dictionary, key, "hp_healing_resolved", **{**facts, "ego_gift_healing": True}))
    [large] = _applicable(_project(dictionary, key, "hp_healing_resolved", **{**facts, "actual_hp_healed": 1500}))
    assert large["amount"] == 100


def test_desperate_hunger_activates_for_zero_hp_cost_at_one_hp(dictionary):
    key = "status:BuffetThirst"
    facts = {"charge_count": 0, "buffet_value": 0, "max_hp": 329, "current_hp": 1, "charge_count_capacity": 20,
             "is_base_attack_skill": True, "coin_target_is_enemy": True, "desperate_hunger_already_processed_for_coin": False,
             "bearer_id": "sinclair",
             "skill_execution_id": "execution", "coin_index": 1, "hp_activation_change_id": "hp-1"}
    [hp] = _applicable(_project(dictionary, key, "coin_start", **facts))
    assert (hp["requested_hp"], hp["amount"], hp["hp_after"], hp["prevents_stagger"]) == (3, 0, 1, True)
    [bonus] = _applicable(_project(dictionary, key, "attack_hit", **facts, skill_applies_bleed_or_unique_bleed=True,
                                 desperate_hunger_hp_activation=hp["activation_receipt"]))
    assert bonus["amount"] == 10
    [refill] = _applicable(_project(dictionary, key, "coin_start", **{**facts, "buffet_value": 1}))
    assert (refill["mechanic_id"], refill["amount"]) == ("status:DinnerField", 1)
    paid = _receipt("status:DinnerField", 1, owner="sinclair", execution_id="execution", coin_index=1, origin="desperate_hunger")
    [charge] = _applicable(_project(dictionary, key, "resource_consumption_resolved", **facts, desperate_hunger_buffet_spent=paid))
    assert (charge["mechanic_id"], charge["amount"]) == ("status:Charge", 1)
    assert not _applicable(_project(dictionary, key, "coin_start", **{**facts, "buffet_value": None}))


def test_festival_fever_and_magical_response_require_matching_skill_actions(dictionary):
    key = "status:FestivalFeverRodion"
    facts = {"stack": 4, "target_has_bleed": True}
    assert not _applicable(_project(dictionary, key, "attack_hit", **facts))
    [basic] = _applicable(_project(dictionary, key, "attack_hit", **facts, skill_mechanic_actions=[]))
    assert basic["amount"] == 6
    [boosted] = _applicable(_project(dictionary, key, "attack_hit", **facts, skill_mechanic_actions=[
        {"mechanic_id": "status:BloodDinner", "unit": "value", "action": "consume"},
    ]))
    assert boosted["amount"] == 12
    for unit in ("count", "potency"):
        projected = _applicable(_project(dictionary, "status:MagicalGirlResponse", "skill_roll", is_attack_skill=True,
                                         skill_mechanic_actions=[{"mechanic_id": "status:Charge", "unit": unit, "action": "gain"}]))
        assert [row["amount"] for row in projected] == ([1] if unit == "count" else [])


def test_vibration_spring_verifies_the_actual_cost_of_this_application(dictionary):
    key = "status:VibrationSpring"
    facts = {"applied_status_id": "status:Vibration", "status_application_origin": "coin", "bearer_id": "bearer",
             "application_owner_id": "bearer", "applied_status_axis": "potency", "status_application_id": "application"}
    [request] = _applicable(_project(dictionary, key, "before_status_application", **facts))
    assert request["amount"] == 1
    cost = _receipt(key, 1, unit="count", origin="vibration_spring", execution_id="application")
    [bonus] = _applicable(_project(dictionary, key, "status_application", **facts, spring_tremor_spent=cost))
    assert (bonus["mechanic_id"], bonus["unit"], bonus["amount"]) == ("status:Vibration", "potency", 1)
    assert not _applicable(_project(dictionary, key, "status_application", **facts, spring_tremor_spent={**cost, "amount": 0}))
    assert not _applicable(_project(dictionary, key, "status_application", **facts,
                                   spring_tremor_spent={**cost, "execution_id": "prior-application"}))


def test_bounded_damage_healing_and_reuse_use_supplied_battle_facts(dictionary):
    [speed] = _applicable(_project(dictionary, "status:IrritationAlly", "attack_hit", bearer_speed=12, target_speed=2))
    assert speed["amount"] == 20
    assert not _applicable(_project(dictionary, "status:IrritationAlly", "attack_hit", bearer_speed=4, target_speed=2))
    state = {"count": 10, "sinking_potency": 20, "has_sp": False}
    [butterfly] = [row for row in _applicable(_project(dictionary, "status:SinkingWhite", "hit_received", **state))
                   if row["action"] == "status_damage"]
    assert (butterfly["affinity"], butterfly["amount"]) == ("gloom", 15)
    [heal] = _applicable(_project(dictionary, "status:WornHeartGreg", "on_hit", stack=9, is_base_skill=True,
                                 bearer_current_hp_percent=35, healed_so_far_by_skill=27, resolved_damage_dealt=25))
    assert heal["amount"] == 3
    reuse = {"skill_name": "Critique", "skill_owner_identity": "the-ring-fauvist-docent-rodion"}
    [first] = _applicable(_project(dictionary, "status:TestWaitingMeursault", "coin_reuse", **reuse, source_activations_in_period=0))
    assert first["amount"] == 3
    assert not _applicable(_project(dictionary, "status:TestWaitingMeursault", "coin_reuse", **reuse, source_activations_in_period=1))


def test_shared_resource_projection_surfaces_in_seven_plus_five_catalog_report():
    active = ("haute-couture-the-crimson-god-of-le-rouge-sinclair", "the-princess-of-la-manchaland-rodion",
              "the-manager-of-la-manchaland-don-quixote", "lcb-sinner-meursault", "lcb-sinner-faust",
              "lcb-sinner-hong-lu", "lcb-sinner-gregor")
    support = ("lcb-sinner-yi-sang", "lcb-sinner-ryoshu", "lcb-sinner-ishmael", "lcb-sinner-heathcliff", "lcb-sinner-outis")
    report = analysis.analyze_team(active, support, [{"sinner": "Meursault", "source_slug": "yearning-mircalla-meursault"}],
                                   include_catalog_effects=True)["catalog_status_evidence"]
    rose, blood, buffet = "status:RoseWedge", "status:BloodDinner", "status:DinnerField"
    assert {rose, blood} <= report["mechanic_definitions"].keys()
    [link, *_] = [row for row in report["effects"] if row["mechanic_definition_id"] == rose]
    assert link["effect"]["source_component_key"].startswith("yearning-mircalla-meursault:")
    assert blood in link["related_definition_ids"] and link["effect"]["source_snapshot_sha256"]
    assert {buffet, "status:FestivalFeverRodion", "status:BuffetThirst"} <= report["tag_evidence"]["definitions"].keys()
    resource_rows = [row for component in report["resource_evidence"]["components"] for row in component["effects"]]
    assert any(row["mechanic_definition_id"] == blood and row["effect"]["effect_type"] == "consume" for row in resource_rows)


def test_form_skill_catalog_links_exact_alternatives_and_requires_related_receipts(dictionary):
    don = "lobotomy-ego-in-the-name-of-love-and-hate-don-quixote"
    rodion = "lobotomy-ego-the-sword-sharpened-with-tears-rodion"
    active = tuple(don if slug == "lcb-sinner-ryoshu" else rodion if slug == "lcb-sinner-rodion" else slug
                   for slug in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-ryoshu" if slug == "blade-lineage-salsu-don-quixote" else slug for slug in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [], include_catalog_effects=True)["catalog_status_evidence"]
    effects = report["execution_evidence"]["effects"]
    relations = {row["effect"]["source_component_key"]: row["effect"]["conditions"][0] for row in effects
                 if row["effect"]["effect_id"].startswith("execution-form")}
    assert len(relations) == 6
    relation = relations[f"{don}:skills:2"]
    assert assess_execution(relation, event="base_skill_selection") == "unknown"
    assert assess_execution(relation, event="base_skill_selection", condition_facts={"active_skill_form": "Despair"}) == "blocked"
    assert assess_execution(relation, event="base_skill_selection",
                            condition_facts={"active_skill_form": "Regressive Transformation - Reversed"}) == "eligible"
    key = "status:ThePowerOfLoveAndHate"
    component = relation["replacement_component_key"]
    effects = [effect for row in report["resource_evidence"]["components"] if row["source_component_key"] == component
               for effect in row["effects"]]
    [spend] = [row["effect"]["conditions"][-1] for row in effects if row["effect"]["effect_type"] == "consume"]
    assert spend["mode"] == "unknown" and spend["unit"] == "count" and spend["requested_amount"] is None
    receipt = _receipt(key, 14, unit="count", source_component_key=component, execution_id="action")
    state = {"resolved_source_component_key": component, "active_skill_form": "Regressive Transformation - Reversed",
             "bearer_id": "bearer", "skill_execution_id": "action", "resolved_form_skill_spend": receipt}
    [bonus] = _applicable(_project(dictionary, key, "resource_consumption_resolved", **state))
    assert (bonus["parameter"], bonus["amount"]) == ("clash_power", 2)
    assert not _applicable(_project(dictionary, key, "resource_consumption_resolved", **{
        **state, "resolved_form_skill_spend": {**receipt, "source_component_key": f"{don}:skills:2"},
    }))
    key = "status:BlackTearsAlly"
    component = relations[f"{rodion}:skills:2"]["replacement_component_key"]
    receipt = _receipt(key, 12, unit="stack", source_component_key=component, execution_id="action")
    result = _applicable(_project(dictionary, key, "resource_consumption_resolved", **{
        **state, "resolved_source_component_key": component, "active_skill_form": "Despair", "resolved_form_skill_spend": receipt,
    }))
    assert sorted((row["action"], row["amount"]) for row in result) == [("modify_damage", 36), ("modify_stat", 2)]


def test_dawn_slots_and_blubberbubble_split_preserve_unresolved_choices(dictionary):
    state = {"staggered": True, "forced_stagger": False, "dawn_recoveries_this_encounter": 0, "uptie": 4}
    for key in ("status:DawnGregor", "status:DawnGregorDying"):
        slots = [{"slot_id": "a", "rank": 2}, {"slot_id": "b", "rank": 1}, {"slot_id": "c", "rank": 1}]
        [step] = [row for row in _applicable(_project(dictionary, key, "turn_end", **state, eligible_base_skill_slots=slots))
                  if any(part["action"] == "replace_skill" for part in row.get("operations", []))]
        choice = step["operations"][1]
        assert choice["candidate_slot_ids"] == ["b", "c"] and choice["selected_slot_id"] is None
        [unique] = [row for row in _applicable(_project(dictionary, key, "turn_end", **state, eligible_base_skill_slots=slots[:2]))
                    if any(part["action"] == "replace_skill" for part in row.get("operations", []))]
        assert unique["operations"][1]["selected_slot_id"] == "b"
    bubble = "status:ShieldManagerCryingToad"
    facts = {"blubberbubble_affected_shield": True, "broken_by_damage": True}
    [unknown] = _applicable(_project(dictionary, bubble, "shield_broken", **facts))
    assert unknown["amount"] == 4 and unknown["resolved_split"] is None
    [observed] = _applicable(_project(dictionary, bubble, "shield_broken", **facts, observed_sinking_split={"potency": 3, "count": 1}))
    assert observed["resolved_split"] == {"potency": 3, "count": 1}
    assert None in _project(dictionary, bubble, "shield_broken", **facts, observed_sinking_split={"potency": 4, "count": 1})


def test_flower_burying_wedge_keeps_the_two_skill_scheduling_windows(dictionary):
    key = "status:DragonLance"
    [ordinary] = _applicable(_project(dictionary, key, "hp_loss_check", incoming_damage_is_lethal=True,
                                     lethal_damage_event_at_turn_end=False))
    assert ordinary["operations"][-1]["at"] == "end_of_current_turn"
    assert not _applicable(_project(dictionary, key, "hp_loss_check", incoming_damage_is_lethal=True,
                                   lethal_damage_event_at_turn_end=True))
    [delayed] = _applicable(_project(dictionary, key, "turn_end_hp_loss_resolved",
                                    damage_lowered_hp_to_one_at_turn_end=True, lethal_protection_scheduled_skill=False))
    assert delayed["at"] == "next_turn" and delayed["selector"] == "speed_order"


@pytest.mark.parametrize(("example", "status", "event", "state"), [
    ("liu-assoc-burn-7", "Combustion", "turn_end", {"potency": 7, "count": 2}),
    ("blade-lineage-kurokumo-poise-bleed", "Laceration", "attack_coin_toss", {"potency": 7, "count": 2}),
    ("alteration-shop-rodion-charge-tremor", "Vibration", "tremor_burst_from_skill", {"potency": 7}),
    ("heishou-rupture-chapter10", "Burst", "hit_by_attack", {"potency": 7, "count": 2}),
    ("budget-sinking-tremor", "Sinking", "hit_by_attack", {"potency": 7, "count": 2, "has_sp": True}),
    ("blade-lineage-kurokumo-poise-bleed", "Breath", "critical_hit", {"potency": 7, "count": 2}),
    ("alteration-shop-rodion-charge-tremor", "Charge", "turn_end", {"count": 7}),
])
def test_kt1_archetypes_keep_rules_in_published_seven_plus_five(dictionary, example, status, event, state):
    dataset = staging.read_json(staging.ROOT / staging.BUILD_RUN)
    members = [row for row in dataset["build_members"] if row["build_id"] == f"limbusdeck:{example}"
               and row["source_role"] != "Alternative Identities"]
    slugs = [row["provenance"]["identity_source"]["source_slug"] for row in members]
    sinners = {row["sinner_id"] for row in members}
    all_sinners = "yi_sang faust don_quixote ryoshu meursault hong_lu heathcliff ishmael rodion sinclair outis gregor".split()
    support = [f"lcb-sinner-{sinner.replace('_', '-')}" for sinner in all_sinners if sinner not in sinners]
    assert len(slugs) == 7 and len(support) == 5
    report = analysis.analyze_team(slugs, support, [], include_catalog_effects=True, include_comparison_evidence=True)
    key = f"status:{status}"
    evidence = report["comparison_status_evidence"]
    assert any(row["mechanic_definition_id"] == key for row in evidence["effects"])
    assert evidence["mechanic_definitions"][key]["definition_profile"]["programmatic_support"] == "executable_scope"
    if status == "Breath":
        assert poise_critical_probability(state["potency"]) == Fraction(7, 20)
    else:
        assert _applicable(_project(dictionary, key, event, **state))
