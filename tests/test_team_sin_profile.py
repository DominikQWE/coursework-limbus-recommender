import csv
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest

from src.data_import.limbusdeck_ego_parser import parse_ego_html
from src.data_import.limbusdeck_parser import parse_identity_file
from src.recommender.ego_recommender import (
    assess_ego_compatibility,
    assess_ego_equipment,
    assess_ego_resource_coverage,
)
from src.recommender.team_sin_profile import (
    estimate_team_sin_profile,
)


HOLLOW_FAUST_ROSTER = {
    "blade-lineage-mentor-meursault": "Meursault",
    "blade-lineage-salsu-faust": "Faust",
    "lcb-sinner-ryoshu": "Ryōshū",
    "lcb-sinner-ishmael": "Ishmael",
    "lcb-sinner-rodion": "Rodion",
    "lcb-sinner-outis": "Outis",
    "lcb-sinner-hong-lu": "Hong Lu",
}


def make_identity(number, sin="Lust"):
    return {
        "id_code": f"test_identity_{number}",
        "sinner": f"Test Sinner {number}",
        "skill_1_sin": sin,
        "skill_1_copies": "3",
        "skill_2_sin": sin,
        "skill_2_copies": "2",
        "skill_3_sin": sin,
        "skill_3_copies": "1",
    }


def test_team_profile_all_lust():
    team = [
        make_identity(number)
        for number in range(7)
    ]

    result = estimate_team_sin_profile(team)

    assert result["identity_count"] == 7
    assert result["total_skill_copies"] == 42
    assert result["sin_counts"]["Lust"] == 42
    assert result["sin_distribution"]["Lust"] == 1.0
    assert (
        result["expected_sin_per_seven_skills"]["Lust"]
        == 7.0
    )


def test_team_profile_mixed_sins():
    sins = [
        "Wrath",
        "Lust",
        "Sloth",
        "Gluttony",
        "Gloom",
        "Pride",
        "Envy",
    ]

    team = [
        make_identity(number, sin)
        for number, sin in enumerate(sins)
    ]

    result = estimate_team_sin_profile(team)

    assert result["total_skill_copies"] == 42

    for sin in sins:
        assert result["sin_counts"][sin] == 6
        assert abs(
            result["sin_distribution"][sin] - 1 / 7
        ) < 0.00001


def test_team_requires_seven_identities():
    team = [
        make_identity(number)
        for number in range(6)
    ]

    with pytest.raises(ValueError):
        estimate_team_sin_profile(team)


def test_duplicate_sinners_rejected():
    team = [
        make_identity(number)
        for number in range(7)
    ]

    team[1]["sinner"] = team[0]["sinner"]

    with pytest.raises(ValueError):
        estimate_team_sin_profile(team)


def test_invalid_skill_data_rejected():
    team = [
        make_identity(number)
        for number in range(7)
    ]

    team[0]["skill_1_copies"] = "UNKNOWN"

    with pytest.raises(ValueError):
        estimate_team_sin_profile(team)


@pytest.fixture
def ego_coverage_inputs():
    roster = {f"identity-{n}": f"Sinner {n}" for n in range(7)}
    snapshots = {
        slug: {"skills": [{"slot": slot, "sin": "Lust"} for slot in (1, 2, 3)]}
        for slug in roster
    }
    for slug, sin in (("identity-0", "Gloom"), ("identity-1", "Pride")):
        snapshots[slug]["skills"][0]["sin"] = sin
    ego_record = {
        "source_slug": "test-ego",
        "parsed": {
            "resource_cost": {"gloom": 2, "pride": 4, "envy": 2},
            "source_standard": {"target_threadspin": 4, "threadspin_iv_verified": False},
            "mechanics_verified": False,
        },
    }
    return {
        "identity_snapshots": snapshots,
        "active_sinners_by_slug": roster,
        "ego_record": ego_record,
    }


