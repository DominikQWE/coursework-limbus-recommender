from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

import pytest

from src.recommender import team_mechanical_analysis as analysis


MEURSAULT = "blade-lineage-mentor-meursault"
FAUST = "blade-lineage-salsu-faust"
RYOSHU = "lcb-sinner-ryoshu"
DON = "blade-lineage-salsu-don-quixote"
EMITTER = "representation-emitter-faust"
FLAME = "4th-match-flame-rodion"
GREGOR_EGO = "suddenly-one-day-gregor"
DIECI = "dieci-assoc-south-section-4-director-meursault"
CINQ = "cinq-assoc-west-section-3-meursault"
RABBITS = "dead-rabbits-boss-meursault"
LCB_MEURSAULT = "lcb-sinner-meursault"


@pytest.fixture(scope="module")
def report():
    return analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO)


def _analyze_with_meursault_on_support():
    heathcliff = "lcb-sinner-heathcliff"
    active = tuple(heathcliff if slug == MEURSAULT else slug for slug in analysis.PILOT_ACTIVE)
    support = tuple(MEURSAULT if slug == heathcliff else slug for slug in analysis.PILOT_SUPPORT)
    return analysis.analyze_team(active, support, analysis.PILOT_EGO)


def _analyze_with_don_active(*, include_reviewed_poise=True):
    active = tuple(DON if slug == RYOSHU else slug for slug in analysis.PILOT_ACTIVE)
    support = tuple(RYOSHU if slug == DON else slug for slug in analysis.PILOT_SUPPORT)
    return analysis.analyze_team(active, support, [], include_reviewed_poise=include_reviewed_poise)


def _passive(report, slug):
    return next(row for row in report["support_passives"] if row["source_slug"] == slug)


def test_control_roster_and_loadout_are_structurally_valid(report):
    active, support = (report["roster"][role] for role in ("active", "support"))
    assert [row["source_slug"] for row in active] == list(analysis.PILOT_ACTIVE)
    assert [row["source_slug"] for row in support] == list(analysis.PILOT_SUPPORT)
    assert len({row["sinner"] for row in [*active, *support]}) == 12
    assert report["structure"]["roster_status"] == "valid"
    assert report["structure"]["playability_status_counts"] == {"unverified": 12}
    equipment = report["ego"]["equipment"]
    assert equipment["status"] == "valid"
    assert [(row["active_identity_slug"], row["slot"]) for row in equipment["assignments"]] == [
        (FAUST, "ZAYIN"), ("lcb-sinner-rodion", "HE"), ("lcb-sinner-gregor", "ZAYIN"),
    ]
    assert equipment["player_availability"] == "unknown"


@pytest.mark.parametrize("active,support,reason", [
    (analysis.PILOT_ACTIVE[:-1], analysis.PILOT_SUPPORT, "Exactly 7 active"),
    (analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT[:-1], "Exactly 5 support"),
    (analysis.PILOT_ACTIVE, (*analysis.PILOT_SUPPORT[:-1], "lcb-sinner-meursault"), "distinct Sinners"),
    (analysis.PILOT_ACTIVE, (*analysis.PILOT_SUPPORT[:-1], MEURSAULT), "distinct Sinners"),
])
def test_rejects_wrong_roster_size_and_cross_role_duplicate_sinners(active, support, reason):
    with pytest.raises(ValueError, match=reason):
        analysis.analyze_team(active, support, analysis.PILOT_EGO)


def test_poise_links_preserve_partial_evidence_and_unknown_activation(report):
    poise = report["poise"]
    links = poise["interactions"]
    potential = [link for link in links if link["status"] == "potential"]
    assert {(link["passive_name"], link["recipient_identity"]["slug"]) for link in potential} == {
        (passive, slug) for passive in ("Nightly Stroll", "Bestow") for slug in (MEURSAULT, FAUST)
    }
    assert poise["features"]["potential_poise_potency_interactions"] == 2
    assert poise["features"]["potential_poise_count_interactions"] == 2
    assert poise["features"]["unknown_interactions"] == 31
    assert poise["features"]["verified_potential_interactions"] == 0
    assert all(link["actual_trigger"] == "unknown" for link in links)
    for link in potential:
        assert link["verification_status"] == "candidate"
        assert link["resource_activation"]["status"] == "unknown"
        provenance = link["provenance"]
        effect = provenance["support_effect"]
        snapshot = provenance["support_snapshot"]
        assert effect["source_snapshot_sha256"] == snapshot["sha256"]
        assert effect["source_url"] == snapshot["url"]
        assert effect["source_component_key"].startswith(link["support_identity"]["slug"] + ":passives:")
        assert provenance["matching_skill_effects"]
    assert any(link["recipient_identity"]["slug"] == RYOSHU and link["reason"] == "skill_gain_evidence_incomplete"
               for link in links)


def test_team_analysis_can_read_four_reviewed_poise_effects_without_changing_staging():
    registry = json.loads((analysis.ROOT / analysis.POISE_EVIDENCE).read_bytes())
    staging_path = analysis.ROOT / registry["inputs"]["poise_effects"]
    original = staging_path.read_bytes()
    staged = {row["effect_id"]: row for row in map(json.loads, original.splitlines())}
    legacy = _analyze_with_don_active(include_reviewed_poise=False)["poise"]
    report = _analyze_with_don_active()["poise"]
    reviewed = [row for row in report.pop("reviewed_skill_effects") if row["effect"]["effect_type"] == "apply"]
    report.pop("battle_video_evidence")
    report.pop("conditional_skill_benefits")
    assert report == legacy
    assert staging_path.read_bytes() == original
    assert len(reviewed) == 4
    expected = {
        f"{DON}:skills:{index}:clause:{clause}:{variant}": (potency, count, coin)
        for index, clause, potency, count, coin in ((1, 3, 2, None, 2), (2, 4, None, 2, 3))
        for variant in ("base", "bonus:1")
    }
    assert {row["effect"]["effect_id"] for row in reviewed} == expected.keys()

    for row in reviewed:
        effect, review = row["effect"], row["source_review"]
        effect_id = effect["effect_id"]
        potency, count, coin = expected[effect_id]
        assert effect == {**staged[effect_id], "potency_delta": potency, "count_delta": count}
        assert effect["trigger"] == "on_crit"
        assert not effect["mechanics_verified"] and not effect["target_standard_verified"]
        assert row["actual_trigger"] == row["target_selection_status"] == "unknown"
        assert row["recipient_is_source_allowed"] is None
        assert review["identity_uptie"] == 4 and review["identity_level"] is None
        assert review["source_snapshot"] == registry["records"][DON]["source_snapshot"]
        assert len(review["sources"]) == 2
        known = review["corroborated_fields"]
        assert known["coin_index"] == coin and known["trigger_scope"] == "coin"
        assert known["trigger"] == "on_crit"
        assert known.get("potency_delta") == potency and known.get("count_delta") == count
        if effect_id.endswith(":bonus:1"):
            assert row["base_effect_id"] == effect_id.removesuffix(":bonus:1") + ":base"
            assert known["conditions"] == [
                {"subject": "recipient_faction", "operator": "equals", "value": "Blade Lineage"},
            ]
        else:
            assert row["base_effect_id"] is None
            assert "conditions" not in known


