from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from src.data_import.ego_threadspin_evidence import (
    build_threadspin_iv_review,
    load_threadspin_iv_review,
)


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/interim/ego_threadspin_evidence/pilot_658.json"
CATALOG = ROOT / "data/interim/limbusdeck_ego_catalog_current.csv"
REPRESENTATION = "representation-emitter-faust"
WITHOUT_EVIDENCE = "aedd-heathcliff"
HEAL = "awakening.effects.heal_lowest_sp_allies.sp_per_target"


@pytest.fixture(scope="module")
def pilot() -> dict:
    return load_threadspin_iv_review(REGISTRY)


@pytest.fixture
def single_field_registry():
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    record = registry["records"][REPRESENTATION]
    record["fields"] = {HEAL: record["fields"][HEAL]}
    registry["records"] = {REPRESENTATION: record}
    return registry


def _build_fixture(registry: dict) -> dict:
    return build_threadspin_iv_review(registry, REGISTRY.parent / registry["staging_run"])


def test_pilot_preserves_snapshot_provenance_and_record_verification(pilot):
    assert pilot["target_threadspin"] == 4
    assert set(pilot["records"]) == {
        REPRESENTATION, "92-faust", "4th-match-flame-rodion", "hollow-faust", "everlasting-faust",
    }
    run = REGISTRY.parent.parent / "limbusdeck_ego_staging" / pilot["staging_run"]
    for slug, record in pilot["records"].items():
        raw = (run / "html" / f"{slug}.html").read_bytes()
        staged = json.loads((run / "json" / f"{slug}.json").read_text(encoding="utf-8"))
        snapshot = record["snapshot"]
        assert snapshot["source_html_sha256"] == hashlib.sha256(raw).hexdigest()
        assert record["staging"] == staged
        assert snapshot["source_url"] == staged["parsed"]["source_url"]
        assert snapshot["collected_at_utc"] == staged["collected_at_utc"]
        assert snapshot["source_standard"] == staged["parsed"]["source_standard"]
        assert snapshot["source_standard"]["threadspin_iv_verified"] is False
        assert record["is_verified"] is False


def test_representation_keeps_official_iii_and_iv_values_distinct(pilot):
    record = pilot["records"][REPRESENTATION]
    heal = record["fields"][HEAL]

    assert heal["status"] == "verified_iv"
    assert heal["local"]["value"] == heal["iv_value"] == 12
    assert heal["local"]["type"] == "local_candidate"
    assert heal["local"]["path"] == "awakening.description_raw"
    assert heal["local"]["excerpt"] == "Heal 12 SP for 4 allies with the least SP"
    assert {item["threadspin"]: item["value"] for item in heal["evidence"]} == {3: 10, 4: 12}
    assert all(item["source"]["type"] == "official" for item in heal["evidence"])
    assert heal["evidence"][0]["source"]["url"] == "https://lcna.whosmalikx.com/notices/104/"
    assert heal["evidence"][0]["source"]["date"] == "2023-08-10"
    assert record["fields"]["awakening.numeric.base_power"]["status"] == "candidate"
    assert record["fields"]["corrosion.description_raw"]["status"] == "unknown"
    assert record["verified_iv_fields"] == {HEAL: 12}


def test_92_keeps_v_evidence_out_of_iv_projection(pilot):
    record = pilot["records"]["92-faust"]
    resonance = "awakening.effects.attack_weight.resonance_requirement"
    coin = "corrosion.coins.0.unbreakable"
    gain = "passive.effects.gluttony_base_skill_gain.amount"

    assert record["fields"][resonance]["status"] == "conflict"
    assert record["fields"][resonance]["local"]["value"] == "highest_resonance"
    assert record["fields"][resonance]["iv_value"] == "highest_lust_absolute_resonance"
    assert record["fields"][coin]["local"]["value"] is True
    assert record["fields"][coin]["iv_value"] is False
    assert record["fields"][coin]["status"] == "conflict"
    assert record["verified_iv_fields"] == {}
    assert record["fields"][gain]["local"]["value"] == 1
    assert record["fields"][gain]["iv_value"] is None
    assert record["fields"][gain]["evidence"][0]["threadspin"] == 5


