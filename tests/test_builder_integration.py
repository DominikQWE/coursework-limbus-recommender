import json

from fastapi.testclient import TestClient
import pytest

from api.main import app
from src.recommender import team_mechanical_analysis as analysis


client = TestClient(app)
MEURSAULT = "blade_lineage_mentor_meursault"
DIECI = "dieci_assoc_south_section_4_director_meursault"
DON = "the_manager_of_la_manchaland_don_quixote"
RODION = "liu_assoc_south_section_4_director_rodion"


def _build(**payload):
    response = client.post("/builder/build", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="module")
def example():
    return _build(example=True, owned_resources={"Pride": 4})


def _assert_roster(team):
    active, support = team["roster"]["active"], team["roster"]["support"]
    assert (len(active), len(support)) == (7, 5)
    assert len({row["sinner"] for row in active + support}) == 12
    assert team["structure"]["distinct_sinners"] == 12
    return active, support


def test_builder_html_and_legacy_endpoints():
    page = client.get("/builder")
    assert page.status_code == 200 and "text/html" in page.headers["content-type"]
    assert "/builder/build" in page.text and "/builder/compare" in page.text
    assert DON in {row["id_code"] for row in client.get("/identities").json()["identities"]}
    legacy = client.get("/optimize", params={"team_size": 1, "fixed_identity_ids": DON})
    assert legacy.status_code == 200
    assert "score" in legacy.json()["recommendations"][0]


def test_generated_roster_preserves_fixed_identity_without_ego():
    team = _build(profile_id="bleed", fixed_identity_ids=[DON, RODION])
    active, support = _assert_roster(team)
    assert {row["id_code"] for row in active if row["fixed"]} == {DON, RODION}
    assert all(row["source_slug"].startswith("lcb-sinner-") for row in support)
    assert team["ego"]["equipment"]["assignments"] == []
    assert team["sin"]["current_shared_stock"] is None
    burning_passion = next(row for row in team["passives"]["combat"] if row["passive_name"] == "Burning Passion")
    assert burning_passion["candidate_requirement"]["activation_type"] == "res"
    assert burning_passion["absolute_resonance_mention"] == {
        "source_text": "A-Reson.", "status": "candidate", "activation_status": "unknown",
    }


def test_example_distinguishes_evidence_from_activation(example):
    _assert_roster(example)
    assert len(example["ego"]["resource_coverage"]) == 3
    assert example["statuses"]["verified"] == []
    candidate = example["statuses"]["candidate"][0]
    assert candidate["provenance"]["support_effect"]["source_component_key"]
    assert candidate["actual_trigger"] == "unknown"
    assert example["statuses"]["unknown"]
    pride = next(row for row in example["sin"]["affinities"] if row["sin"] == "pride")
    assert pride["verified_copies_observed"] > 0
    assert pride["verified_copies_total"] is None
    assert example["passives"]["provided_owned_stock"] == {"Pride": 4}
    combat = {row["passive_name"]: row for row in example["passives"]["combat"]}
    assert combat["Sanguine Plum Blossoms"]["resource_activation"]["status"] == "active"
    assert combat["Sanguine Plum Blossoms"]["actual_trigger"] == "unknown"
    assert combat["Swordplay of the Homeland"]["resource_activation"]["status"] == "potential"
    assert combat["In Memoriam"]["resource_activation"]["status"] == "unknown"


