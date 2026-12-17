import gzip
import hashlib
import json

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.team_builder import _catalog_for_builder
from src.mechanics.ego_selection import choose_slot, resource_evidence
from src.mechanics.recommendation_evidence import describe_effect, ego_effects, identity_effects
from src.recommender import team_mechanical_analysis as analysis


client = TestClient(app)


def _identity(key, name):
    return {"source_slug": key, "id_code": key, "name": name}


def _candidate(slug, text, owner, observations, passive=None):
    parsed = {
        "source_slug": slug,
        "source_url": "https://example.test/ego",
        "awakening": {"name": "Example", "description_raw": text},
        "passive": {"name": "Example Passive", "description_raw": passive},
    }
    effects = [describe_effect(row, owner, observations) for row in ego_effects(parsed, {})]
    return {"source_slug": slug, "equipment_status": "valid", "mechanical": {"effects": effects},
            "resources": {"cost_status": "unknown", "payment_status": "unknown"}}


def test_count_preservation_and_potency_multiplier_require_different_sources():
    owner = _identity("owner", "Owner")
    ally = _identity("partner", "Partner")
    snapshots = {
        "owner": {"skills": [{"name": "Potency", "effects_text": "[On Hit] Inflict 2 Bleed"}]},
        "partner": {"skills": [{"name": "Count", "effects_text": "[On Hit] Inflict +2 Bleed Count"},
                               {"name": "Other Potency", "effects_text": "[On Hit] Inflict 5 Bleed"}]},
    }
    sources = identity_effects([owner, ally], snapshots)
    option = _candidate("different-name", "[Combat Start] The main target for this Skill does not lose Bleed Count for this turn.",
                        owner, sources, "This unit's leftmost Skill on the Dashboard inflicts double the Bleed Potency (once per turn)")
    lock, amp = option["mechanical"]["effects"]
    assert lock["effect"]["effect_type"] == "prevent_count_loss"
    assert lock["effect"]["count_delta"] is None
    assert lock["interaction"]["target"] == "main_target"
    assert lock["interaction"]["requires_same_target"]
    assert [row["component_name"] for row in lock["interaction"]["partners"]] == ["Count"]
    assert amp["effect"]["effect_type"] == "amplify_application"
    assert amp["effect"]["other_value"] == 2
    assert [row["component_name"] for row in amp["interaction"]["partners"]] == ["Potency"]
    assert {row["condition_type"] for row in amp["effect"]["conditions"]} == {
        "owner_leftmost_skill_application", "activation_limit", "ego_passive_active",
    }


def test_slot_selection_uses_evidence_independent_of_names_and_input_order():
    owner = _identity("owner", "Owner")
    observations = identity_effects([owner], {"owner": {"skills": [
        {"name": "Burn", "effects_text": "[On Hit] Inflict +2 Burn Count"}
    ]}})
    fire = _candidate("zz-option", "[On Hit] Inflict 3 Burn", owner, observations)
    heal = _candidate("aa-option", "[Attack End] Heal 5 SP for 3 allies", owner, observations)
    assert choose_slot([heal, fire], "burn") == choose_slot([fire, heal], "burn") == ("zz-option", "matched_team_mechanics")
    assert choose_slot([heal, fire], "bleed") == (None, "unresolved_tradeoff")
    assert choose_slot([_candidate("unknown", "Vague text", owner, observations)], "burn") == (None, "insufficient_evidence")


def test_extra_candidate_effect_does_not_win_without_corroboration():
    owner = _identity("owner", "Owner")
    observations = identity_effects([owner], {"owner": {"skills": [
        {"name": "Burn", "effects_text": "[On Hit] Inflict +2 Burn Count"}
    ]}})
    base = _candidate("base", "[On Hit] Inflict 3 Burn", owner, observations)
    broader = _candidate("broader", "[On Hit] Inflict 3 Burn [Attack End] Heal 5 SP for 3 allies", owner, observations)
    assert choose_slot([base, broader], "burn") == (None, "unresolved_tradeoff")
    heal = next(row["effect"] for row in broader["mechanical"]["effects"] if row["effect"]["effect_type"] == "heal")
    heal["mechanics_verified"] = True
    assert choose_slot([base, broader], "burn") == ("broader", "matched_team_mechanics")