def test_ego_resource_coverage_compares_affinities_without_inferring_stock(ego_coverage_inputs):
    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert report["team"]["attack_sin_coverage_complete"] is True
    assert report["team"]["sin_coverage"]["lust"] == "present"
    assert report["team"]["scope"] == "active_attack_skills_s1_s3"
    assert (
        report["team"]["source_coverage"]["basic_skills_s1_s3"]["sin_affinity_coverage"]
        == report["team"]["sin_coverage"]
    )
    assert report["required_sin_coverage"] == {"gloom": "present", "pride": "present", "envy": "absent"}
    assert report["ego"]["resource_cost"] == {"gloom": 2, "pride": 4, "envy": 2}
    assert report["ego"]["resource_cost_status"] == "candidate"
    assert report["actual_use"]["status"] == "unknown"
    assert "current_shared_sin_stock" in report["actual_use"]["required_context"]


def test_ego_resource_coverage_reports_defense_affinity_separately(ego_coverage_inputs):
    snapshot = ego_coverage_inputs["identity_snapshots"]["identity-0"]
    text = "Envy Overthrow Counter Base Power 8 [On Hit] Gain 2 Poise"
    snapshot.update(
        defense_skills=[{"name": "Overthrow", "text": text}],
        source_snapshot={"sha256": "test-snapshot"},
    )

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert report["required_sin_coverage"]["envy"] == "absent"
    sources = report["team"]["source_coverage"]
    assert sources["basic_skills_s1_s3"]["sin_affinity_coverage"]["envy"] == "absent"
    assert sources["defense_skills"]["sin_affinity_coverage"]["envy"] == "present"
    assert sources["defense_skills"]["sin_affinity_coverage"]["wrath"] == "unknown"
    assert sources["defense_skills"]["generation_status"] == "unknown"
    assert sources["defense_skills"]["rule_evidence"]["verification_status"] == "secondary_source"
    assert sources["other_sources"]["status"] == "unknown"
    identity = report["team"]["identities"][0]
    assert identity["defense_skills"] == [{
        "source_component_key": "identity-0:defense_skills:0",
        "name": "Overthrow",
        "sin": "envy",
        "source_sin": None,
        "source_text": text,
    }]
    assert identity["provenance"]["source_snapshot"]["sha256"] == "test-snapshot"
    assert report["resource_payment"]["current_sin_stock"] is None
    assert report["resource_payment"]["status"] == report["actual_use"]["status"] == "unknown"


def test_ego_resource_coverage_leaves_payment_unknown_even_with_all_required_affinities(ego_coverage_inputs):
    snapshots = ego_coverage_inputs["identity_snapshots"]
    snapshots["identity-2"]["skills"][0]["sin"] = "Envy"

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert set(report["required_sin_coverage"].values()) == {"present"}
    assert report["resource_payment"] == {
        "status": "unknown", "current_sin_stock": None,
        "reason": "confirmed_cost_and_current_stock_required",
    }
    assert report["actual_use"]["status"] == "unknown"


@pytest.mark.parametrize(
    ("card_data", "expected_sin"),
    [
        ({}, None),
        ({"text": "Overthrow Counter Base Power 8 [On Hit] Gain Envy"}, None),
        ({"text": "Envy Pride Overthrow Counter Base Power 8"}, None),
        ({"text": "Envy Overthrow Counter Base Power 8", "sin": "Pride"}, None),
        ({"text": "Envy Overthrow Counter Base Power 8", "sin": "Envy"}, "envy"),
    ],
)
def test_ego_resource_coverage_handles_missing_and_ambiguous_defense_affinities(
    ego_coverage_inputs, card_data, expected_sin
):
    snapshot = ego_coverage_inputs["identity_snapshots"]["identity-0"]
    snapshot["defense_skills"] = [{"name": "Overthrow", **card_data}]

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    (card,) = report["team"]["identities"][0]["defense_skills"]
    assert card["sin"] == expected_sin
    assert card["source_text"] == card_data.get("text")
    assert card["source_sin"] == card_data.get("sin")
    defense = report["team"]["source_coverage"]["defense_skills"]
    assert defense["sin_affinity_coverage"]["envy"] == ("present" if expected_sin else "unknown")
    assert defense["generation_status"] == "unknown"


