
import pandas as pd
import pytest

from src.recommender.ml_status_features import (
    STATUS_FEATURE_NAMES,
    build_ml_status_features,
)

IDS = [f"id_{i}" for i in range(6)]


def sample_catalog():
    rows = []

    for i in range(6):
        rows.append({
            "id_code": f"id_{i}",
            "sinner": f"sinner_{i}",
            "skill_1_effect_tags": "",
            "skill_2_effect_tags": "",
            "skill_3_effect_tags": "",
        })

    rows[0]["skill_1_effect_tags"] = "Bleed; BLEED_COUNT"
    rows[0]["skill_2_effect_tags"] = "bleed"
    rows[1]["skill_1_effect_tags"] = "bleed_count"
    rows[2]["skill_1_effect_tags"] = "rupture;rupture_count"
    rows[3]["skill_3_effect_tags"] = "rupture"
    rows[4]["skill_1_effect_tags"] = "tremor_burst"
    rows[5]["skill_1_effect_tags"] = (
        "UNKNOWN_FROM_SOURCE"
    )

    return pd.DataFrame(rows)


def test_feature_values():
    result = build_ml_status_features(
        sample_catalog(), IDS
    )

    assert set(result) == set(STATUS_FEATURE_NAMES)
    assert len(result) == 11
    assert result["bleed_member_count"] == 1.0
    assert result["rupture_member_count"] == 2.0
    assert result["tremor_member_count"] == 0.0
    assert result["status_team_coverage"] == 2.0
    assert result["status_max_specialization"] == 2.0
    assert result["bleed_count_member_count"] == 2.0
    assert result["rupture_count_member_count"] == 1.0


def test_member_order_independence():
    catalog = sample_catalog()

    assert build_ml_status_features(
        catalog, IDS
    ) == build_ml_status_features(
        catalog, list(reversed(IDS))
    )


def test_duplicate_sinner_rejected():
    catalog = sample_catalog()
    catalog.loc[1, "sinner"] = "sinner_0"

    with pytest.raises(ValueError):
        build_ml_status_features(catalog, IDS)


def test_unknown_identity_rejected():
    with pytest.raises(ValueError):
        build_ml_status_features(
            sample_catalog(), IDS[:5] + ["unknown"]
        )


def test_missing_column_rejected():
    catalog = sample_catalog().drop(
        columns=["skill_2_effect_tags"]
    )

    with pytest.raises(ValueError):
        build_ml_status_features(catalog, IDS)


def test_duplicate_identity_rejected():
    with pytest.raises(ValueError):
        build_ml_status_features(
            sample_catalog(), IDS[:5] + [IDS[0]]
        )


def test_unknown_source_is_not_a_status():
    catalog = sample_catalog()

    for number in (1, 2, 3):
        catalog[f"skill_{number}_effect_tags"] = (
            "UNKNOWN_FROM_SOURCE"
        )

    result = build_ml_status_features(catalog, IDS)

    assert result["status_team_coverage"] == 0.0
    assert result["status_max_specialization"] == 0.0