def test_rodion_does_not_inherit_tier_from_adjacent_fields(pilot):
    record = pilot["records"]["4th-match-flame-rodion"]
    burn = record["fields"]["corrosion.effects.on_hit.burn_potency"]

    assert record["fields"]["awakening.numeric.coin_power"]["status"] == "verified_iv"
    assert record["verified_iv_fields"]["awakening.numeric.coin_power"] == -18
    assert record["verified_iv_fields"]["corrosion.numeric.base_power"] == 33
    assert burn["status"] == "conflict"
    assert burn["reason"] == "local_value_differs_from_iv"
    assert burn["local"]["value"] == 10
    assert burn["iv_value"] == 6
    assert "corrosion.effects.on_hit.burn_potency" not in record["verified_iv_fields"]


def test_hollow_preserves_missing_alternative_and_external_iv_value(pilot):
    record = pilot["records"]["hollow-faust"]
    description = record["fields"]["alternative_skills.boucher_un_trou.description_raw"]
    coin = record["fields"]["alternative_skills.boucher_un_trou.numeric.coin_power"]

    assert description["status"] == "unknown"
    assert description["local"]["value"] is None
    assert description["iv_value"] is None
    assert coin["local"]["value"] is None
    assert coin["reason"] == "external_iv_without_local_value"
    assert coin["iv_value"] == 2
    assert record["staging"]["parsed"]["alternative_skills"][0]["numeric"] is None
    assert record["fields"]["alternative_skills.0.numeric.base_power"]["status"] == "unknown"
    assert record["verified_iv_fields"]["alternative_skills.boucher_un_trou.numeric.coin_power"] == 2
    assert record["verified_iv_fields"]["corrosion.effects.poise_charge_clash_power.max_bonus"] == 10


def test_everlasting_uses_corrected_iv_description(pilot):
    record = pilot["records"]["everlasting-faust"]
    assert record["verified_iv_fields"] == {
        "awakening.effects.speed_difference_damage.percent_per_speed": 5,
        "awakening.effects.speed_difference_damage.max_percent": 50,
        "corrosion.effects.resonance_tremor.max_potency": 5,
    }
    assert record["fields"]["awakening.description_raw"]["status"] == "candidate"
    assert all(record["fields"][path]["evidence"][0]["source"]["type"] == "official"
               for path in record["verified_iv_fields"])


@pytest.mark.parametrize(
    ("slug", "observed_value"), [("92-faust", 40), ("hollow-faust", 30), ("everlasting-faust", 20)],
)
def test_second_displayed_sp_stays_candidate(pilot, slug, observed_value):
    record = pilot["records"][slug]
    sp = "sanity_display.second_value"
    assert record["fields"][sp]["status"] == "candidate"
    assert record["fields"][sp]["local"]["value"] == observed_value
    assert sp not in record["verified_iv_fields"]


def test_conflicting_iv_sources_leave_field_unresolved(single_field_registry):
    registry = single_field_registry
    registry["sources"]["test_client"] = {"type": "game_client", "version": "test fixture"}
    registry["records"][REPRESENTATION]["fields"][HEAL]["evidence"].append(
        {"source_id": "test_client", "threadspin": 4, "value": 11, "locator": "Test skill panel"}
    )
    record = _build_fixture(registry)["records"][REPRESENTATION]

    assert record["fields"][HEAL]["status"] == "conflict"
    assert record["fields"][HEAL]["reason"] == "iv_evidence_disagrees"
    assert record["fields"][HEAL]["iv_value"] is None
    assert len(record["fields"][HEAL]["evidence"]) == 3
    assert record["verified_iv_fields"] == {}