def test_reviewed_poise_skill_effects_require_an_active_owner():
    report = analysis.analyze_team(
        analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, [], include_reviewed_poise=True,
    )
    effects = report["poise"]["reviewed_skill_effects"]
    assert len(effects) == 6
    assert all(row["effect"]["source_component_key"].startswith(MEURSAULT + ":") for row in effects)


def test_poise_control_projects_only_verified_self_gains_without_double_counting():
    zwei = "zwei-assoc-south-section-5-rodion"
    replacements = {RYOSHU: DON, "lcb-sinner-rodion": zwei}
    active = tuple(replacements.get(slug, slug) for slug in analysis.PILOT_ACTIVE)
    support = tuple(RYOSHU if slug == DON else slug for slug in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [], include_reviewed_poise=True)
    baseline = analysis.analyze_team(active, support, [])
    assert report["structure"]["roster_status"] == "valid"
    assert report["structure"]["active_count"] == 7
    assert report["structure"]["support_count"] == 5
    assert report["poise"]["features"] == baseline["poise"]["features"]
    assert report["poise"]["interactions"] == baseline["poise"]["interactions"]

    reviewed = report["poise"]["reviewed_skill_effects"]
    assert len({row["effect"]["effect_id"] for row in reviewed}) == len(reviewed) == 17
    effects = {row["effect"]["effect_id"]: row for row in reviewed if row["effect"]["effect_type"] == "gain"}
    assert Counter(effect_id.split(":", 1)[0] for effect_id in effects) == {MEURSAULT: 6, DON: 6, zwei: 1}
    for suffix, potency, count, trigger, coin in (
        ("skills:0:clause:2", None, 2, "on_use", None),
        ("skills:0:clause:3", 1, None, "on_hit", 1),
        ("skills:0:clause:4", 1, None, "on_hit", 2),
        ("defense_skills:0:clause:2", 2, None, "on_hit", 1),
    ):
        row = effects[f"{MEURSAULT}:{suffix}"]
        effect, source = row["effect"], row["source_review"]
        assert (effect["potency_delta"], effect["count_delta"], effect["trigger"]) == (potency, count, trigger)
        assert source["corroborated_fields"].get("coin_index") == coin
        assert source["source_snapshot"]["url"] == effect["source_url"]
    for row in effects.values():
        assert row["effect"]["recipient"] == "self"
        assert not row["effect"]["mechanics_verified"]
        assert row["source_review"]["identity_level"] is None
        assert row["actual_trigger"] == "unknown"

    benefits = {row["effect"]["effect_id"]: row for row in report["poise"]["conditional_skill_benefits"]}
    assert set(benefits) == {
        f"{slug}:skills:{index}:clause:0"
        for slug, skill_count in ((MEURSAULT, 2), (DON, 3), (FAUST, 2))
        for index in range(skill_count)
    }
    assert benefits.keys().isdisjoint({row["effect"]["effect_id"] for row in reviewed})
    assert "conditional_skill_benefits" not in baseline["poise"]
    draw = benefits[f"{MEURSAULT}:skills:0:clause:0"]
    assert draw["component_name"] == "Draw of the Sword"
    assert draw["effect"]["conditions"] == [
        {"condition_type": "self_status_at_least", "mechanic": "Poise", "unit": "potency", "amount": 5},
    ]
    assert draw["self_gain_effect_ids"] == [
        f"{MEURSAULT}:skills:0:clause:3", f"{MEURSAULT}:skills:0:clause:4",
        f"{MEURSAULT}:skills:2:clause:2", f"{MEURSAULT}:defense_skills:0:clause:2",
    ]
    # The On Use Count gain and the two On Hit Potency gains do not establish
    # when the separate Coin Power threshold is evaluated.
    count_gain = effects[f"{MEURSAULT}:skills:0:clause:2"]["effect"]
    assert count_gain["trigger"] == "on_use" and count_gain["count_delta"] == 2
    for clause, coin in ((3, 1), (4, 2)):
        gain = effects[f"{MEURSAULT}:skills:0:clause:{clause}"]
        assert gain["effect"]["trigger"] == "on_hit" and gain["effect"]["potency_delta"] == 1
        assert gain["source_review"]["corroborated_fields"]["coin_index"] == coin
    assert benefits[f"{FAUST}:skills:0:clause:0"]["self_gain_effect_ids"] == []
    for row in benefits.values():
        effect, source = row["effect"], row["source_review"]
        assert effect["other_value"] == 1
        assert effect["potency_delta"] is effect["count_delta"] is effect["trigger"] is None
        assert source["identity_uptie"] == 4 and source["identity_level"] is None
        assert not effect["mechanics_verified"] and row["activation"] == "unknown"
        assert row["threshold_evaluation_timing"] is None


