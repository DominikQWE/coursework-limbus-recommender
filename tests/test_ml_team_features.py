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
