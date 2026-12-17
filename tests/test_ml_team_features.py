import pandas as pd
import pytest

from src.recommender.ml_team_features import (
    FEATURE_NAMES,
    build_ml_team_features,
)


def sample_catalog():
    rows = []

    for index in range(6):
        row = {
            "id_code": f"id_{index}",
            "sinner": f"sinner_{index}",
            "speed_min": 2 + index,
            "speed_max": 5 + index,
            "source_type": "should_not_be_used",
            "human_score": 5,
        }

        for skill in (1, 2, 3):
            row[f"skill_{skill}_sin"] = (
                "Wrath" if index % 2 == 0 else "Pride"
            )
            row[f"skill_{skill}_attack_type"] = (
                "Slash" if skill == 1 else "Pierce"
            )

        rows.append(row)

    return pd.DataFrame(rows)


IDS = [f"id_{i}" for i in range(6)]


def test_feature_values():
    result = build_ml_team_features(
        sample_catalog(), IDS
    )

    assert set(result) == set(FEATURE_NAMES)
    assert result["speed_min_mean"] == 4.5
    assert result["speed_max_mean"] == 7.5
    assert result["speed_min_team"] == 2.0
    assert result["speed_max_team"] == 10.0
    assert result["speed_range_mean"] == 3.0
    assert result["sin_unique_count"] == 2.0
    assert result["attack_type_unique_count"] == 2.0
    assert result["skill_slots_count"] == 18.0


def test_member_order_does_not_change_features():
    catalog = sample_catalog()

    assert build_ml_team_features(
        catalog, IDS
    ) == build_ml_team_features(
        catalog, list(reversed(IDS))
    )


def test_duplicate_sinner_rejected():
    catalog = sample_catalog()
    catalog.loc[1, "sinner"] = "sinner_0"

    with pytest.raises(ValueError):
        build_ml_team_features(catalog, IDS)


def test_unknown_identity_rejected():
    with pytest.raises(ValueError):
        build_ml_team_features(
            sample_catalog(),
            IDS[:5] + ["missing"],
        )


def test_invalid_speed_rejected():
    catalog = sample_catalog()
    catalog.loc[0, "speed_min"] = 12

    with pytest.raises(ValueError):
        build_ml_team_features(catalog, IDS)
def test_target_review_uses_frozen_families_and_reports_only_held_out_predictions():
    from scripts.prepare_review_668 import load_frozen
    from scripts.train_few_shot_team_ranker import _target_folds, evaluate_target_review
    from src.recommender.ml_team_features import TARGET_FEATURE_NAMES

    _, manifest = load_frozen()
    teams = manifest["families"]["family_by_team"]
    folds = _target_folds(teams)
    assert sorted(key for fold in folds for key in fold["test"]) == sorted(teams)
    for fold in folds:
        assert len(fold["test_families"]) == 2
        assert not ({teams[key] for key in fold["train"]} & set(fold["test_families"]))

    features = {key: dict.fromkeys(TARGET_FEATURE_NAMES, None) for key in teams}
    assert evaluate_target_review(features, teams, folds, {}, {})["status"] == "blocked"
    # Fixtures exercise evaluation control flow and never leave memory.
    ratings = {}
    for index, key in enumerate(sorted(teams)):
        ratings[key] = index % 5 + 1
        features[key][TARGET_FEATURE_NAMES[0]] = index % 3 if index % 4 else None
        features[key]["human_score"] = ratings[key]
    ratings[sorted(teams)[0]] = "insufficient_evidence"
    report = evaluate_target_review(features, teams, folds, ratings, ratings)
    assert report["status"] == "exploratory_grouped_cv"
    assert report["agreement"]["both_insufficient"] == 1
    assert report["agreement"]["linear_weighted_kappa"] == 1
    assert report["numeric_teams"] == 29
    assert all(len(pred) == 29 for pred in report["predictions"].values())
    assert report["metrics"]["DummyRegressor"]["pairwise_concordance_family_macro"] == 0.5
    for row in features.values():
        row.pop("human_score")
    assert report == evaluate_target_review(features, teams, folds, ratings, ratings)
    rated_test = next(key for key in folds[0]["test"] if isinstance(ratings[key], int))
    split_with_leak = [{**folds[0], "train": folds[0]["train"] + [rated_test]}, *folds[1:]]
    with pytest.raises(ValueError, match="family crosses"):
        evaluate_target_review(features, teams, split_with_leak, ratings, ratings)


def test_current_catalog_features_preserve_frozen_builds_and_unknowns():
    from scripts.audit_ml_readiness import target_review_preflight
    from scripts.prepare_review_668 import load_frozen
    from src.recommender.ml_team_features import build_target_team_features

    features, audit = target_review_preflight(*load_frozen())
    assert len(features) == 30
    assert audit["features"]["schema"] == "team_mechanics_v1"
    assert not audit["features"]["changed_ego_snapshot_slugs"]
    assert not audit["features"]["changed_identity_snapshot_slugs"]
    assert set(audit["features"]["review_card_ego_tier_exceptions"]) == {
        "92-faust", "4th-match-flame-rodion", "4th-match-flame-yi-sang",
    }
    assert audit["features"]["unknown_by_feature"]["ego_requirements_with_attack_affinity"] == 12
    assert audit["kt5"]["valid_policy_picks"] == 20
    assert audit["kt5"]["paired_choices_in_review_packet"] == 0
    model = {"schema_version": "team_mechanics_v1",
             "structure": {"active_count": 7, "support_count": 5, "distinct_sinners": 12,
                           "ego_equipment_status": "valid"},
             "equipped_ego_requirements": {"ego": {"affinity_coverage": {"wrath": "unknown"}}},
             "missing_entity_sources": ["unresolved"]}
    assert all(value is None for value in build_target_team_features(model, {}).values())