@pytest.mark.parametrize("profile", ["poise", "bleed", "burn"])
def test_passives_belong_to_exact_deployed_identities(profile):
    team = _build(profile_id=profile, example=profile == "poise", mechanical_support=profile != "poise")
    active, support = _assert_roster(team)
    for passive_role, roster_role, roster in [("combat", "active", active), ("support", "support", support)]:
        owners = {member["source_slug"]: member for member in roster}
        passives = team["passives"][passive_role]
        assert {passive["source_slug"] for passive in passives} == owners.keys()
        component_keys = [passive["source_component_key"] for passive in passives if passive["source_component_key"]]
        assert len(component_keys) == len(set(component_keys))
        for passive in passives:
            owner = owners[passive["source_slug"]]
            assert passive["identity_id"] == owner["id_code"]
            assert passive["identity_name"] == owner["name"]
            assert passive["role"] == roster_role
            assert passive["source_url"] == owner["source_url"]
            assert passive["actual_trigger"] == "unknown"
    for row in team["catalog_status_evidence"]["effects"]:
        effect = row["effect"]
        if effect["source_entity_type"] == "identity_passive":
            gate = next(condition for condition in effect["conditions"]
                        if condition["condition_type"] == "identity_passive_active")
            assert gate["passive_role"] == ("combat" if row["identity"]["role"] == "active" else "support")
        elif row["identity"]["role"] == "support":
            pytest.fail(f"Support Identity supplied an equipped effect: {effect['effect_id']}")
    if profile == "poise":
        mentor = [row for row in team["passives"]["combat"] if row["identity_id"] == MEURSAULT]
        assert {row["passive_name"] for row in mentor} >= {"In Memoriam", "Swordplay of the Homeland"}


def test_missing_ego_staging_does_not_prevent_roster_analysis(monkeypatch, tmp_path):
    monkeypatch.setattr(analysis, "EGO_EVIDENCE", tmp_path / "missing.json")
    team = _build(example=True)
    _assert_roster(team)
    assert team["ego"]["resource_coverage"] == []
    assert team["structure"]["ego_equipment_status"] == "unknown"
    unavailable = team["ego"]["unavailable_selections"]
    assert len(unavailable) == len(analysis.PILOT_EGO)
    assert {item["status"] for item in unavailable} == {"unknown"}
    assert len(team["sin"]["affinities"]) == 7


def test_example_accepts_explicit_empty_ego_loadout():
    team = _build(example=True, ego_selections=[])
    _assert_roster(team)
    assert team["ego"]["requested_selections"] == []
    assert team["ego"]["resource_coverage"] == []


def _replacement_payload(example):
    return {
        "active_identity_ids": [row["id_code"] for row in example["roster"]["active"]],
        "support_identity_ids": [row["id_code"] for row in example["roster"]["support"]],
        "ego_selections": example["ego"]["requested_selections"],
        "outgoing_identity_id": MEURSAULT, "incoming_identity_id": DIECI,
    }


def test_comparison_keeps_support_and_explains_evidence_changes(example):
    response = client.post("/builder/compare", json=_replacement_payload(example))
    assert response.status_code == 200, response.text
    comparison = response.json()
    assert comparison["replacement"]["after"]["id_code"] == DIECI
    assert comparison["roster"]["before"]["support"] == comparison["roster"]["after"]["support"]
    skills = comparison["sin"]["substituted_skill_sources"]
    assert skills["before"]["skills"][0]["verified_target"]["copies"] == 3
    assert skills["after"]["skills"][0]["verified_target"]["copies"] is None
    assert comparison["poise"]["potential_links"]["removed"]
    mechanics = comparison["mechanical_comparison"]
    assert mechanics["status"] == "insufficient_evidence" and mechanics["preferred"] is None
    assert mechanics["poise_potential_links"]["lost"] == comparison["poise"]["potential_links"]["removed"]


@pytest.mark.parametrize("change", [
    {"fixed_identity_ids": [MEURSAULT]},
    {"incoming_identity_id": DON},
    {"support_identity_ids": [MEURSAULT] * 5},
])
def test_comparison_rejects_fixed_cross_sinner_and_duplicate_rosters(example, change):
    response = client.post("/builder/compare", json={**_replacement_payload(example), **change})
    assert response.status_code == 400


@pytest.fixture(scope="module")
def controls():
    response = client.get("/builder/controls")
    assert response.status_code == 200, response.text
    return response.json()["controls"]