def test_mixed_poise_threshold_is_projected_once_without_assuming_target_state_or_timing():
    outis = "wedge-office-rep-outis"
    active = tuple(outis if slug == "lcb-sinner-gregor" else slug for slug in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-gregor" if slug == "lcb-sinner-outis" else slug for slug in analysis.PILOT_SUPPORT)
    baseline = analysis.analyze_team(active, support, [])
    report = analysis.analyze_team(active, support, [], include_reviewed_poise=True)
    poise = report["poise"]
    [row] = [
        candidate for candidate in poise["conditional_skill_benefits"]
        if candidate["effect"]["source_component_key"].startswith(outis + ":")
        and candidate["effect"]["conditions"][0]["condition_type"] == "status_sum_at_least"
    ]
    effect = row["effect"]
    assert row["component_name"] == "High-speed Stabbing"
    assert effect["effect_id"] == f"{outis}:skills:0:clause:0"
    assert effect["source_url"].endswith(outis)
    assert effect["conditions"][0]["amount"] == 6
    assert effect["conditions"][0]["operands"][1] == {"mechanic": "Tremor", "unit": "potency", "recipient": "target"}
    assert effect["trigger"] == "on_use" and row["threshold_evaluation_timing"] is None
    assert effect["other_value"] is effect["potency_delta"] is effect["count_delta"] is None
    assert row["source_review"] is None and row["activation"] == "unknown"
    assert effect["effect_id"] not in {item["effect"]["effect_id"] for item in poise["reviewed_skill_effects"]}
    assert poise["features"] == baseline["poise"]["features"]
    assert poise["interactions"] == baseline["poise"]["interactions"]


FELL_BULLET = "n-corp-ego-fell-bullet-yi-sang"
PINKY = "the-house-of-spiders-the-pinky-apprentice-sinclair"
WEDGE_OUTIS = "wedge-office-rep-outis"


def _scaling_roster():
    active = (MEURSAULT, FAUST, DON, "zwei-assoc-south-section-5-rodion", FELL_BULLET, PINKY, WEDGE_OUTIS)
    support = (RYOSHU, "lcb-sinner-heathcliff", "the-pequod-captain-ishmael", "lcb-sinner-hong-lu", "lcb-sinner-gregor")
    return active, support


@pytest.mark.parametrize("evidence_available", [True, False])
def test_mixed_scaling_uses_verified_operands_and_keeps_the_disputed_cap_unknown(
    tmp_path, monkeypatch, evidence_available,
):
    if not evidence_available:
        monkeypatch.setattr(analysis, "POISE_COIN_POWER_MIXED_EVIDENCE", tmp_path / "missing.json")
    poise = analysis.analyze_team(*_scaling_roster(), [], include_reviewed_poise=True)["poise"]
    [row] = [
        item for item in poise["conditional_skill_benefits"]
        if item["effect"]["conditions"][0]["condition_type"] == "status_sum_scaling"
    ]
    effect, review = row["effect"], row["source_review"]
    assert effect["effect_id"] == f"{WEDGE_OUTIS}:skills:1:clause:2"
    assert row["component_name"] == "Sparking Spear"
    assert effect["trigger"] == "on_use" and effect["recipient"] == "self"
    assert effect["other_value"] is effect["potency_delta"] is effect["count_delta"] is None
    condition = effect["conditions"][0]
    assert condition["operands"] == [
        {"mechanic": "Poise", "unit": "potency", "recipient": "self"},
        {"mechanic": "Tremor", "unit": "potency", "recipient": "target"},
    ]
    assert condition["max_bonus"] is condition["evaluation_timing"] is row["threshold_evaluation_timing"] is None
    assert row["activation"] == "unknown" and not effect["mechanics_verified"]
    if evidence_available:
        assert (condition["step"], condition["bonus_per_step"]) == (6, 1)
        assert review["identity_uptie"] == 4 and review["identity_level"] is None
        assert review["source_snapshot"]["url"] == effect["source_url"]
        assert review["corroborated_fields"]["trigger_scope"] == "skill"
        assert "max_bonus" not in review["corroborated_fields"]
    else:
        assert review is condition["step"] is condition["bonus_per_step"] is None


def test_uptie_iv_scaling_is_source_backed_and_kept_separate_from_existing_poise_effects():
    active, support = _scaling_roster()
    baseline = analysis.analyze_team(active, support, [])
    poise = analysis.analyze_team(active, support, [], include_reviewed_poise=True)["poise"]
    benefits = poise.pop("conditional_skill_benefits")
    reviewed_ids = {row["effect"]["effect_id"] for row in poise.pop("reviewed_skill_effects")}
    poise.pop("battle_video_evidence")
    assert poise == baseline["poise"]
    assert len(reviewed_ids) == 17
    assert len({row["effect"]["effect_id"] for row in benefits}) == len(benefits)
    assert reviewed_ids.isdisjoint(row["effect"]["effect_id"] for row in benefits)
    assert sum(row["effect"]["conditions"][0]["condition_type"] == "self_status_at_least"
               and row["source_review"] is not None for row in benefits) == 7
    expected = {
        f"{FELL_BULLET}:skills:0:clause:1": (5, 2), f"{FELL_BULLET}:skills:1:clause:1": (5, 2),
        f"{FELL_BULLET}:skills:2:clause:2": (5, 2), f"{FELL_BULLET}:defense_skills:0:clause:2": (2, 3),
        f"{PINKY}:skills:0:clause:1": (6, 2), f"{PINKY}:skills:2:clause:2": (4, 5),
        f"{WEDGE_OUTIS}:defense_skills:0:clause:2": (3, 2),
    }
    actual = {}
    for row in benefits:
        effect, review = row["effect"], row["source_review"]
        condition = effect["conditions"][0]
        if condition["condition_type"] != "self_status_scaling":
            continue
        actual[effect["effect_id"]] = (condition["step"], condition["max_bonus"])
        assert review["corroborated_fields"] == {
            "unit": "potency", "step": condition["step"], "max_bonus": condition["max_bonus"],
            "bonus_per_step": 1, "trigger": "on_use", "trigger_scope": "skill",
        }
        assert review["field"] == effect["effect_id"] and review["source_snapshot"]["url"] == effect["source_url"]
        assert review["identity_uptie"] == 4 and review["identity_level"] is None
        assert effect["other_value"] is None and not effect["mechanics_verified"]
        assert condition["evaluation_timing"] is row["threshold_evaluation_timing"] is None
        assert row["activation"] == "unknown"
    assert actual == expected


@pytest.mark.parametrize("failure", ["conflict", "matches_wrong_tier", "registry_missing", "wrong_scope"])
def test_scaling_parameters_are_withheld_when_uptie_evidence_is_unusable(tmp_path, monkeypatch, failure):
    registry = json.loads((analysis.ROOT / analysis.POISE_COIN_POWER_SCALING_EVIDENCE).read_bytes())
    effect_id = f"{FELL_BULLET}:defense_skills:0:clause:2"
    field = registry["records"][FELL_BULLET]["fields"][effect_id]
    if failure == "conflict":
        field["evidence"][0]["value"]["max_bonus"] = 2
    elif failure == "matches_wrong_tier":
        for entry in field["evidence"]:
            entry["identity_uptie"] = 3
    elif failure == "wrong_scope":
        field["target_value"]["trigger_scope"] = "coin"
        for entry in field["evidence"]:
            entry["value"]["trigger_scope"] = "coin"
    path = tmp_path / "poise-scaling.json"
    if failure != "registry_missing":
        path.write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setattr(analysis, "POISE_COIN_POWER_SCALING_EVIDENCE", path)
    report = analysis.analyze_team(*_scaling_roster(), [], include_reviewed_poise=True)
    [row] = [item for item in report["poise"]["conditional_skill_benefits"] if item["effect"]["effect_id"] == effect_id]
    assert row["source_review"] is None and row["activation"] == "unknown"
    condition = row["effect"]["conditions"][0]
    assert condition["unit"] is condition["step"] is condition["bonus_per_step"] is condition["max_bonus"] is None
    assert row["self_gain_effect_ids"] == []


@pytest.mark.parametrize("failure", ["source_conflict", "snapshot_mismatch", "registry_missing"])
def test_coin_power_bonus_stays_unknown_when_its_evidence_is_unusable(tmp_path, monkeypatch, failure):
    registry = json.loads((analysis.ROOT / analysis.POISE_COIN_POWER_EVIDENCE).read_bytes())
    record = registry["records"][MEURSAULT]
    effect_id = f"{MEURSAULT}:skills:0:clause:0"
    if failure == "source_conflict":
        record["fields"][effect_id]["evidence"][0]["value"]["coin_power"] = 2
    elif failure == "snapshot_mismatch":
        record["source_snapshot_sha256"] = "0" * 64
    path = tmp_path / "poise-coin-power.json"
    if failure != "registry_missing":
        path.write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setattr(analysis, "POISE_COIN_POWER_EVIDENCE", path)
    [row] = [
        row for row in _analyze_with_don_active()["poise"]["conditional_skill_benefits"]
        if row["effect"]["effect_id"] == effect_id
    ]
    assert row["effect"]["other_value"] is None
    assert row["effect"]["conditions"][0]["amount"] == 5
    assert row["source_review"] is None and row["activation"] == "unknown"


def test_self_gain_projection_skips_pending_numbers_and_unmodeled_component_conditions(tmp_path, monkeypatch):
    registry = json.loads((analysis.ROOT / analysis.POISE_EVIDENCE).read_bytes())
    fields = registry["records"][MEURSAULT]["fields"]
    pending = fields["skills.0.effects.poise.clause_2"]
    pending["numeric_review_status"] = "pending"
    conditional = fields["skills.0.effects.poise.clause_3"]
    conditional["component_conditions"] = [{"condition_type": "unresolved_skill_activation"}]
    path = tmp_path / "poise-review.json"
    path.write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setattr(analysis, "POISE_EVIDENCE", path)

    report_ids = {row["effect"]["effect_id"] for row in _analyze_with_don_active()["poise"]["reviewed_skill_effects"]}
    assert pending["effect_id"] not in report_ids
    assert conditional["effect_id"] not in report_ids
    assert fields["skills.0.effects.poise.clause_4"]["effect_id"] in report_ids


@pytest.mark.parametrize("integrity", ["sha256_match", "sha256_mismatch", "file_missing", "registry_missing"])
def test_opt_in_poise_video_evidence_requires_matching_local_provenance(tmp_path, monkeypatch, integrity):
    video = tmp_path / "poise.mp4"
    manifest = tmp_path / "poise-video-review.json"
    observations = [{
        "effect_id": None, "candidate_effect_ids": [f"{DON}:skills:2:clause:4:base"],
        "start_seconds": 112.05, "status": "partial", "trigger": None, "coin_index": None,
    }]
    source_url = "https://www.youtube.com/watch?v=z5u6Kyyymh4"
    expected_video = b"video bytes used to pin the source"
    if integrity != "registry_missing":
        manifest.write_text(json.dumps({"videos": [{
            "video_id": "reference",
            "path": str(video),
            "original_url": source_url,
            "in_game_verified": False,
            "sha256": hashlib.sha256(expected_video).hexdigest(),
            "observations": observations,
        }]}), encoding="utf-8")
    if integrity in {"sha256_match", "sha256_mismatch"}:
        video.write_bytes(expected_video if integrity == "sha256_match" else b"different bytes")
    monkeypatch.setattr(analysis, "POISE_VIDEO_EVIDENCE", manifest)

    poise = _analyze_with_don_active()["poise"]
    default = _analyze_with_don_active(include_reviewed_poise=False)["poise"]
    assert "battle_video_evidence" not in default and "reviewed_skill_effects" not in default
    assert poise["features"] == default["features"]
    assert poise["interactions"] == default["interactions"]
    assert all(row["actual_trigger"] == "unknown" for row in poise["reviewed_skill_effects"])
    assert all(not row["effect"]["mechanics_verified"] for row in poise["reviewed_skill_effects"])
    if integrity == "registry_missing":
        assert poise["battle_video_evidence"] == []
    else:
        [reference] = poise["battle_video_evidence"]
        assert reference["file_integrity"] == integrity
        assert reference["original_url"] == source_url and not reference["in_game_verified"]
        assert reference["observations"] == (observations if integrity == "sha256_match" else [])


@pytest.mark.parametrize("failure", ["pending", "numeric_pending", "value_conflict", "condition_conflict"])
def test_poise_projection_keeps_unconfirmed_fields(tmp_path, monkeypatch, failure):
    registry = json.loads((analysis.ROOT / analysis.POISE_EVIDENCE).read_bytes())
    field = registry["records"][DON]["fields"]["skills.1.effects.poise.clause_3.bonus"]
    if failure == "pending":
        field["status"] = "candidate"
    elif failure == "numeric_pending":
        field["numeric_review_status"] = "pending"
    elif failure == "value_conflict":
        field["evidence"][0]["value"]["potency_delta"] = 3
    else:
        field["effect_conditions"].append(
            {"subject": "recipient_is_source", "operator": "equals", "value": False}
        )
    path = tmp_path / "poise-review.json"
    path.write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setattr(analysis, "POISE_EVIDENCE", path)

    [row] = [
        row for row in _analyze_with_don_active()["poise"]["reviewed_skill_effects"]
        if row["effect"]["effect_id"] == field["effect_id"]
    ]
    effect, known = row["effect"], row["source_review"]["corroborated_fields"]
    assert effect["count_delta"] is None
    assert effect["conditions"] == field["local"]["conditions"]
    assert row["recipient_is_source_allowed"] is None
    assert not effect["mechanics_verified"]
    if failure == "pending":
        assert known == {}
    else:
        assert known["trigger"] == "on_crit"
    if failure == "condition_conflict":
        assert effect["potency_delta"] == 2 and "conditions" not in known
    else:
        assert effect["potency_delta"] is None and "potency_delta" not in known


def test_poise_projection_rejects_staging_with_the_wrong_hash(tmp_path, monkeypatch):
    registry = json.loads((analysis.ROOT / analysis.POISE_EVIDENCE).read_bytes())
    registry["inputs"]["poise_effects_sha256"] = "0" * 64
    path = tmp_path / "poise-review.json"
    path.write_text(json.dumps(registry), encoding="utf-8")
    monkeypatch.setattr(analysis, "POISE_EVIDENCE", path)
    with pytest.raises(ValueError, match="Poise staging hash"):
        _analyze_with_don_active()


def test_support_requirements_without_evidence_and_active_role_are_explicit(report):
    for identity in report["roster"]["support"]:
        passive = _passive(report, identity["source_slug"])
        assert passive["legacy_observation"]["status"] == "candidate"
        assert passive["verified_requirement"] is None
        assert passive["resource_activation"] == {"status": "unknown", "reason": "support_requirement_unverified"}

    meursault = _passive(report, MEURSAULT)
    assert meursault["resource_activation"] == {"status": "not_applicable", "reason": "owner_in_active_roster"}
    assert meursault["legacy_observation"]["status"] == "conflict"
    assert meursault["legacy_observation"]["amount"] == "3"
    assert meursault["legacy_observation"]["activation_type"] == "res"
    assert meursault["verified_requirement"] == {"sin": "Pride", "amount": 5, "activation_type": "owned"}


def test_meursault_on_support_evaluates_only_five_pride_owned(monkeypatch):
    original = analysis.evaluate_support_activation
    calls = []

    def evaluate(requirements, activation_type, logical_operator, owned_resources):
        calls.append((requirements, activation_type, logical_operator, owned_resources))
        # Exercise the exact requirement delivered to the existing evaluator.
        assert original(requirements, activation_type, logical_operator, {"Pride": 3})["status"] == "inactive"
        return original(requirements, activation_type, logical_operator, owned_resources)

    monkeypatch.setattr(analysis, "evaluate_support_activation", evaluate)
    report = _analyze_with_meursault_on_support()
    meursault = _passive(report, MEURSAULT)
    assert calls == [([{"sin": "Pride", "amount": 5}], "owned", "single", None)]
    assert meursault["source_component_key"] == f"{MEURSAULT}:passives:2"
    assert meursault["evidence_field"] == "passives.2.effects.activation"
    assert meursault["resource_activation"]["status"] == "unknown"
    assert meursault["actual_trigger"] == "unknown"


@pytest.mark.parametrize("wrong_component", [False, True], ids=["missing-proof", "combat-proof"])
def test_meursault_requires_evidence_from_his_support_component(tmp_path, monkeypatch, wrong_component):
    evidence = json.loads((analysis.ROOT / analysis.IDENTITY_EVIDENCE).read_bytes())
    fields = evidence["records"][MEURSAULT]["fields"]
    del fields["passives.2.effects.activation"]
    if wrong_component:
        fields["passives.2.effects.activation"] = fields["passives.1.effects.activation"]
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence), encoding="utf-8")
    monkeypatch.setattr(analysis, "IDENTITY_EVIDENCE", path)
    meursault = _passive(_analyze_with_meursault_on_support(), MEURSAULT)
    assert meursault["verified_requirement"] is None
    assert meursault["resource_activation"]["status"] == "unknown"
    assert meursault["legacy_observation"]["activation_type"] == "res"