@pytest.mark.parametrize("incomplete", ["missing_snapshot", "missing_sin", "duplicate_slot", "needs_review"])
def test_ego_resource_coverage_keeps_unseen_sin_unknown_with_incomplete_data(ego_coverage_inputs, incomplete):
    snapshots = ego_coverage_inputs["identity_snapshots"]
    snapshot = snapshots["identity-2"]
    if incomplete == "missing_snapshot":
        del snapshots["identity-2"]
    elif incomplete == "missing_sin":
        snapshot["skills"][0]["sin"] = "UNKNOWN_FROM_SOURCE"
    elif incomplete == "duplicate_slot":
        snapshot["skills"].append({"slot": 1, "sin": "Envy"})
    else:
        snapshot["status"] = "needs_review"

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert report["team"]["attack_sin_coverage_complete"] is False
    assert report["required_sin_coverage"] == {"gloom": "present", "pride": "present", "envy": "unknown"}
    if incomplete == "duplicate_slot":
        evidence = report["team"]["identities"][2]["skills"][0]
        assert evidence["sin"] is None
        assert {skill["sin"] for skill in evidence["source_skills"]} == {"Lust", "Envy"}


@pytest.mark.parametrize("cost", [None, {}, {"pride": None}, {"pride": True}, {"gloom": 2, "unknown": 1}])
def test_ego_resource_coverage_preserves_unusable_cost_as_unknown(ego_coverage_inputs, cost):
    ego_coverage_inputs["ego_record"]["parsed"]["resource_cost"] = cost

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert report["ego"]["resource_cost"] is None
    assert report["ego"]["resource_cost_status"] == "unknown"
    assert report["ego"]["provenance"]["reported_resource_cost"] == cost
    assert report["required_sin_coverage"] is None
    assert report["team"]["sin_coverage"]["pride"] == "present"
    assert report["resource_payment"] == {
        "status": "unknown", "current_sin_stock": None, "reason": "cost_unavailable",
    }


def test_ego_resource_coverage_preserves_conflicting_cost_evidence(ego_coverage_inputs):
    ego_record = ego_coverage_inputs["ego_record"]
    ego_record["collection_issues"] = ["resource_cost_index_mismatch"]

    report = assess_ego_resource_coverage(**ego_coverage_inputs)

    assert report["ego"]["resource_cost_status"] == "unknown"
    assert report["ego"]["provenance"]["collection_issues"] == ["resource_cost_index_mismatch"]
    assert report["ego"]["provenance"]["reported_resource_cost"] == ego_record["parsed"]["resource_cost"]


@pytest.mark.parametrize("roster_change", ["six_active", "duplicate_sinner"])
def test_ego_resource_coverage_reuses_seven_sinner_validation(ego_coverage_inputs, roster_change):
    roster = ego_coverage_inputs["active_sinners_by_slug"]
    if roster_change == "six_active":
        del roster["identity-6"]
        error = "Exactly 7 active Identities"
    else:
        roster["identity-6"] = " sinner 0 "
        error = "7 different Sinners"

    with pytest.raises(ValueError, match=error):
        assess_ego_resource_coverage(**ego_coverage_inputs)