def test_live_control_order_and_primary_members_are_mapped(controls):
    assert [row["position"] for row in controls] == list(range(1, 19))
    assert controls[0]["party_slug"] == "haute-couture-seven-charge"
    assert controls[-1]["party_slug"] == "ring-kurokumo-bleed-crimson-god"
    assert sum(row["catalog_match"]["matched"] for row in controls) == 118
    assert sum(row["catalog_match"]["total"] for row in controls) == 118
    assert controls[1]["roles"]["Alternative Identities"]
    assert controls[1]["source_archetypes"] == ["Bleed", "Charge"]
    assert controls[2]["catalog_match"] == {"matched": 6, "total": 6}


@pytest.fixture(scope="module")
def charge_control(controls):
    active = [member["local_id_code"] for member in controls[0]["roles"]["Deck Members"]]
    return _build(profile_id="charge", fixed_identity_ids=active, mechanical_support=True)


def test_mechanical_build_uses_catalog_and_reports_activation_separately(charge_control):
    active, support = _assert_roster(charge_control)
    assert all(row["fixed"] for row in active)
    assert any(not row["source_slug"].startswith("lcb-sinner-") for row in support)
    assert charge_control["ego"]["resource_coverage"]
    assert charge_control["ego"]["selection_method"] == "catalog_affinity_options"
    evidence = charge_control["support_evidence"]
    assert evidence["status_dictionary"]["count"] == 437
    assert {"Blunt", "Pierce", "Slash"} <= evidence["active_coverage"]["attack_slots"].keys()
    links = [link for row in evidence["support"] for link in row["support_links"]]
    assert any(link["mechanic"] in {"Charge", "Tremor", "Bleed", "Burn", "Rupture", "Sinking"} for link in links)
    assert any(link["category"] == "universal" for link in links)
    assert all(link["applied_bonus"] is None and link["activation"] == "unknown" for link in links)


@pytest.mark.parametrize("count", [1, 2])
def test_analytical_reserve_compares_coverage_after_losses(charge_control, count):
    active, support = ([row["id_code"] for row in charge_control["roster"][role]] for role in ("active", "support"))
    response = client.post("/builder/reserve", json={
        "active_identity_ids": active, "support_identity_ids": support,
        "outgoing_identity_ids": active[:count], "incoming_identity_ids": support[:count],
    })
    assert response.status_code == 200, response.text
    scenario = response.json()
    assert scenario["mode"] == "analytical_after_loss"
    assert [row["id_code"] for row in scenario["fielded"]] == support[:count]
    assert sum(scenario["before"]["attack_slots"].values()) == 21
    assert sum(scenario["after"]["attack_slots"].values()) <= 21
    assert set(scenario["retained_status_sources"]) <= set(scenario["after"]["status_sources"])


def test_support_comparison_exposes_candidate_and_lcb_evidence(charge_control):
    item = next(row for row in charge_control["support_evidence"]["support"]
                if row["identity"]["id_code"] != row["baseline"]["id_code"])
    response = client.post("/builder/support-comparison", json={
        "active_identity_ids": [row["id_code"] for row in charge_control["roster"]["active"]],
        "support_identity_ids": [row["id_code"] for row in charge_control["roster"]["support"]],
        "outgoing_identity_id": item["identity"]["id_code"], "incoming_identity_id": item["baseline"]["id_code"],
    })
    assert response.status_code == 200, response.text
    assert response.json()["after"]["identity"] == item["baseline"]
    assert "unknown_skill_slots" in response.json()["after"]["reserve"]


@pytest.fixture(scope="module")
def published_members():
    dataset = analysis.ROOT / "data/interim/build_examples/run_d3067f6bf86791b6/dataset.json"
    return json.loads(dataset.read_bytes())["build_members"]