def test_loadout_conflict_is_reported_by_existing_equipment_validator():
    selections = [{"source_slug": slug, "sinner": "Faust"} for slug in ("hollow-faust", "everlasting-faust")]
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections)
    assert report["structure"]["roster_status"] == "valid"
    equipment = report["ego"]["equipment"]
    assert equipment["status"] == "invalid"
    assert equipment["slot_conflicts"] == [{"sinner": "faust", "slot": "WAW", "assignment_indices": [0, 1]}]
    assert all(row["violations"] == ["slot_conflict"] for row in equipment["assignments"])


def test_data_confidence_limits_sin_and_ego_values(report):
    evidence = report["evidence"]["identities"]
    assert {slug for slug, row in evidence.items() if row["status"] == "field_reviewed"} == {MEURSAULT, FAUST, RYOSHU}
    assert all(not row["target_standard_verified"] for row in evidence.values())
    assert all(not row["fields"] for row in evidence.values() if row["status"] == "candidate")
    assert evidence[RYOSHU]["fields"]["skills.1.effects_text"]["status"] == "conflict"
    assert evidence[MEURSAULT]["fields"]["skills.0.sin"]["target_value"] == "Pride"
    assert len(evidence[MEURSAULT]["source_snapshot"]["sha256"]) == 64

    threadspin = report["ego"]["threadspin_evidence"]
    heal = "awakening.effects.heal_lowest_sp_allies.sp_per_target"
    assert threadspin[EMITTER]["verified_iv_fields"] == {heal: 12}
    assert {entry["threadspin"] for entry in threadspin[EMITTER]["fields"][heal]["evidence"]} == {3, 4}
    burn = "corrosion.effects.on_hit.burn_potency"
    assert threadspin[FLAME]["fields"][burn]["status"] == "conflict"
    assert burn not in threadspin[FLAME]["verified_iv_fields"]
    assert threadspin[GREGOR_EGO]["verified_iv_fields"] == {}
    assert all(not row["is_verified"] for row in threadspin.values())

    assert report["sin"]["current_shared_stock"] is None
    verified = report["sin"]["verified_target_affinity_coverage"]
    assert verified["basic_skills_s1_s3"]["sin_affinity_coverage"]["envy"] == "unknown"
    for entry in report["ego"]["resource_coverage"]:
        coverage = entry["report"]
        assert coverage["ego"]["resource_cost_status"] == "candidate"
        assert coverage["required_sin_coverage"] and set(coverage["required_sin_coverage"].values()) == {"present"}
        assert coverage["team"]["source_coverage"]["defense_skills"]["generation_status"] == "unknown"
        assert coverage["team"]["source_coverage"]["other_sources"]["status"] == "unknown"
        assert coverage["resource_payment"]["status"] == coverage["actual_use"]["status"] == "unknown"
        assert coverage["resource_payment"]["current_sin_stock"] is None


