from __future__ import annotations

import csv
import hashlib
import json
import re
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

from src.data_import.ego_threadspin_evidence import load_threadspin_iv_review
from src.data_import.limbusdeck_parser import parse_identity_html
from src.mechanics.poise_candidate_adapter import adapt_poise_candidate
from src.recommender.sin_resource_estimator import estimate_identity_sin_distribution


ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "data/interim/identity_target_evidence/pilot_660.json"
POISE_REVIEW = REGISTRY.with_name("poise_2026-12-01.json")
MEURSAULT = "blade-lineage-mentor-meursault"
FAUST = "blade-lineage-salsu-faust"
RYOSHU = "lcb-sinner-ryoshu"


def _csv_rows(path):
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _at_path(item, path):
    for key in path.split("."):
        item = item[int(key)] if isinstance(item, list) else item[key]
    return item


@pytest.fixture(scope="module")
def pilot():
    return json.loads(REGISTRY.read_text(encoding="utf-8"))


@pytest.mark.parametrize("slug", [MEURSAULT, FAUST, RYOSHU])
def test_pilot_binds_fields_to_pinned_html_staging_and_unique_identity(pilot, slug):
    assert pilot["target_standard"] == {"identity_level": 65, "identity_uptie": 4}
    record = pilot["records"][slug]
    snapshot = record["source_snapshot"]
    raw = (ROOT / snapshot["html_file"]).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == snapshot["sha256"]
    staged_bytes = (ROOT / record["staging_file"]).read_bytes()
    assert hashlib.sha256(staged_bytes).hexdigest() == record["staging_sha256"]
    staged = json.loads(staged_bytes)
    assert staged["source_snapshot"] == snapshot
    assert staged["target_standard_verified_by_page"] is False
    reparsed = parse_identity_html(raw.decode("utf-8-sig"), source_url=snapshot["url"])
    for key in ("source_url", "identity_name", "meta_description", "skills", "defense_skills", "passives"):
        assert reparsed[key] == staged[key]

    inputs = pilot["inputs"]
    [mapping] = [row for row in _csv_rows(inputs["mapping"]) if row["source_slug"] == slug]
    [seed] = [row for row in _csv_rows(inputs["seed"]) if row["id_code"] == record["local_id_code"]]
    [support] = [row for row in _csv_rows(inputs["support"]) if row["id_code"] == seed["id_code"]]
    assert record["source_slug"] == slug
    assert mapping["mapping_status"] == "mapped"
    assert mapping["mapping_basis"] == record["mapping_basis"]
    assert mapping["local_id_code"] == seed["id_code"]
    assert mapping["source_url"] == staged["source_url"] == snapshot["url"]
    assert mapping["identity_name"] == seed["display_name"] == staged["identity_name"]
    assert all(row["source_slug"] != slug for row in _csv_rows(inputs["conflicts"]))
    reviewed = [row for row in _csv_rows(inputs["numeric_review"]) if row["source_slug"] == slug]
    assert len(reviewed) == 12
    assert {row["source_html_sha256"] for row in reviewed} == {snapshot["sha256"]}

    source_objects = {"seed": seed, "mapping": mapping, "support": support}
    for path, field in record["fields"].items():
        local = field["local"]
        if local["path"] is None:
            assert local["value"] is None
            continue
        source = source_objects.get(local.get("source_id"), staged)
        original = _at_path(source, local["path"])
        for key, value in local.get("related_fields", {}).items():
            assert source[key] == value, path
        if "excerpt" in local:
            assert local["excerpt"] in original, path
        elif "value" in local:
            if local["path"] == "requirements_json":
                original = json.loads(original)
            assert local["value"] == original, path
        else:
            assert field["status"] == "candidate" and original, path


def test_each_field_has_the_required_level_or_uptie_evidence(pilot):
    for record in pilot["records"].values():
        assert record["source_standard"] == {"identity_level": None, "identity_uptie": None}
        assert record["is_verified"] is False
        for path, field in record["fields"].items():
            scope = field["scope"]
            status = field["status"]
            assert scope in {"identity", "level", "uptie", "level_uptie"}, path
            for entry in field["evidence"]:
                source = pilot["sources"][entry["source_id"]]
                assert source["url"] and (source.get("date") or source.get("version"))
                assert entry["locator"], path

            if status == "verified_target":
                assert field["target_value"] is not None, path
                if path == "local_id_code":
                    assert field["target_value"] == record["local_id_code"]
                    continue
                eligible = [
                    entry["value"] for entry in field["evidence"]
                    if (scope not in {"level", "level_uptie"} or entry["identity_level"] == 65)
                    and (scope not in {"uptie", "level_uptie"} or entry["identity_uptie"] == 4)
                ]
                assert eligible and all(value == field["target_value"] for value in eligible), path
            else:
                assert status in {"candidate", "conflict", "unknown"}, path
                assert field["target_value"] is None and field["reason"], path