def test_hollow_faust_resource_coverage_from_local_limbusdeck():
    data = Path(__file__).resolve().parents[1] / "data"
    interim = data / "interim"
    staging = interim / "limbusdeck_ego_staging" / "run_20261121T111321468698Z_n117"
    roster = HOLLOW_FAUST_ROSTER
    identity_paths = {slug: interim / "limbusdeck_batch" / f"{slug}.json" for slug in roster}
    catalog_path = interim / "limbusdeck_ego_catalog_current.csv"
    ego_path = staging / "json" / "hollow-faust.json"
    html_path = staging / "html" / "hollow-faust.html"
    meursault_slug = "blade-lineage-mentor-meursault"
    identity_html = data / "external" / "limbusdeck" / "html" / f"{meursault_slug}.html"
    if not all(path.is_file() for path in (catalog_path, ego_path, html_path, identity_html, *identity_paths.values())):
        pytest.skip("Local Hollow Faust and Identity snapshots are unavailable")

    snapshots = {
        slug: json.loads(path.read_text(encoding="utf-8-sig")) for slug, path in identity_paths.items()
    }
    ego_record = json.loads(ego_path.read_text(encoding="utf-8-sig"))
    detail = parse_ego_html(html_path.read_bytes(), source_url=ego_record["parsed"]["source_url"])
    with catalog_path.open(encoding="utf-8-sig", newline="") as file:
        catalog_row = next(row for row in csv.DictReader(file) if row["source_slug"] == "hollow-faust")

    report = assess_ego_resource_coverage(snapshots, ego_record, active_sinners_by_slug=roster)

    assert catalog_row["sin_resource_cost_index"] == "gloom:2;pride:4;envy:2"
    assert report["ego"]["provenance"]["source_url"] == catalog_row["source_url"]
    assert report["ego"]["provenance"]["source_html_sha256"] == detail["source_html_sha256"]
    assert report["ego"]["resource_cost"] == detail["resource_cost"] == {"gloom": 2, "pride": 4, "envy": 2}
    assert report["ego"]["sinner"] == "Faust"
    assert report["ego"]["source_standard"]["threadspin_iv_verified"] is False
    assert report["ego"]["mechanics_verified"] is False
    assert report["team"]["sin_coverage"] == {
        "wrath": "present", "lust": "present", "sloth": "present", "gluttony": "present",
        "gloom": "present", "pride": "present", "envy": "absent",
    }
    assert report["required_sin_coverage"] == {"gloom": "present", "pride": "present", "envy": "absent"}
    defense = report["team"]["source_coverage"]["defense_skills"]
    assert defense["sin_affinity_coverage"]["envy"] == "present"
    assert defense["generation_status"] == "unknown"
    assert report["resource_payment"]["status"] == "unknown"
    assert report["actual_use"]["status"] == "unknown"
    meursault = report["team"]["identities"][0]
    overthrow = next(card for card in meursault["defense_skills"] if card["name"] == "Overthrow")
    assert overthrow["sin"] == "envy"
    assert overthrow["source_text"] == parse_identity_file(identity_html)["defense_skills"][0]["text"]
    assert (
        meursault["provenance"]["source_snapshot"]["sha256"]
        == hashlib.sha256(identity_html.read_bytes()).hexdigest()
    )
    faust = report["team"]["identities"][1]
    assert faust["provenance"]["source_snapshot"]["sha256"] == snapshots[faust["slug"]]["source_snapshot"]["sha256"]
    assert faust["skills"][2] == {
        "slot": 3, "sin": "gloom", "source_skills": [{"name": "Red Plum Blossoms Scatter", "sin": "Gloom"}],
    }
    from_detail = assess_ego_resource_coverage(snapshots, detail, active_sinners_by_slug=roster)
    assert from_detail["required_sin_coverage"] == report["required_sin_coverage"]
    equipment = assess_ego_equipment(
        [{"sinner": "Faust", "ego_record": ego_record}], active_sinners_by_slug=roster
    )
    assert equipment["status"] == "valid"
    assert equipment["assignments"][0]["provenance"]["source_standard"] == report["ego"]["source_standard"]


@pytest.fixture
def ego_equipment_assignment():
    return {
        "sinner": "Faust",
        "ego_record": {
            "source_slug": "hollow-faust",
            "index_metadata": {"sinner": "Faust", "grade": "WAW"},
            "parsed": {
                "source_url": "https://limbusdeck.com/en/database/egos/hollow-faust",
                "source_standard": {"target_threadspin": 4, "threadspin_iv_verified": False},
                "mechanics_verified": False,
            },
        },
    }