def test_report_has_no_score(report, replacement_report):
    pending = [report, replacement_report]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            assert all("score" not in key for key in value)
            pending.extend(value.values())
        elif isinstance(value, (list, tuple)):
            pending.extend(value)


@pytest.fixture(scope="module")
def replacement_report():
    return analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, DIECI)


def test_comparison_replaces_only_the_meursault_slot(replacement_report):
    replacement = replacement_report["replacement"]
    assert (replacement["before"]["source_slug"], replacement["after"]["source_slug"]) == (MEURSAULT, DIECI)
    assert replacement["before"]["sinner"] == replacement["after"]["sinner"] == "Meursault"
    roster = replacement_report["roster"]
    assert roster["before"]["support"] == roster["after"]["support"]
    assert roster["before"]["active"][1:] == roster["after"]["active"][1:]
    assert replacement_report["structure"]["before"] == replacement_report["structure"]["after"]
    assert replacement_report["ego"]["equipment_status"] == {"before": "valid", "after": "valid"}
    assert all(not row["equipment_changes"] for row in replacement_report["ego"]["assignments"])


def test_poise_comparison_marks_loss_of_evidence_and_keeps_stable_links(replacement_report):
    poise = replacement_report["poise"]
    links = poise["potential_links"]
    assert {row["recipient_slug"] for row in links["removed"]} == {MEURSAULT}
    assert {row["recipient_slug"] for row in links["retained"]} == {FAUST}
    assert {row["gain_unit"] for row in links["removed"]} == {"poise_potency", "poise_count"}
    assert links["added"] == []
    assert poise["features"]["potential_poise_potency_interactions"] == {"before": 2, "after": 1}
    assert poise["features"]["potential_poise_count_interactions"] == {"before": 2, "after": 1}
    assert poise["features"]["unknown_interactions"] == {"before": 31, "after": 33}
    assert len(poise["uncertainty"]["new"]) == 2 and poise["uncertainty"]["cleared"] == []

    evidence = replacement_report["evidence"]["identities"]
    assert evidence[MEURSAULT]["fields"]["skills.0.effects.on_use.poise_count"]["status"] == "verified_target"
    assert evidence[DIECI]["status"] == "candidate" and evidence[DIECI]["fields"] == {}
    transitions = [row for row in poise["pair_changes"] if row["status_changed"]]
    assert len(transitions) == 2
    for row in transitions:
        old, new = row["before"], row["after"]
        assert row["interpretation"] == "potential_evidence_lost"
        assert old["status"] == "potential" and new["status"] == "unknown"
        assert new["reason"] == "skill_gain_evidence_incomplete"
        assert old["actual_trigger"] == new["actual_trigger"] == "unknown"
        assert old["provenance"]["active_snapshot"] == evidence[MEURSAULT]["source_snapshot"]
        assert new["provenance"]["active_snapshot"] == evidence[DIECI]["source_snapshot"]
        assert row["pair_id"]["passive_component_key"] == old["provenance"]["support_effect"]["source_component_key"]