@pytest.mark.parametrize(
    ("tier", "kind"),
    [(3, "official"), (5, "official"), (None, "independent"), (4.0, "official"), (4, "local_candidate")],
)
def test_evidence_cannot_set_iv_without_an_explicit_external_iv_value(
    single_field_registry, tier, kind
):
    registry = single_field_registry
    registry["sources"]["test_source"] = {"type": kind, "url": "https://example.invalid"}
    registry["records"][REPRESENTATION]["fields"][HEAL]["evidence"] = [
        {"source_id": "test_source", "threadspin": tier, "value": 12, "locator": "Test observation"},
    ]
    record = _build_fixture(registry)["records"][REPRESENTATION]

    assert record["fields"][HEAL]["status"] == "candidate"
    assert record["fields"][HEAL]["evidence"][0]["threadspin"] == tier
    assert record["verified_iv_fields"] == {}


@pytest.mark.parametrize("sha", ["0" * 64, "invalid-sha"])
def test_rejects_evidence_for_another_snapshot(single_field_registry, sha):
    single_field_registry["records"][REPRESENTATION]["source_html_sha256"] = sha
    with pytest.raises(ValueError, match="snapshot SHA-256"):
        _build_fixture(single_field_registry)


def test_rejects_excerpt_missing_from_snapshot(single_field_registry):
    single_field_registry["records"][REPRESENTATION]["fields"][HEAL]["local_excerpt"] = "not in snapshot"
    with pytest.raises(ValueError, match="excerpt not found"):
        _build_fixture(single_field_registry)


@pytest.mark.parametrize("changed_file", ["html", "stored_sha", "parsed_value", "source_slug", "source_url"])
def test_rejects_inconsistent_pinned_staging(single_field_registry, tmp_path, changed_file):
    registry = single_field_registry
    original = REGISTRY.parent / registry["staging_run"]
    html_path = Path("html") / f"{REPRESENTATION}.html"
    json_path = Path("json") / f"{REPRESENTATION}.json"
    raw = (original / html_path).read_bytes()
    staged = json.loads((original / json_path).read_text(encoding="utf-8"))
    if changed_file == "html":
        raw += b"\n"
    elif changed_file == "stored_sha":
        staged["parsed"]["source_html_sha256"] = "0" * 64
    elif changed_file == "parsed_value":
        staged["parsed"]["awakening"]["numeric"]["base_power"] = -1
    elif changed_file == "source_slug":
        staged["source_slug"] = "another-faust"
    else:
        staged["parsed"]["source_url"] += "-other"
    (tmp_path / html_path.parent).mkdir()
    (tmp_path / json_path.parent).mkdir()
    (tmp_path / html_path).write_bytes(raw)
    (tmp_path / json_path).write_text(json.dumps(staged), encoding="utf-8")

    messages = {
        "html": "snapshot SHA-256", "stored_sha": "snapshot SHA-256",
        "parsed_value": "pinned HTML", "source_slug": "different E.G.O", "source_url": "slug or URL",
    }
    with pytest.raises(ValueError, match=messages[changed_file]):
        build_threadspin_iv_review(registry, tmp_path, verified_only=True)


def test_rejects_ambiguous_identifiers(tmp_path):
    catalog = tmp_path / "catalog.csv"
    entry = f"{REPRESENTATION},https://limbusdeck.com/en/database/egos/{REPRESENTATION}\n"
    catalog.write_text("source_slug,source_url\n" + entry * 2, encoding="utf-8")
    with pytest.raises(ValueError, match="ambiguous catalog source_slug"):
        load_threadspin_iv_review(REGISTRY, catalog_path=catalog, source_slug=REPRESENTATION)

    registry_path = tmp_path / "evidence.json"
    registry_path.write_text('{"records":{"same":{},"same":{}}}', encoding="utf-8")
    with pytest.raises(ValueError, match="Ambiguous JSON key: 'same'"):
        load_threadspin_iv_review(registry_path)


def test_requires_exact_catalog_slug():
    with pytest.raises(ValueError, match="Unknown E.G.O source_slug"):
        load_threadspin_iv_review(REGISTRY, catalog_path=CATALOG, source_slug="AEDD Heathcliff")