def test_ryoshu_splatter_gap_is_in_extraction_and_defense_levels_are_distinct(pilot):
    record = pilot["records"][RYOSHU]
    fields = record["fields"]
    html = (ROOT / record["source_snapshot"]["html_file"]).read_text(encoding="utf-8-sig")
    article = BeautifulSoup(html, "html.parser").select_one("#skills-s2 article")
    blocks = article.find("div", recursive=False).find_all("div", recursive=False)
    assert len(blocks) == 3
    assert not blocks[2].select('[data-slot="badge"]')
    text = blocks[2].get_text(" ", strip=True)
    assert text.count("If target previously took damage this turn, deal +30% damage") == 2
    assert fields["skills.1.effects_text"]["local"]["value"] == ""
    assert fields["skills.1.effects_text"]["status"] == "conflict"
    assert fields["skills.1.effects.prior_damage.damage_percent"]["target_value"] == 30
    assert fields["defense_level"]["local"]["value"] == "3~6"
    assert fields["defense_level"]["target_value"] == 61
    assert fields["defense_skills.0.defense_level"]["status"] == "conflict"
    assert {entry["value"] for entry in fields["defense_skills.0.defense_level"]["evidence"]} == {59, 63}


def test_components_and_poise_candidates_keep_their_original_provenance(pilot):
    inputs = pilot["inputs"]
    records = pilot["records"]
    components = [
        row for line in (ROOT / inputs["components"]).read_text(encoding="utf-8").splitlines()
        if (row := json.loads(line))["source_slug"] in records
    ]
    assert len(components) == 20
    for component in components:
        slug = component["source_slug"]
        record = records[slug]
        group, index = component["source_group"], component["source_index"]
        assert component["entity_key"] == f"{slug}:{group}:{index}"
        assert record["fields"][f"{group}.{index}.name"]["target_value"] == component["name"]
        assert component["source_snapshot"] == record["source_snapshot"]

    linked = set()
    for line in (ROOT / inputs["poise"]).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        slug = row["source_slug"]
        if slug not in records or not row["source_component_key"].endswith(":skills:0"):
            continue
        effect = adapt_poise_candidate(row)
        assert effect.source_component_key == f"{slug}:skills:0"
        assert effect.target_standard_verified is False
        assert effect.mechanics_verified is False
        linked.add(slug)
    assert linked == set(records)

    fields = records[MEURSAULT]["fields"]
    assert fields["passives.1.effects.activation"]["target_value"]["activation_type"] == "res"
    assert fields["passives.2.effects.activation"]["target_value"]["activation_type"] == "owned"
    assert fields["passives.2.imported_support_requirement"]["status"] == "conflict"
    assert fields["skills.2.effects.clash_lose_followup"]["target_value"] == "To Claim Their Bones"