def test_candidate_and_verified_sin_comparisons_stay_separate(replacement_report):
    sin = replacement_report["sin"]
    candidate, verified = sin["catalog_candidate"], sin["verified_target"]
    assert candidate["basic_affinity_changes"] == {}
    assert candidate["defense_affinity_changes"] == {"envy": {"before": "present", "after": "unknown"}}
    assert verified["basic_affinity_changes"] == {"wrath": {"before": "present", "after": "unknown"}}
    assert set(verified["defense_affinity_changes"]) == {"envy", "pride"}
    assert candidate["other_source_changes"] == verified["other_source_changes"] == {}
    assert candidate["defense_generation_changes"] == verified["defense_generation_changes"] == {}
    assert sin["current_shared_stock"] == {"before": None, "after": None}
    sources = sin["substituted_skill_sources"]
    assert [row["sin"] for row in sources["after"]["skills"]] == ["gluttony", "sloth", "gloom"]
    assert sources["before"]["provenance"]["source_snapshot"]["sha256"] != sources["after"]["provenance"]["source_snapshot"]["sha256"]
    rodion = replacement_report["ego"]["assignments"][1]
    assert set(rodion["resource_changes"]) == {"verified_affinity_for_displayed_cost"}
    assert rodion["resources_after"]["resource_payment"]["status"] == "unknown"


def test_identical_rosters_have_no_changes():
    result = analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, (), MEURSAULT, MEURSAULT)
    assert result["replacement"] is None
    assert result["roster"]["before"] == result["roster"]["after"]
    assert result["poise"]["features"] == {} and result["poise"]["pair_changes"] == []
    assert len(result["poise"]["potential_links"]["retained"]) == 4
    assert result["poise"]["potential_links"]["removed"] == result["poise"]["potential_links"]["added"] == []
    assert result["sin"]["substituted_skill_sources"] is None
    assert result["sin"]["catalog_candidate"]["basic_affinity_changes"] == {}
    assert result["ego"]["assignments"] == []


def test_reverse_comparison_finds_new_potential_links():
    active = (DIECI, *analysis.PILOT_ACTIVE[1:])
    result = analysis.compare_identity_replacement(active, analysis.PILOT_SUPPORT, (), DIECI, MEURSAULT)
    poise = result["poise"]
    assert {row["recipient_slug"] for row in poise["potential_links"]["added"]} == {MEURSAULT}
    assert len(poise["potential_links"]["added"]) == 2
    assert poise["potential_links"]["removed"] == []
    assert len(poise["uncertainty"]["cleared"]) == 2


def test_cross_sinner_substitution_is_rejected():
    with pytest.raises(ValueError, match="7 different Sinners"):
        analysis.compare_identity_replacement(
            analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, "lcb-sinner-faust",
        )


def test_existing_ego_slot_conflict_survives_a_same_sinner_substitution():
    selections = [{"source_slug": slug, "sinner": "Meursault"} for slug in (
        "crushbound-past-meursault", "yearning-mircalla-meursault",
    )]
    result = analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections, MEURSAULT, DIECI)
    assert result["ego"]["equipment_status"] == {"before": "invalid", "after": "invalid"}
    conflicts = result["ego"]["slot_conflicts"]
    assert conflicts["before"] == conflicts["after"] == [{"sinner": "meursault", "slot": "WAW", "assignment_indices": [0, 1]}]
    for row in result["ego"]["assignments"]:
        assert row["equipment_changes"]["active_identity_slug"] == {"before": MEURSAULT, "after": DIECI}
        assert row["equipment_after"]["violations"] == ["slot_conflict"]


def _find_replacements(**kwargs):
    return analysis.find_identity_replacements(
        analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, **kwargs,
    )


def _write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _restricted_catalog(tmp_path, monkeypatch, *alternatives):
    rows = analysis._csv_rows(analysis.ROOT / analysis.IDENTITY_MAPPING)
    kept = {MEURSAULT, *alternatives}
    rows = [row for row in rows if not row["source_slug"].endswith("-meursault") or row["source_slug"] in kept]
    path = tmp_path / "mapping.csv"
    _write_rows(path, rows)
    monkeypatch.setattr(analysis, "IDENTITY_MAPPING", path)
    return path, rows


