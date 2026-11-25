import hashlib
import json
from itertools import combinations

import pytest

from scripts import build_review_dataset_667 as review
from src.recommender.team_mechanical_analysis import _csv_rows, _load_identity_catalog


@pytest.fixture(scope="module")
def dataset():
    return review.build_dataset()


def test_cards_have_real_eligible_7_plus_5_and_ego(dataset):
    cards, manifest = dataset
    catalog = _load_identity_catalog(review.ROOT)
    ego_catalog = {row["source_slug"]: row for row in _csv_rows(review.ROOT / review.EGO_CATALOG)}
    indexed = {row["team_id"]: row["composition"] for row in manifest["teams"]}

    for card in cards["cards"]:
        composition = indexed[card["team_id"]]
        assert len(card["active"]) == 7 and len(card["support"]) == 5 and len(card["ego"]) == 3
        all_picks = card["active"] + card["support"]
        assert len({review.sinner_name_key(row["sinner"]) for row in all_picks}) == 12
        for identity in all_picks:
            resolved = catalog.resolve(identity["source_slug"])[1]
            assert resolved["id_code"] == identity["id_code"]
            assert catalog.mapped_ids[identity["id_code"]] == 1
            assert identity["source_slug"] in cards["identity_descriptions"]
        active_sinners = {review.sinner_name_key(row["sinner"]) for row in card["active"]}
        slot_keys = set()
        for assigned in card["ego"]:
            ego = ego_catalog[assigned["source_slug"]]
            owner = review.sinner_name_key(assigned["sinner"])
            assert owner in active_sinners and owner == review.sinner_name_key(ego["sinner"])
            assert assigned["slot"] == ego["grade"] and assigned["equipment_status"] == "valid"
            assert (owner, assigned["slot"]) not in slot_keys
            slot_keys.add((owner, assigned["slot"]))
            assert assigned["source_slug"] in cards["ego_descriptions"]
            assert assigned["snapshot"]["source_url"] == ego["source_url"]
            assert assigned["resource_payment"]["status"] == "unknown"
        assert card["account_availability"] == "unknown"
        assert sorted(row["id_code"] for row in card["active"]) == composition["active_ids"]
        assert sorted(row["id_code"] for row in card["support"]) == composition["support_ids"]
        assert sorted((review.sinner_name_key(row["sinner"]), row["slot"], row["source_slug"])
                      for row in card["ego"]) == composition["ego_assignments"]


def test_all_near_pairs_share_families_and_canonical_ids_are_unique(dataset):
    packet, manifest = dataset
    teams = manifest["teams"]
    assert manifest["counts"] == {"teams": 30, "families": 10, "exact_duplicate_teams": 0,
                                  "near_pairs": 30, "cross_family_near_pairs": 0}
    ids = [row["team_id"] for row in packet["cards"]]
    assert ids == sorted(set(ids)) and len(ids) == 30
    assert set(manifest["families"]["family_sizes"].values()) == {3}
    assert all(review._team_id(row["composition"]) == row["team_id"] for row in teams)
    for first, second in combinations(teams, 2):
        active_overlap = len(set(first["composition"]["active_ids"]) & set(second["composition"]["active_ids"]))
        full = [set(row["composition"]["active_ids"] + row["composition"]["support_ids"])
                for row in (first, second)]
        if active_overlap >= 5 or len(full[0] & full[1]) >= 10:
            assert first["family_id"] == second["family_id"]
    controls = [row for row in teams if row["channel"] == "pilot_665_control"]
    assert len(controls) == 3 and len({row["family_id"] for row in controls}) == 1
    assert len(manifest["sampling"]["active_sinner_partitions"]) == 10


def test_grouping_stable_under_input_order_and_non_membership_metadata(dataset):
    _, manifest = dataset
    teams = manifest["teams"]
    with_metadata = [{**team, "pending_annotation_reference": object()} for team in reversed(teams)]
    assert review._families(with_metadata) == manifest["families"]


def test_identity_and_ego_permutations_keep_team_id(dataset):
    packet, _ = dataset
    card = packet["cards"][0]

    def analysis_view(reverse):
        active, support, ego = (list(reversed(card[key])) if reverse else card[key]
                                for key in ("active", "support", "ego"))
        assignments = [{"assigned_sinner": row["sinner"], "slot": row["slot"], "ego_id": row["source_slug"]}
                       for row in ego]
        return {"roster": {"active": active, "support": support}, "ego": {"equipment": {"assignments": assignments}}}

    assert review._team_id(review._canon(analysis_view(False))) == card["team_id"]
    assert review._team_id(review._canon(analysis_view(True))) == card["team_id"]


def test_only_public_evidence_is_exported_and_sources_are_evaluation_only(dataset):
    packet, manifest = dataset
    payload = review._json_bytes(packet).decode()
    for key in ("team_score", "legacy_score", "legacy_baseline", "team_rank", "human_score", "expert_rating",
                "predicted_human_score", "family_id", "channel", "sampling_group", "seed"):
        assert f'"{key}"' not in payload
    assert all(card["sin"]["current_shared_stock"] is None for card in packet["cards"])
    assert manifest["usage"] == "evaluation_only"
    assert review.OUTPUT.parts[:2] == ("data", "evaluation")
    assert {entry["path"] for entry in manifest["sources"]} == {
        path.as_posix() for path in (review.PILOT_665, review.IDENTITY_SEED, review.IDENTITY_MAPPING,
                                     review.PLAYABILITY, review.IDENTITY_EVIDENCE, review.SUPPORT_IMPORT,
                                     review.EGO_CATALOG, review.EGO_EVIDENCE)
    }


def test_frozen_files_reproduce_byte_for_byte_and_writer_refuses_overwrite(dataset, tmp_path):
    packet, manifest = dataset
    output = tmp_path / "review"
    review.write_dataset(output, packet, manifest)
    for name in ("reviewer_cards.json", "manifest.json"):
        assert (output / name).read_bytes() == (review.ROOT / review.OUTPUT / name).read_bytes()
    actual = (output / "reviewer_cards.json").read_bytes()
    assert hashlib.sha256(actual).hexdigest() == manifest["reviewer_cards_sha256"]
    assert json.loads(actual)["packet_id"] == manifest["packet_id"]
    with pytest.raises(FileExistsError, match="Frozen evaluation directory"):
        review.write_dataset(output, packet, manifest)
    assert (output / "reviewer_cards.json").read_bytes() == actual
