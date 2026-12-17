import json

import pytest

from scripts.audit_ml_readiness import _similarity, _split_overlap, build_audit


@pytest.fixture(scope="module")
def audit():
    return build_audit()


def test_workbooks_and_csv_do_not_double_count_same_ratings(audit):
    human = audit["human_annotated"]
    assert human["rows"] == human["rated_rows"] == human["rating_matches_expert_field"] == 52
    assert human["source_csv_byte_identical"]
    queue = audit["expert_queue"]
    assert queue["rows"] == 70 and queue["rated_rows"] == 0
    [book] = [item for item in audit["workbooks"] if item["path"].endswith("/expert_team_labeling_queue.xlsx")]
    assert len(book["rated_team_ids_matching_five_identity_queue"]) == 4
    [selected] = [item for item in audit["workbooks"] if item["selected_by_importer"]]
    assert selected["csv_matching_ratings_by_queue_id"] == 52


def test_existing_split_leakage_and_grouped_preflight(audit):
    historical = audit["splits"]["historical_folds_reconstructed_on_current_csv"]
    crossing = {pair for fold in historical for pair in fold["exact_crossing"]}
    assert len(crossing) == 4
    assert ("source_team_009", "source_team_012") in crossing
    probe = audit["expert_training_feature_probe"]
    assert probe["actual_input_status"] == "available"
    assert probe["identical_human_score_in_feature_matrix"] == 0
    assert not probe["metadata_columns_in_feature_matrix"]
    preflight = audit["legacy_feature_and_fold_preflight"]
    assert preflight["accepted_rows"] == 41
    assert sum(preflight["groups_by_size"].values()) == 25
    assert len(preflight["folds"]) == 5
    assert all(not fold["exact_crossing"] and not fold["near_crossing"] for fold in preflight["folds"])
    assert sum(fold["test_low_rated_rows"] for fold in preflight["folds"]) == 1


def test_pilot_has_one_related_group_and_no_human_ratings(audit):
    assert audit["status_7_plus_5_ego"] == "blocked"
    pilot = audit["pilot_665"]
    assert pilot["shape_counts"] == {"7+5+3 E.G.O": 15}
    assert pilot["near_group_sizes"] == {15: 1}
    assert pilot["scored_as_human"] == 0
    assert pilot["unknown_poise_pairs_per_team"] == {31: 1, 32: 1, 33: 13}


def test_near_grouping_is_transitive_and_keeps_source_variants_together():
    teams = [{"team_id": name, "core_key": tuple(ids)} for name, ids in (
        ("a", "abcdef"), ("b", "abcdeg"), ("c", "abcdgh"), ("d", "ijklmn"),
    )]
    stats = _similarity(teams, shared_members=5, source_families={"c": "source", "d": "source"})
    assert stats["groups_by_size"] == {4: 1}
    assert _split_overlap(["a", "b"], ["c", "d"], stats)["near_crossing"] == [("b", "c")]


def test_audit_is_reproducible(audit):
    assert json.dumps(audit, sort_keys=True) == json.dumps(build_audit(), sort_keys=True)
