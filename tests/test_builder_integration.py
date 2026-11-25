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