@pytest.mark.parametrize(("profile", "build", "identity_id", "effect_id", "partner_id", "unit"), [
    ("charge", "charge-rupture-7-season", "lce_ego_dimension_shredder_yi_sang",
     "scaling-status-4e79a24cf3a93bf5bed7", "lce_ego_dimension_shredder_yi_sang", "count"),
    ("tremor", "alteration-shop-rodion-charge-tremor", "haute_couture_alteration_shop_rodion",
     "scaling-status-c2c0d6c5fdd18ba9ee1e", "haute_couture_le_noir_footwear_hall_ryoshu", "potency"),
    ("sinking", "classic-sinking-no-key", "wild_hunt_heathcliff",
     "scaling-status-7b47761df9a4349256e8", "lobotomy_e_g_o_solemn_lament_yi_sang", "count"),
])
def test_build_exposes_published_roster_mechanical_dependencies(
    published_members, profile, build, identity_id, effect_id, partner_id, unit,
):
    fixed = [row["identity_id"] for row in published_members
             if row["build_id"] == f"limbusdeck:{build}" and row["source_role"] == "Deck Members"]
    assert len(fixed) == 7
    team = _build(profile_id=profile, fixed_identity_ids=fixed, mechanical_support=profile == "sinking")
    active, _ = _assert_roster(team)
    assert {row["id_code"] for row in active} == set(fixed)
    [row] = [row for row in team["catalog_status_evidence"]["effects"] if row["effect"]["effect_id"] == effect_id]
    assert row["identity"]["id_code"] == identity_id
    effect, interaction = row["effect"], row["interaction"]
    assert effect["trigger"] == "on_use" and effect["source_snapshot_sha256"]
    assert not effect["mechanics_verified"] and not effect["target_standard_verified"]
    assert interaction["status"] == "candidate" and interaction["activation"] == "unknown"
    [dependency] = interaction["scaling_operands"]
    assert dependency["operand"]["unit"] == unit
    assert any(partner["identity_id"] == partner_id for partner in dependency["partners"])
    if profile == "charge":
        assert dependency["operand"]["measurement"] == "actual_spent"
        assert dependency["spend_action"]["mode"] == "all"
        assert dependency["operand"]["actual_spent"] is None
        assert all(partner["identity_id"] == identity_id or partner["contribution"] == "replenishes_ally_stock"
                   for partner in dependency["partners"])
    else:
        assert dependency["requires_same_target"]
        assert dependency["operand"]["recipient"] == "target"
    if profile == "sinking":
        links = [link for link in team["support_evidence"]["links"]
                 if link["complement"]["effect_id"] == "candidate-26d9e1000a9b5d11ca12"]
        assert any(link["source"]["effect_id"] == "candidate-184e900414d2eeff18e6" for link in links)
        assert all(link["source"]["potency_delta"] and link["source"]["count_delta"] is None
                   and link["requires_same_enemy"] and link["activation"] == "unknown" for link in links)
        assert links[0]["complement"]["conditions"] == [
            {"condition_type": "target_status_at_least", "mechanic": "Sinking", "amount": 6, "unit": "potency"},
        ]


def test_mechanical_options_choose_support_and_ego_after_active_search():
    baseline = _build(profile_id="charge")
    mechanical = _build(profile_id="charge", mechanical_support=True)
    active, support = _assert_roster(mechanical)
    assert active == baseline["roster"]["active"]
    assert support != baseline["roster"]["support"]
    assert mechanical["structure"]["ego_equipment_status"] == "valid"
    assert any(slot["selected"] and slot["selection_reason"] == "matched_team_mechanics"
               for slot in mechanical["ego"]["slot_recommendations"])


