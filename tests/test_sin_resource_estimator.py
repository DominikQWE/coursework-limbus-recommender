
import pytest

from src.recommender.sin_resource_estimator import (
    estimate_identity_sin_distribution,
)


def sample_identity():
    return {
        "id_code": "test_faust",
        "skill_1_sin": "Envy",
        "skill_1_copies": "3",
        "skill_2_sin": "Lust",
        "skill_2_copies": "2",
        "skill_3_sin": "Gloom",
        "skill_3_copies": "1",
    }


def test_correct_skill_counts():
    result = estimate_identity_sin_distribution(
        sample_identity()
    )

    assert result["total_skill_copies"] == 6
    assert result["sin_counts"]["Envy"] == 3
    assert result["sin_counts"]["Lust"] == 2
    assert result["sin_counts"]["Gloom"] == 1


def test_correct_distribution():
    result = estimate_identity_sin_distribution(
        sample_identity()
    )

    assert result["sin_distribution"]["Envy"] == 0.5
    assert abs(
        result["sin_distribution"]["Lust"] - 1 / 3
    ) < 0.00001


def test_invalid_sin():
    identity = sample_identity()
    identity["skill_1_sin"] = "Unknown"

    with pytest.raises(ValueError):
        estimate_identity_sin_distribution(identity)


def test_invalid_skill_count():
    identity = sample_identity()
    identity["skill_1_copies"] = "4"

    with pytest.raises(ValueError):
        estimate_identity_sin_distribution(identity)


def test_missing_skill_data():
    identity = sample_identity()
    del identity["skill_2_copies"]

    with pytest.raises(ValueError):
        estimate_identity_sin_distribution(identity)