def test_utility_is_attributed_and_corrosion_stays_random_when_source_says_so():
    parsed = {
        "source_slug": "utility",
        "awakening": {"description_raw": "[On Use] Gain 2 Protection [Attack End] Heal 5 SP for 3 allies "
                                        "[On Hit] Gain 1 E.G.O Resource [Before Attack] Gain 1 Wrath Power Up"},
        "corrosion": {"description_raw": "[Indiscriminate] Targets Randomly [On Hit] Inflict +2 Burn Count"},
    }
    effects = [row["effect"] for row in ego_effects(parsed, {})]
    assert {row.effect_type for row in effects} >= {"heal", "protect", "resource_change", "modify_power", "apply"}
    [corrosion] = [row for row in effects if row.source_group == "corrosion"]
    assert {"condition_type": "random_target"} in corrosion.conditions


def test_blind_obsession_poise_gains_preserve_units_and_candidate_status():
    snapshot_path = (
        analysis.ROOT / analysis.INTERIM / "limbusdeck_ego_staging"
        / "run_20261121T111321468698Z_n117" / "json" / "blind-obsession-ryoshu.json"
    )
    stored = json.loads(snapshot_path.read_bytes())
    snapshot = {"source_slug": stored["source_slug"], **stored["parsed"]}
    gains = {
        (effect.source_group, effect.trigger): effect
        for row in ego_effects(snapshot, {})
        if (effect := row["effect"]).mechanic == "Poise" and effect.effect_type == "gain"
    }
    potency = gains["awakening", "before_attack"]
    count = gains["corrosion", "on_hit"]

    assert (potency.potency_delta, potency.count_delta) == (4, None)
    assert (count.potency_delta, count.count_delta) == (None, 1)
    assert {"condition_type": "random_target"} in count.conditions
    for effect in (potency, count):
        assert effect.source_entity_type == "ego_skill"
        assert effect.recipient == "self"
        assert effect.source_url == snapshot["source_url"]
        assert effect.source_snapshot_sha256 == snapshot["source_html_sha256"]
        assert effect.semantic_review_status == "pending"
        assert not effect.mechanics_verified and not effect.target_standard_verified


@pytest.mark.parametrize("stock,status,deficits", [
    ({}, "unknown", {}),
    ({"Pride": 3}, "unknown", {}),
    ({"Pride": 0}, "insufficient", {"pride": 3}),
    ({"Pride": 3, "Wrath": 1}, "sufficient_for_single_use", {}),
])
def test_generation_is_separate_from_stock_and_sp(stock, status, deficits):
    report = {"ego": {"resource_cost": {"pride": 3, "wrath": 1}, "sanity_display": {"first_value": 15}},
              "team": {"identities": [{"slug": "owner", "skills": [{"slot": 1, "sin": "pride"}]}]},
              "required_sin_coverage": {"pride": "present", "wrath": "unknown"}}
    resources = resource_evidence(report, {"owner": _identity("owner", "Owner")}, stock, {})
    assert resources["payment_status"] == status
    assert resources["deficits"] == deficits
    assert resources["potential_generation"]["sources"]["pride"] == [
        {"identity_id": "owner", "identity_name": "Owner", "slots": [1]},
    ]
    assert resources["potential_generation"]["amount_per_turn"] is None
    assert resources["sp"]["current"] is None and resources["sp"]["awakening"]["cost"] is None


def _build(**payload):
    response = client.post("/builder/build", json=payload)
    assert response.status_code == 200, response.text
    return response.json()


def _rodion_slots(ego):
    return {slot["slot"]: slot for slot in ego["slot_recommendations"] if slot["sinner"] == "Rodion"}


def test_bleed_has_confirmed_count_preservation_owner_passive_and_burn_alternative():
    team = _build(profile_id="bleed", mechanical_support=True)
    rodion = next(member for member in team["roster"]["active"] if member["sinner"] == "Rodion")
    assert rodion["id_code"] == "the_princess_of_la_manchaland_rodion"
    ego = team["ego"]
    slots = _rodion_slots(ego)
    waw = slots["WAW"]["selected"]
    assert waw["source_slug"] == "sanguine-desire-rodion"
    assert waw["identity_id"] == rodion["id_code"]
    assert {row["slot"] for row in ego["equipment"]["assignments"] if row["assigned_sinner"] == "Rodion"} >= {"HE", "WAW"}
    assert ego["equipment"]["status"] == "valid"
    lock = next(row for row in waw["mechanical"]["effects"] if row["effect"]["effect_type"] == "prevent_count_loss")
    assert lock["effect"]["mechanics_verified"]
    assert lock["interaction"]["trigger"] == "combat_start"
    assert lock["interaction"]["target"] == "main_target"
    assert lock["interaction"]["partners"] and lock["interaction"]["activation"] == "unknown"
    obsession = next(row for row in waw["mechanical"]["effects"] if row["component_name"] == "Obsession")
    assert obsession["effect"]["mechanics_verified"]
    assert {row["identity_id"] for row in obsession["interaction"]["partners"]} == {rodion["id_code"]}
    he = next(row for row in slots["HE"]["alternatives"] if row["source_slug"] == "4th-match-flame-rodion")
    assert he["equipment_status"] == "valid"
    assert any(row["effect"]["mechanic"] == "Burn" and row["effect"]["potency_delta"] for row in he["mechanical"]["effects"])
    assert waw["resources"]["sin_cost"] == {"wrath": 1, "lust": 3, "pride": 3, "envy": 3}
    assert waw["resources"]["payment_status"] == "unknown"
    assert waw["resources"]["sp"]["awakening"]["cost"] == 15