def test_search_finds_all_local_meursault_alternatives_with_the_same_diff_as_662(monkeypatch):
    compare = analysis.compare_identity_replacement
    analyze = analysis.analyze_team
    compared, analyzed = [], []

    def traced_compare(active, support, ego, outgoing, incoming, **kwargs):
        compared.append(incoming)
        return compare(active, support, ego, outgoing, incoming, **kwargs)

    def traced_analyze(active, support, ego, **kwargs):
        analyzed.append(tuple(active))
        return analyze(active, support, ego, **kwargs)

    monkeypatch.setattr(analysis, "compare_identity_replacement", traced_compare)
    monkeypatch.setattr(analysis, "analyze_team", traced_analyze)
    report = _find_replacements(fixed_identity_ids=["blade_lineage_salsu_faust"])
    alternatives = report["alternatives"]
    slugs = [row["source_slug"] for row in alternatives]
    assert report["counts"] == {"found": 14, "admissible": 14, "rejected": 0, "unresolved": 0}
    assert slugs == sorted(set(slugs)) == compared and MEURSAULT not in slugs
    assert analyzed == [analysis.PILOT_ACTIVE, *((slug, *analysis.PILOT_ACTIVE[1:]) for slug in slugs)]
    assert report["order"] == "source_slug"
    for row in alternatives:
        comparison = row["comparison"]
        assert row["status"] == "valid"
        assert comparison["roster"]["before"]["active"][1:] == comparison["roster"]["after"]["active"][1:]
        assert comparison["roster"]["before"]["support"] == comparison["roster"]["after"]["support"]
        assert comparison["structure"]["after"]["distinct_sinners"] == 12
        assert comparison["ego"]["equipment_status"] == {"before": "valid", "after": "valid"}
        assert all(not ego["equipment_changes"] for ego in comparison["ego"]["assignments"])
        assert comparison["sin"]["current_shared_stock"] == {"before": None, "after": None}
        assert not {"score", "rank", "ranking"}.intersection(row | row["summary"])

    dieci = next(row for row in alternatives if row["source_slug"] == DIECI)
    saved = analysis.ROOT / "data/interim/team_mechanical_analysis/pilot_662.json"
    assert json.loads(json.dumps(dieci["comparison"])) == json.loads(saved.read_bytes())
    assert dieci["summary"]["verified_affinities_added"] == []
    assert dieci["summary"]["candidate_observations"]["poise_count"] == {"before": 2, "after": 1}
    assert dieci["comparison"]["evidence"]["identities"][DIECI]["status"] == "candidate"


def test_search_returns_empty_for_a_sinner_with_one_available_identity(tmp_path, monkeypatch):
    _restricted_catalog(tmp_path, monkeypatch)
    result = _find_replacements()
    assert result["counts"] == {"found": 0, "admissible": 0, "rejected": 0, "unresolved": 0}
    assert result["alternatives"] == result["rejected"] == []


def test_search_reports_ambiguous_unmapped_and_event_only_candidates(tmp_path, monkeypatch):
    path, mapping = _restricted_catalog(tmp_path, monkeypatch, CINQ, RABBITS, DIECI, LCB_MEURSAULT)
    mapping.append(next(row.copy() for row in mapping if row["source_slug"] == CINQ))
    rabbits = next(row for row in mapping if row["source_slug"] == RABBITS)
    rabbits.update(mapping_status="unmatched_review", local_id_code="")
    _write_rows(path, mapping[::-1])
    audit = analysis._csv_rows(analysis.ROOT / analysis.PLAYABILITY)
    next(row for row in audit if row["id_code"] == "dieci_assoc_south_section_4_director_meursault")["playability_status"] = "event_only"
    audit_path = tmp_path / "playability.csv"
    _write_rows(audit_path, audit)
    monkeypatch.setattr(analysis, "PLAYABILITY", audit_path)
    result = _find_replacements()
    assert [row["source_slug"] for row in result["alternatives"]] == [LCB_MEURSAULT]
    assert result["rejected"] == [
        {"source_slug": CINQ, "reason": "ambiguous_source_slug"},
        {"source_slug": RABBITS, "reason": "unresolved_mapping"},
        {"source_slug": DIECI, "reason": "event_only"},
    ]


def test_search_rejects_an_unknown_sinner_in_the_selected_slot(tmp_path, monkeypatch):
    seed = analysis._csv_rows(analysis.ROOT / analysis.IDENTITY_SEED)
    next(row for row in seed if row["id_code"] == "blade_lineage_mentor_meursault")["sinner"] = "Unknown"
    path = tmp_path / "seed.csv"
    _write_rows(path, seed)
    monkeypatch.setattr(analysis, "IDENTITY_SEED", path)
    with pytest.raises(ValueError, match="unknown_sinner.*blade-lineage-mentor-meursault"):
        _find_replacements()


def test_search_keeps_a_unique_candidate_without_local_mechanics(tmp_path, monkeypatch):
    _restricted_catalog(tmp_path, monkeypatch, DIECI)
    read_bytes = Path.read_bytes

    def without_dieci(self):
        if self.name == DIECI + ".json":
            raise FileNotFoundError(self)
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", without_dieci)
    [dieci] = _find_replacements()["alternatives"]
    assert dieci["status"] == "valid"
    evidence = dieci["comparison"]["evidence"]["identities"][DIECI]
    assert evidence["source_issue"] == "local_identity_snapshot_missing"
    assert evidence["source_snapshot"] is None and evidence["fields"] == {}
    assert len(dieci["comparison"]["poise"]["uncertainty"]["new"]) == 2


def test_search_does_not_replace_the_fixed_identity():
    with pytest.raises(ValueError, match="Replacement slot is fixed"):
        _find_replacements(fixed_identity_ids=["blade_lineage_mentor_meursault"])


def test_search_requires_valid_baseline_ego_assignments():
    selections = [{"source_slug": slug, "sinner": "Faust"} for slug in ("hollow-faust", "everlasting-faust")]
    with pytest.raises(ValueError, match="Baseline E.G.O.*slot_conflict"):
        analysis.find_identity_replacements(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections, MEURSAULT)


@pytest.fixture(scope="module")
def criteria_pilot():
    return analysis._criteria_pilot()