def test_build_exposes_spending_evidence_only_for_equipped_ego():
    selection = {"sinner": "Meursault", "source_slug": "electric-screaming-meursault"}
    equipped = _build(example=True, ego_selections=[selection])
    unequipped = _build(example=True, ego_selections=[])
    assert equipped["structure"]["ego_equipment_status"] == "valid"
    assert equipped["roster"] == unequipped["roster"]
    effect_id = "scaling-status-b0e0e5ee959d5fbeafe7"
    [row] = [row for row in equipped["catalog_status_evidence"]["effects"] if row["effect"]["effect_id"] == effect_id]
    assert row["identity"]["id_code"] == MEURSAULT
    assert row["effect"]["source_component_key"] == "electric-screaming-meursault:corrosion:0"
    assert row["effect"]["trigger"] == "before_attack" and not row["effect"]["mechanics_verified"]
    conditions = {condition["condition_type"]: condition for condition in row["effect"]["conditions"]}
    assert conditions["resource_stock_requirement"]["minimum"] == 10
    assert conditions["resource_spend"]["max_spend"] == 20
    assert row["interaction"]["activation"] == "unknown"
    assert all(row["effect"]["effect_id"] != effect_id for row in unequipped["catalog_status_evidence"]["effects"])


@pytest.mark.parametrize(("profile", "build", "outgoing", "incoming", "lost_effect"), [
    ("charge", "charge-rupture-7-season", "lce_ego_dimension_shredder_yi_sang",
     "w_corp_l3_cleanup_agent_yi_sang", "scaling-status-4e79a24cf3a93bf5bed7"),
    ("tremor", "alteration-shop-rodion-charge-tremor", "haute_couture_alteration_shop_rodion",
     "t_corp_class_2_collection_staff_rodion", "scaling-status-c2c0d6c5fdd18ba9ee1e"),
    ("sinking", "classic-sinking-no-key", "wild_hunt_heathcliff",
     "heishou_pack_you_branch_adept_heathcliff", "scaling-status-7b47761df9a4349256e8"),
])
def test_compare_reports_published_core_tradeoffs(published_members, profile, build, outgoing, incoming, lost_effect):
    fixed = [row["identity_id"] for row in published_members
             if row["build_id"] == f"limbusdeck:{build}" and row["source_role"] == "Deck Members"]
    active, support = _assert_roster(_build(profile_id=profile, fixed_identity_ids=fixed))
    support_ids = [row["id_code"] for row in support]
    ego = []
    if profile == "sinking":
        support_ids[support_ids.index("lcb_sinner_meursault")] = MEURSAULT
        ego = [{"sinner": "Faust", "source_slug": "representation-emitter-faust"}]
    response = client.post("/builder/compare", json={
        "active_identity_ids": [row["id_code"] for row in active], "support_identity_ids": support_ids,
        "fixed_identity_ids": [identity_id for identity_id in fixed if identity_id != outgoing],
        "outgoing_identity_id": outgoing, "incoming_identity_id": incoming, "owned_resources": {"Pride": 4},
        "ego_selections": ego,
    })
    assert response.status_code == 200, response.text
    comparison = response.json()["mechanical_comparison"]
    assert comparison["structural_compatibility"] == {"first": "valid", "second": "valid"}
    assert comparison["preferred"] is None and comparison["status"] == "insufficient_evidence"
    assert comparison["reasons"] == ["no_distinct_verified_dependency"]
    assert any(row["identity_id"] == incoming for row in comparison["gained"])
    links = [row for row in comparison["lost"] if row["effect_id"] == lost_effect and "supplier" in row]
    assert links and all(row["status"] == "candidate" and row["activation"] == "unknown" for row in links)
    if profile == "charge":
        assert all(row["operand"]["measurement"] == "actual_spent" and row["operand"]["actual_spent"] is None
                   and row["supplier"]["identity_id"] == outgoing and row["supplier"]["recipient"] == "self" for row in links)
    else:
        unit = "potency" if profile == "tremor" else "count"
        assert all(row["operand"]["unit"] == unit and row["supplier"][f"{unit}_delta"] > 0
                   and row["requires_same_target"] and row["supplier"]["recipient"] in {"target", "enemy"} for row in links)
    if profile == "sinking":
        assert any(row["identity_id"] == incoming and row["mechanic"] == "Burn" for row in comparison["gained"])
        for view in comparison["resources"].values():
            passive = next(row for row in view["support_passives"] if row["source_slug"] == "blade-lineage-mentor-meursault")
            assert passive["resource_activation"]["status"] == "inactive" and passive["actual_trigger"] == "unknown"
            assert any(item["resource_activation"]["status"] == "unknown" for item in view["support_passives"])
            [selection] = view["ego"]
            assert selection["equipment_status"] == "valid" and selection["actual_use"] == "unknown"
            assert selection["candidate_cost"] and not selection["verified_threadspin_iv_cost_fields"]