def test_explicit_equipment_still_allows_distinct_grades_and_rejects_duplicate_grade():
    selections = [{"sinner": "Rodion", "source_slug": slug, "slot": grade}
                  for slug, grade in [("sanguine-desire-rodion", "WAW"), ("4th-match-flame-rodion", "HE")]]
    team = _build(profile_id="bleed", mechanical_support=True, ego_selections=selections)
    assert [row["status"] for row in team["ego"]["equipment"]["assignments"]] == ["valid", "valid"]
    selections.append({"sinner": "Rodion", "source_slug": "hex-nail-rodion", "slot": "HE"})
    team = _build(profile_id="bleed", mechanical_support=True, ego_selections=selections)
    [conflict] = team["ego"]["equipment"]["slot_conflicts"]
    assert conflict == {"sinner": "rodion", "slot": "HE", "assignment_indices": [1, 2]}


@pytest.mark.parametrize("profile", ["poise", "burn"])
def test_other_profiles_explain_positive_actions(profile):
    team = _build(profile_id=profile, example=profile == "poise", mechanical_support=profile != "poise", mechanical_ego=True)
    assert team["ego"]["equipment"]["status"] == "valid"
    assert len(team["identity_recommendations"]) == 12
    if profile == "burn":
        he = _rodion_slots(team["ego"])["HE"]["selected"]
        assert he["source_slug"] == "4th-match-flame-rodion" and he["mechanical"]["profile_match"]
        assert he["resources"]["sp"]["corrosion"]["status"] == "conflict"
    else:
        mentor = team["identity_recommendations"]["blade_lineage_mentor_meursault"]
        assert mentor["poise_links"]
        assert any(row["effect"]["mechanic"] == "Poise" and row["effect"]["count_delta"] for row in mentor["effects"])
        assert any(row["effect"]["mechanic"] == "Critical Hit" and row["interaction"]["partners"] for row in mentor["effects"])


@pytest.mark.parametrize(("profile", "party"), [
    ("bleed", "la-manchaland-le-rouge-lust-bleed"),
    ("poise", "blade-lineage-poise-pinky"),
    ("burn", "liu-burn-you-firefist"),
])
def test_published_controls_keep_exact_roster_and_mechanical_evidence(profile, party):
    run = analysis.ROOT / analysis.INTERIM / "limbusdeck_control_evidence/run_20261125_mechanical_demo"
    archived = json.loads((run / "control_builds.json").read_bytes())
    row = next(row for row in archived["controls"] if row["party_slug"] == party)
    html = gzip.decompress((run / "html" / (party + ".html.gz")).read_bytes())
    assert hashlib.sha256(html).hexdigest() == row["source_html_sha256"]
    catalog, _ = _catalog_for_builder()
    slugs = [item["source_slug"] for item in row["roles"]["Deck Members"]]
    active = [catalog.resolve(slug)[0]["local_id_code"] for slug in slugs]
    assert len(set(active)) == 7
    team = _build(profile_id=profile, fixed_identity_ids=active, mechanical_support=True)
    assert {item["id_code"] for item in team["roster"]["active"] if item["fixed"]} == set(active)
    assert len(team["roster"]["support"]) == 5
    assert team["ego"]["equipment"]["status"] == "valid"
    assert any(slot["alternatives"] for slot in team["ego"]["slot_recommendations"])
    chosen = [slot["selected"] for slot in team["ego"]["slot_recommendations"] if slot["selected"]]
    assert len({(option["identity_id"], option["slot"]) for option in chosen}) == len(chosen)
    effects = [row["effect"] for member in team["identity_recommendations"].values() for row in member["effects"]]
    assert any(row["mechanic"] == profile.title() and row["count_delta"] is not None for row in effects)
    if profile == "poise":
        assert any(row["mechanic"] == "Critical Hit" for row in effects)
    else:
        assert any(option["mechanical"]["profile_match"] for option in chosen)