def test_criteria_control_preserves_662_transitions_and_provenance(criteria_pilot, replacement_report):
    result = criteria_pilot["controls"]["mentor_vs_dieci"]
    criteria = result["criteria"]
    assert criteria["structure"]["status"] == "equal"
    for unit in ("poise_potency", "poise_count"):
        row = criteria[unit]
        assert row["status"] == "insufficient_evidence"
        assert [len(links) for links in row["observations"].values()] == [2, 1]
        assert {link["verification_status"] for link in row["observations"]["first"]} == {"candidate"}
        [change] = row["potential_unknown_transitions"]
        prior = next(previous for previous in replacement_report["poise"]["pair_changes"]
                     if previous["pair_id"] == change["pair_id"])
        assert (change["first"], change["second"]) == (prior["before"]["status"], prior["after"]["status"])
        link = next(link for link in row["observations"]["first"] if link["recipient_slug"] == MEURSAULT)
        assert link["active_snapshot"] == prior["before"]["provenance"]["active_snapshot"]
        assert link["support_effect_id"] and link["skill_effect_ids"]
    sin = criteria["required_sin_s1_s3"]
    assert sin["status"] == "insufficient_evidence"
    assert sin["candidate_required_coverage_relation"] == "equal"
    assert sin["verified_team_coverage_changes"] == {"wrath": {"before": "present", "after": "unknown"}}
    review = criteria["identity_target_evidence"]
    assert not review["observations"]["first"]["target_standard_verified"]
    assert review["observations"]["first"]["field_statuses"]["skills.0.effects.on_use.poise_count"] == "verified_target"
    assert review["observations"]["second"]["status"] == "candidate"
    assert review["registry"]["first"] == analysis.IDENTITY_EVIDENCE.as_posix()
    assert result["conclusion"] == "no_justified_preference"
    assert result["pareto"]["strict_dominance"] is None


def test_equal_candidate_coverage_with_different_description_gaps(criteria_pilot):
    criteria = criteria_pilot["controls"]["same_coverage_different_evidence"]["criteria"]
    sin = criteria["required_sin_s1_s3"]
    assert sin["candidate_required_coverage_relation"] == "equal"
    assert sin["candidate_team_coverage_changes"] == {}
    links = criteria["unknown_interactions"]["observations"]
    first_reasons = {link["reason"] for link in links["first"] if link["recipient_slug"] == DIECI}
    second_reasons = {link["reason"] for link in links["second"] if link["recipient_slug"] == RABBITS}
    assert "skill_gain_evidence_incomplete" in first_reasons
    assert "skill_gain_coverage_unverified" in second_reasons
    assert criteria["unknown_interactions"]["status"] == "insufficient_evidence"


def test_different_candidate_slot_affinities_can_keep_team_coverage(criteria_pilot):
    criteria = criteria_pilot["controls"]["different_candidate_affinities"]["criteria"]
    sin = criteria["required_sin_s1_s3"]
    first, second = (tuple(skill["sin"] for skill in side["candidate_slot_skills"])
                     for side in sin["observations"].values())
    assert first == ("pride", "gluttony", "gloom")
    assert second == ("envy", "gloom", "lust")
    assert sin["candidate_team_coverage_changes"] == {}
    assert sin["status"] == "insufficient_evidence"


def test_known_ego_conflict_excludes_one_side_without_rank(criteria_pilot):
    result = criteria_pilot["controls"]["ego_slot_conflict"]
    structure = result["criteria"]["structure"]
    assert structure["status"] == "first_advantage"
    assert structure["observations"]["second"]["equipment"]["slot_conflicts"] == [
        {"sinner": "faust", "slot": "WAW", "assignment_indices": [3, 4]},
    ]
    assert result["criteria"]["required_sin_s1_s3"]["reason"] == "different_ego_assignments"
    assert result["conclusion"] == "structural_exclusion"
    assert result["pareto"]["strict_dominance"] is None


def test_catalog_comparison_recognizes_known_equipment_exclusion():
    first = analysis.analyze_team(
        analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, include_comparison_evidence=True,
    )
    conflict = [*analysis.PILOT_EGO, *({"sinner": "Faust", "source_slug": slug}
                                       for slug in ("hollow-faust", "everlasting-faust"))]
    second = analysis.analyze_team(
        analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, conflict, include_comparison_evidence=True,
    )
    comparison = analysis.compare_team_alternatives(first, second, deployment_index=0)
    assert comparison["conclusion"] == "structural_exclusion"
    mechanical = comparison["mechanical_comparison"]
    assert mechanical["structural_compatibility"] == {"first": "valid", "second": "invalid"}
    assert mechanical["structural_preference"] == "first_advantage" and mechanical["preferred"] is None
    assert "equipment_context_unresolved_or_different" in mechanical["reasons"]
    emitter = mechanical["resources"]["first"]["ego"][0]
    assert emitter["verified_threadspin_iv_effect_fields"] == {"awakening.effects.heal_lowest_sp_allies.sp_per_target": 12}
    assert emitter["payment_status"] == emitter["actual_use"] == "unknown"


def test_identical_observations_keep_evidence_limits(criteria_pilot):
    result = criteria_pilot["controls"]["identical"]
    assert result["criteria"]["structure"]["status"] == "equal"
    assert result["criteria"]["poise_count"]["status"] == "equal"
    assert result["criteria"]["required_sin_s1_s3"]["status"] == "insufficient_evidence"
    assert result["pareto"]["strict_dominance"] is None


def test_synthetic_crossed_poise_observations_do_not_establish_preference(report):
    # Synthetic logic control. Retain different subsets of the same existing links.
    first, second = deepcopy(report), deepcopy(report)
    for side, unit in ((first, "poise_potency"), (second, "poise_count")):
        side["poise"]["interactions"] = [row for row in side["poise"]["interactions"]
                                        if row["status"] != "potential" or row["rule"]["required_gain_unit"] == unit]
    result = analysis.compare_team_alternatives(first, second, deployment_index=0)
    for unit, counts in (("poise_potency", [2, 0]), ("poise_count", [0, 2])):
        criterion = result["criteria"][unit]
        assert [len(rows) for rows in criterion["observations"].values()] == counts
        assert criterion["status"] == "insufficient_evidence"
    assert result["conclusion"] == "no_justified_preference"


def test_unresolved_equipment_and_unstated_resource_needs(report):
    selection = [{"source_slug": EMITTER, "sinner": "Faust", "slot": "?"}]
    unknown = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selection)
    result = analysis.compare_team_alternatives(unknown, report, deployment_index=0)
    assert result["criteria"]["structure"]["status"] == "insufficient_evidence"
    no_ego = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, [])
    result = analysis.compare_team_alternatives(no_ego, no_ego, deployment_index=0)
    assert result["criteria"]["structure"]["status"] == "equal"
    assert result["criteria"]["required_sin_s1_s3"]["reason"] == "required_sin_unspecified"
    assert result["conclusion"] == "no_justified_preference"


def test_criteria_rejects_comparison_across_different_rosters(report):
    with pytest.raises(ValueError, match="same remaining roster"):
        analysis.compare_team_alternatives(report, _analyze_with_meursault_on_support(), deployment_index=0)


def test_criteria_pilot_is_reproducible_without_ranking(criteria_pilot):
    assert len(criteria_pilot["alternatives"]) == 14
    assert criteria_pilot["pair_conclusions"] == {"no_justified_preference": 105}
    assert json.dumps(criteria_pilot, ensure_ascii=False) == json.dumps(analysis._criteria_pilot(), ensure_ascii=False)