def test_active_mechanics_keeps_real_baseline_without_verified_advantage():
    options = {"profile_id": "charge", "fixed_identity_ids": ["w_corp_l3_cleanup_agent_don_quixote"]}
    baseline = _build(**options)
    mechanical = _build(**options, mechanical_active=True)
    active, _ = _assert_roster(mechanical)
    assert "active_selection" not in baseline
    assert mechanical["roster"] == baseline["roster"]
    assert {row["id_code"] for row in active if row["fixed"]} == set(options["fixed_identity_ids"])
    selection = mechanical.pop("active_selection")
    assert selection["status"] == "insufficient_evidence" and not selection["active_roster_changed"]
    assert selection["reason"] == "no_supported_local_improvement"
    assert selection["comparisons"] and all(row["preferred"] is None for row in selection["comparisons"])
    assert selection["baseline_active_identity_ids"] == selection["selected_active_identity_ids"]
    assert mechanical == baseline


def test_builder_selects_charge_roster_from_the_same_pool_as_baseline():
    options = {"profile_id": "charge", "mechanical_support": True, "mechanical_ego": True}
    baseline = _build(**options, selection_policy="baseline")
    selected = _build(**options, selection_policy="mechanical")
    _assert_roster(baseline)
    _assert_roster(selected)
    assert baseline["structure"]["ego_equipment_status"] == selected["structure"]["ego_equipment_status"] == "valid"
    comparison = selected["mechanical_search"]
    assert comparison["context_sha256"] == baseline["mechanical_search"]["context_sha256"]
    assert comparison["mechanical_index"] == baseline["mechanical_search"]["mechanical_index"] > 0
    assert comparison["selected_index"] == comparison["mechanical_index"]
    assert baseline["mechanical_search"]["selected_index"] == 0
    for report in (baseline, selected):
        model, search = report["team_mechanics"], report["mechanical_search"]
        assert model["schema_version"] == "team_mechanics_v1"
        assert model["component_run"].endswith("/run_catalog_8398cd776ce195a1")
        assert model["component_manifest_sha256"] == search["manifest_sha256"]
        assert model["context_sha256"] == search["context_sha256"]
        assert model["structure"]["distinct_sinners"] == 12
        assert model["equipped_ego_requirements"].keys() == {
            row["ego_id"] for row in report["ego"]["equipment"]["assignments"]
        }
    assert {row["identity_id"] for row in baseline["team_mechanics"]["effects"].values()} != {
        row["identity_id"] for row in selected["team_mechanics"]["effects"].values()
    }
    assert selected["selection_method"] == "mechanical_team_candidate"
    assert {row["id_code"] for row in selected["roster"]["active"]} != {row["id_code"] for row in baseline["roster"]["active"]}
    picked = comparison["comparisons"][comparison["selected_index"]]
    assert picked["origin"] == "typed_active_swap" and not picked["reasons"]
    assert any(link["mechanic_id"] == "status:Charge" and link["activation"] == "unknown"
               and link["supplier"]["source"]["source_snapshot_sha256"] for link in picked["gained"])
    assert [row["source_slug"] for row in selected["roster"]["active"]] == picked["active"]