def test_poise_review_preserves_effect_ids_and_proves_coin_scope_from_html(pilot):
    review = json.loads(POISE_REVIEW.read_bytes())
    assert review["target_standard"] == pilot["target_standard"]
    effects_file = (ROOT / review["inputs"]["poise_effects"]).read_bytes()
    assert hashlib.sha256(effects_file).hexdigest() == review["inputs"]["poise_effects_sha256"]
    effects = {row["effect_id"]: row for row in map(json.loads, effects_file.splitlines())}
    reviewed = {}
    for record in review["records"].values():
        html = (ROOT / record["source_snapshot"]["html_file"]).read_bytes()
        snapshot = (ROOT / record["staging_file"]).read_bytes()
        assert hashlib.sha256(html).hexdigest() == record["source_snapshot"]["sha256"]
        assert hashlib.sha256(snapshot).hexdigest() == record["staging_sha256"]
        staged = json.loads(snapshot)
        assert staged["source_snapshot"] == record["source_snapshot"]
        assert staged["target_standard_verified_by_page"] is False
        assert record["source_standard"] == {"identity_level": None, "identity_uptie": None}
        doc = BeautifulSoup(html.decode("utf-8-sig"), "html.parser")
        for field in record["fields"].values():
            effect_id = field["effect_id"]
            assert effect_id not in reviewed
            reviewed[effect_id] = field
            effect = effects[effect_id]
            for key in ("source_component_key", "source_clause_index", "source_url", "source_text"):
                assert effect[key] == field[key]
            local = field["local"]
            assert local["excerpt"] in _at_path(staged, local["path"])
            value, location = local["value"], local["html"]
            assert value["trigger"] == effect["trigger"]
            assert value["coin_index"] == location["coin_index"]
            assert (value["potency_delta"] is None) != (value["count_delta"] is None)
            [heading] = [
                h for h in doc.select("article h3")
                if h.get_text(" ", strip=True) == location["article_heading"]
            ]
            coin_label = "" if location["scope"] == "skill" else f"{location['coin_index']} ."
            matches = [
                label for label in heading.find_parent("article").select(".select-none.w-4")
                if label.get_text(" ", strip=True) == coin_label
                and location["excerpt"] in label.find_next_sibling("span").get_text(" ", strip=True)
            ]
            [label] = matches
            body = label.find_next_sibling("span").get_text(" ", strip=True)
            if next_coin := location["trailing_next_coin_label"]:
                next_label = label.parent.find_next_sibling("div").select_one(".select-none.w-4")
                assert next_label.get_text(" ", strip=True) == f"{next_coin} ."
                assert effect["source_text"].endswith(f"{next_coin} .")
            if base_id := field.get("base_effect_id"):
                base = effects[base_id]["source_text"]
                assert f"{location['trigger_marker']} {base} {location['excerpt']}" in body
            else:
                assert f"{location['trigger_marker']} {location['excerpt']}" in body
            if field["cohort"] == "scope_control":
                assert effect["effect_type"] == "unknown"
                assert "(once per turn)" in location["excerpt"]
                assert value["activation_limit"] == {"max_activations": 1, "period": "turn"}
            else:
                assert (effect["effect_type"], effect["recipient"]) == (value["effect_type"], value["recipient"])
                assert value["activation_limit"] is None
                assert field["classification_status"] == "confirmed"
            amount = re.search(r"(?:Gain|apply) \+?(\d+) (?:additional )?Poise( Count)?", location["excerpt"])
            assert amount is not None
            delta = "count_delta" if amount[2] else "potency_delta"
            assert value[delta] == int(amount[1])
            assert field["extracted_from_source"] and field["cross_source_checked"]
            assert not field["mechanics_verified"]
            assert all(entry["source_id"] in review["sources"] for entry in field["evidence"])
            if field["target_standard_verified"]:
                assert field["status"] == "verified_target"
                assert field["target_value"] == value
                assert any(entry["identity_uptie"] == 4 for entry in field["evidence"])
            else:
                assert field["status"] == "candidate" and field["target_value"] is None

    sample = [field for field in reviewed.values() if field["cohort"] == "self_gain_sample"]
    assert len(sample) == 20
    assert sum(field["target_standard_verified"] for field in sample) == 13
    assert sum(bool(field["component_conditions"]) for field in sample) == 4
    assert {field["local"]["value"]["trigger"] for field in sample} == {
        "on_use", "on_hit", "on_crit", "clash_win", "clash_lose",
    }
    ally = [field for field in reviewed.values() if field["cohort"] == "blade_lineage_ally"]
    assert len(ally) == 4
    assert {f["local"]["value"]["coin_index"] for f in ally} == {2, 3}
    assert all(field["target_standard_verified"] for field in ally)
    assert sum(field["cohort"] == "scope_control" for field in reviewed.values()) == 1


@pytest.mark.parametrize("slug,counts", [
    (MEURSAULT, {"Pride": 5, "Wrath": 1}),
    (FAUST, {"Sloth": 3, "Pride": 2, "Gloom": 1}),
    (RYOSHU, {"Gluttony": 3, "Lust": 2, "Pride": 1}),
])
def test_existing_sin_estimator_accepts_reviewed_affinities_and_copies(pilot, slug, counts):
    record = pilot["records"][slug]
    identity = {"id_code": record["local_id_code"]}
    for index in range(3):
        for name in ("sin", "copies"):
            field = record["fields"][f"skills.{index}.{name}"]
            assert field["status"] == "verified_target"
            identity[f"skill_{index + 1}_{name}"] = field["target_value"]
    profile = estimate_identity_sin_distribution(identity)
    assert profile["total_skill_copies"] == 6
    assert {sin: count for sin, count in profile["sin_counts"].items() if count} == counts


def test_ego_pilot_iv_evidence_counts_include_four_blocked_conflicts():
    registry = ROOT / "data/interim/ego_threadspin_evidence/pilot_658.json"
    full = load_threadspin_iv_review(registry)["records"]
    verified = load_threadspin_iv_review(registry, verified_only=True)["records"]
    iv_values = {
        (slug, path): field for slug, record in full.items() for path, field in record["fields"].items()
        if field["iv_value"] is not None
    }
    allowed = {(slug, path) for slug, record in verified.items() for path in record["verified_iv_fields"]}
    assert (len(iv_values), len(allowed)) == (13, 9)
    assert set(iv_values) - allowed == {
        ("92-faust", "awakening.effects.attack_weight.resonance_requirement"),
        ("92-faust", "corrosion.coins.0.unbreakable"),
        ("4th-match-flame-rodion", "awakening.coins.0.unbreakable"),
        ("4th-match-flame-rodion", "corrosion.effects.on_hit.burn_potency"),
    }
    assert all(iv_values[key]["reason"] == "local_value_differs_from_iv" for key in set(iv_values) - allowed)