def test_rejects_evidence_that_cannot_be_linked_to_catalog(single_field_registry):
    registry = single_field_registry
    registry["records"]["other-ego"] = registry["records"].pop(REPRESENTATION)
    with pytest.raises(ValueError, match="Evidence source_slug missing from catalog: other-ego"):
        build_threadspin_iv_review(registry, REGISTRY.parent / registry["staging_run"], catalog_path=CATALOG)


def test_provenance_is_independent_of_input_registry(single_field_registry):
    registry = single_field_registry
    before = json.dumps(registry)
    field = _build_fixture(registry)["records"][REPRESENTATION]["fields"][HEAL]
    field["evidence"][0]["source"]["url"] = "https://example.invalid"
    field["open_questions"].clear()
    assert json.dumps(registry) == before


def test_catalog_record_without_evidence_preserves_candidates_and_unknowns():
    full = load_threadspin_iv_review(REGISTRY, catalog_path=CATALOG, source_slug=WITHOUT_EVIDENCE)
    record = full["records"][WITHOUT_EVIDENCE]
    fields = record["fields"]
    assert set(full["records"]) == {WITHOUT_EVIDENCE}
    assert record["ego_id"] == f"limbusdeck:{WITHOUT_EVIDENCE}"
    assert record["verified_iv_fields"] == {}
    assert {field["status"] for field in fields.values()} == {"candidate", "unknown"}
    assert all(field["iv_value"] is None and field["evidence"] == [] for field in fields.values())
    assert fields["sanity_display.second_value"]["status"] == "candidate"
    assert fields["sanity_cost.corrosion"]["local"]["value"] is None
    assert fields["awakening.attack_weight"]["status"] == "unknown"
    assert fields["resource_cost.wrath"]["local"]["value"] is None


def test_catalog_linkage_and_verified_only_contract(pilot):
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    run = (REGISTRY.parent / registry["staging_run"]).resolve()
    staged_files = sorted((run / "json").glob("*.json"))
    inputs = [REGISTRY, CATALOG, *staged_files, *(run / "html").glob("*.html")]
    hashes = {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs}

    detailed = load_threadspin_iv_review(REGISTRY, catalog_path=CATALOG)
    verified = load_threadspin_iv_review(REGISTRY, catalog_path=CATALOG, verified_only=True)
    assert set(detailed) == set(verified) == {"target_threadspin", "staging_run", "records"}
    assert detailed["target_threadspin"] == verified["target_threadspin"] == 4
    assert detailed["staging_run"] == verified["staging_run"] == run.name
    records = detailed["records"]
    assert len(records) == len(verified["records"]) == len(staged_files) == 117
    assert set(records) == set(verified["records"]) == {path.stem for path in staged_files}
    assert len({record["ego_id"] for record in records.values()}) == 117
    assert sum(bool(record["verified_iv_fields"]) for record in records.values()) == 4
    assert sum(len(record["verified_iv_fields"]) for record in records.values()) == 9
    identity_and_values = {"ego_id", "source_slug", "display_name", "target_threadspin",
                           "verified_iv_fields", "is_verified"}
    for slug, record in records.items():
        assert set(record) == identity_and_values | {"fields", "snapshot", "staging"}
        assert set(verified["records"][slug]) == identity_and_values
        assert verified["records"][slug] == {key: record[key] for key in identity_and_values}
        assert record["is_verified"] is False
        assert record["verified_iv_fields"] == {
            path: field["iv_value"] for path, field in record["fields"].items()
            if field["status"] == "verified_iv"
        }
        if slug in pilot["records"]:
            assert record == pilot["records"][slug]
        else:
            assert {field["status"] for field in record["fields"].values()} <= {"candidate", "unknown"}
            assert not record["verified_iv_fields"]
    assert {path: hashlib.sha256(path.read_bytes()).hexdigest() for path in inputs} == hashes