@pytest.mark.parametrize(
    ("assignee", "slot", "violation"),
    [("Faust", "waw", None), ("Meursault", "WAW", "owner_mismatch"),
     ("Faust", "HE", "grade_slot_mismatch")],
)
def test_ego_equipment_checks_owner_and_slot(ego_equipment_assignment, assignee, slot, violation):
    ego_equipment_assignment.update(sinner=assignee, slot=slot)
    report = assess_ego_equipment([ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    (row,) = report["assignments"]
    assert report["status"] == row["status"] == ("invalid" if violation else "valid")
    assert row["owner"] == "faust"
    assert row["grade"] == "WAW"
    assert row["violations"] == ([violation] if violation else [])
    assert row["unknown"] == []
    assert report["player_availability"] == "unknown"
    assert report["rules"]["mandatory_base_ego"] == "unknown"


def test_ego_equipment_requires_the_owner_in_the_active_team(ego_equipment_assignment):
    roster = dict(HOLLOW_FAUST_ROSTER)
    del roster["blade-lineage-salsu-faust"]
    roster["lcb-sinner-gregor"] = "Gregor"

    report = assess_ego_equipment([ego_equipment_assignment], active_sinners_by_slug=roster)

    assert report["status"] == "invalid"
    (row,) = report["assignments"]
    assert row["active_identity_slug"] is None
    assert "owner_not_active" in row["violations"]


@pytest.mark.parametrize(
    ("index_changes", "detail_changes", "assignment_changes", "unknown_reason"),
    [
        ({"sinner": "UNKNOWN_FROM_SOURCE"}, {}, {}, "owner_unknown_or_conflicting"),
        ({"sinner": "Faust / Meursault"}, {}, {}, "owner_unknown_or_conflicting"),
        ({}, {"sinner": "Meursault"}, {}, "owner_unknown_or_conflicting"),
        ({"grade": None}, {}, {"slot": "WAW"}, "grade_unknown_or_conflicting"),
        ({}, {"grade": "HE"}, {}, "grade_unknown_or_conflicting"),
        ({}, {}, {"slot": "WAW or HE"}, "slot_unknown"),
        ({}, {}, {"sinner": None}, "assignee_unknown"),
    ],
)
def test_ego_equipment_keeps_incomplete_and_conflicting_fields_unknown(
    ego_equipment_assignment, index_changes, detail_changes, assignment_changes, unknown_reason
):
    record = ego_equipment_assignment["ego_record"]
    record["index_metadata"].update(index_changes)
    record["parsed"].update(detail_changes)
    ego_equipment_assignment.update(assignment_changes)

    report = assess_ego_equipment([ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    assert report["status"] == "unknown"
    (row,) = report["assignments"]
    assert unknown_reason in row["unknown"]
    assert row["violations"] == []
    assert row["provenance"]["owner_labels"]["index"] == record["index_metadata"]["sinner"]
    assert row["provenance"]["grade_labels"]["detail"] == record["parsed"].get("grade")


def test_ego_equipment_reuses_roster_validation_for_ryoshu_aliases(ego_equipment_assignment):
    roster = {**HOLLOW_FAUST_ROSTER, "lcb-sinner-hong-lu": "Ryoshu"}

    with pytest.raises(ValueError, match="7 different Sinners"):
        assess_ego_equipment([ego_equipment_assignment], active_sinners_by_slug=roster)


def test_ego_equipment_keeps_unmatched_index_and_detail_unknown(ego_equipment_assignment):
    ego_equipment_assignment["ego_record"]["collection_issues"] = ["index_name_mismatch"]

    report = assess_ego_equipment([ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    assert report["status"] == "unknown"
    (row,) = report["assignments"]
    assert row["owner"] is row["grade"] is None
    assert row["provenance"]["collection_issues"] == ["index_name_mismatch"]


def test_ego_equipment_accepts_legacy_grade_and_ignores_sin_stock(ego_equipment_assignment):
    assignment = {
        "sinner": "Faust",
        "ego_record": {
            "ego_id_code": "faust_zayin_representation_emitter",
            "sinner": "Faust",
            "ego_risk_level": "ZAYIN",
            "ego_slot": "ZAYIN",
            "is_verified": False,
        },
    }
    before = assess_ego_equipment(
        [ego_equipment_assignment, assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER
    )
    with_sin_stock = deepcopy(ego_equipment_assignment)
    with_sin_stock["ego_record"]["parsed"]["resource_cost"] = {"envy": 2}
    with_sin_stock["ego_record"]["current_sin_stock"] = {"envy": 0}

    after = assess_ego_equipment([with_sin_stock, assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    assert before == after
    assert after["status"] == "valid"
    assert after["slot_conflicts"] == []
    assert after["assignments"][1]["slot"] == "ZAYIN"


def test_ego_equipment_conflict_uses_real_faust_waw_records():
    interim = Path(__file__).resolve().parents[1] / "data" / "interim"
    staging = interim / "limbusdeck_ego_staging" / "run_20261121T111321468698Z_n117"
    slugs = ("hollow-faust", "everlasting-faust", "representation-emitter-faust", "hollow-meursault")
    catalog_path = interim / "limbusdeck_ego_catalog_current.csv"
    paths = {slug: staging / "json" / f"{slug}.json" for slug in slugs}
    if not all(path.is_file() for path in (catalog_path, *paths.values())):
        pytest.skip("Local Faust E.G.O snapshots are unavailable")
    with catalog_path.open(encoding="utf-8-sig", newline="") as file:
        catalog_rows = {row["source_slug"]: row for row in csv.DictReader(file) if row["source_slug"] in slugs}
    records = {slug: json.loads(path.read_text(encoding="utf-8-sig")) for slug, path in paths.items()}
    assert all(records[slug]["index_metadata"]["grade"] == catalog_rows[slug]["grade"] for slug in slugs)
    hollow, everlasting, emitter = [{"sinner": "Faust", "ego_record": records[slug]} for slug in slugs[:3]]

    report = assess_ego_equipment([hollow, everlasting, emitter], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    assert report["status"] == "invalid"
    assert report["slot_conflicts"] == [{"sinner": "faust", "slot": "WAW", "assignment_indices": [0, 1]}]
    assert [row["status"] for row in report["assignments"]] == ["invalid", "invalid", "valid"]
    assert [row["violations"] for row in report["assignments"]] == [["slot_conflict"], ["slot_conflict"], []]
    for row, slug in zip(report["assignments"], slugs):
        source = row["provenance"]
        assert row["ego_id"] == slug
        assert source["source_url"] == catalog_rows[slug]["source_url"]
        assert source["source_html_sha256"] == records[slug]["parsed"]["source_html_sha256"]
        assert source["source_standard"]["threadspin_iv_verified"] is False

    separate_slots = assess_ego_equipment([hollow, emitter], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)
    assert separate_slots["status"] == "valid"
    wrong_owner = assess_ego_equipment(
        [{**hollow, "sinner": "Meursault"}], active_sinners_by_slug=HOLLOW_FAUST_ROSTER
    )
    assert wrong_owner["status"] == "invalid"
    assert wrong_owner["assignments"][0]["violations"] == ["owner_mismatch"]
    per_sinner_slots = assess_ego_equipment(
        [hollow, {"sinner": "Meursault", "ego_record": catalog_rows["hollow-meursault"]}],
        active_sinners_by_slug=HOLLOW_FAUST_ROSTER,
    )
    assert per_sinner_slots["status"] == "valid"
    assert per_sinner_slots["slot_conflicts"] == []


@pytest.fixture(scope="module")
def local_ego_compatibility_inputs():
    interim = Path(__file__).resolve().parents[1] / "data" / "interim"
    staging = interim / "limbusdeck_ego_staging" / "run_20261121T111321468698Z_n117" / "json"
    slugs = ("hollow-faust", "everlasting-faust", "representation-emitter-faust")
    ego_paths = {slug: staging / f"{slug}.json" for slug in slugs}
    identity_paths = {
        slug: interim / "limbusdeck_batch" / f"{slug}.json" for slug in HOLLOW_FAUST_ROSTER
    }
    if not all(path.is_file() for path in (*ego_paths.values(), *identity_paths.values())):
        pytest.skip("Local E.G.O or Identity snapshots are unavailable")
    identities = {slug: json.loads(path.read_text(encoding="utf-8-sig")) for slug, path in identity_paths.items()}
    egos = {slug: json.loads(path.read_text(encoding="utf-8-sig")) for slug, path in ego_paths.items()}
    return identities, egos


@pytest.mark.parametrize(
    ("slugs", "assignee", "violation"),
    [
        (("hollow-faust",), "Faust", None),
        (("hollow-faust",), "Meursault", "owner_mismatch"),
        (("hollow-faust", "everlasting-faust"), "Faust", "slot_conflict"),
        (("hollow-faust", "representation-emitter-faust"), "Faust", None),
    ],
    ids=["hollow-for-faust", "wrong-owner", "waw-conflict", "separate-slots"],
)
def test_ego_compatibility_composes_local_loadouts(local_ego_compatibility_inputs, slugs, assignee, violation):
    snapshots, egos = local_ego_compatibility_inputs
    assignments = [{"sinner": assignee, "ego_record": egos[slug]} for slug in slugs]
    roster = HOLLOW_FAUST_ROSTER

    profile = assess_ego_compatibility(snapshots, assignments, active_sinners_by_slug=roster)

    assert set(profile) == {"equipment", "resource_coverage"}
    equipment = profile["equipment"]
    assert equipment == assess_ego_equipment(assignments, active_sinners_by_slug=roster)
    assert equipment["status"] == ("invalid" if violation else "valid")
    assert equipment["player_availability"] == "unknown"
    assert bool(equipment["slot_conflicts"]) == (violation == "slot_conflict")
    assert [row["ego_id"] for row in equipment["assignments"]] == list(slugs)
    assert [row["violations"] for row in equipment["assignments"]] == [
        [violation] if violation else [] for _ in slugs
    ]

    for index, (coverage, slug) in enumerate(zip(profile["resource_coverage"], slugs, strict=True)):
        assert coverage == {
            "assignment_index": index,
            "report": assess_ego_resource_coverage(snapshots, egos[slug], active_sinners_by_slug=roster),
        }
        assert coverage["report"]["resource_payment"]["status"] == "unknown"
        assert coverage["report"]["actual_use"]["status"] == "unknown"
        assert coverage["report"]["ego"]["source_standard"]["threadspin_iv_verified"] is False

    hollow = profile["resource_coverage"][0]["report"]
    assert hollow["required_sin_coverage"] == {"gloom": "present", "pride": "present", "envy": "absent"}
    defense = hollow["team"]["source_coverage"]["defense_skills"]
    assert defense["sin_affinity_coverage"]["envy"] == "present"
    assert defense["generation_status"] == "unknown"
    meursault = hollow["team"]["identities"][0]
    overthrow = next(card for card in meursault["defense_skills"] if card["name"] == "Overthrow")
    assert overthrow["sin"] == "envy"
    assert overthrow["source_text"] in {card["text"] for card in snapshots[meursault["slug"]]["defense_skills"]}
    assert meursault["provenance"]["source_snapshot"] == snapshots[meursault["slug"]]["source_snapshot"]


@pytest.mark.parametrize(
    ("field", "reason"),
    [("sinner", "owner_unknown_or_conflicting"), ("grade", "grade_unknown_or_conflicting")],
)
def test_ego_compatibility_keeps_unknown_equipment_with_resource_evidence(ego_equipment_assignment, field, reason):
    record = ego_equipment_assignment["ego_record"]
    record["index_metadata"][field] = None
    record["parsed"]["resource_cost"] = {"envy": 2}

    profile = assess_ego_compatibility({}, [ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)

    assert profile["equipment"]["status"] == "unknown"
    assert reason in profile["equipment"]["assignments"][0]["unknown"]
    resources = profile["resource_coverage"][0]["report"]
    assert resources["ego"]["resource_cost_status"] == "candidate"
    assert resources["required_sin_coverage"] == {"envy": "unknown"}
    assert resources["resource_payment"]["status"] == "unknown"


def test_ego_compatibility_keeps_incomplete_cost_and_stock_separate(ego_equipment_assignment):
    record = ego_equipment_assignment["ego_record"]
    cost = {"gloom": 2, "envy": None}
    record["parsed"]["resource_cost"] = cost
    profile = assess_ego_compatibility({}, [ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER)
    record["current_sin_stock"] = {"gloom": 3, "envy": 0}
    with_stock_metadata = assess_ego_compatibility(
        {}, [ego_equipment_assignment], active_sinners_by_slug=HOLLOW_FAUST_ROSTER
    )

    assert profile["equipment"]["status"] == "valid"
    assert with_stock_metadata["equipment"] == profile["equipment"]
    resources = with_stock_metadata["resource_coverage"][0]["report"]
    assert resources["required_sin_coverage"] is None
    assert resources["ego"]["provenance"]["reported_resource_cost"] == cost
    assert resources["ego"]["resource_cost"] is None
    assert resources["resource_payment"]["current_sin_stock"] is None
    assert resources["resource_payment"]["status"] == "unknown"
