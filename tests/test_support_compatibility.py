
from src.recommender.support_compatibility import (
    estimate_support_compatibility,
)


def test_high_compatibility():
    result = estimate_support_compatibility(
        requirements=[
            {"sin": "Lust", "amount": 3}
        ],
        activation_type="owned",
        logical_operator="single",
        team_sin_distribution={"Lust": 0.5},
    )

    assert result["score"] == 1.0


def test_low_compatibility():
    result = estimate_support_compatibility(
        requirements=[
            {"sin": "Wrath", "amount": 5}
        ],
        activation_type="owned",
        logical_operator="single",
        team_sin_distribution={"Wrath": 0.1},
    )

    assert result["score"] == 0.14


def test_resonance_is_estimated_not_confirmed():
    result = estimate_support_compatibility(
        requirements=[
            {"sin": "Pride", "amount": 3}
        ],
        activation_type="res",
        logical_operator="single",
        team_sin_distribution={"Pride": 0.3},
    )

    assert result["status"] == "estimated"
    assert result["score"] == 0.7


def test_unknown_complex_requirement():
    result = estimate_support_compatibility(
        requirements=[
            {"sin": "Lust", "amount": 1},
            {"sin": "Envy", "amount": 2},
        ],
        activation_type="owned",
        logical_operator="unknown",
        team_sin_distribution={
            "Lust": 0.3,
            "Envy": 0.4,
        },
    )

    assert result["score"] is None
    assert result["status"] == "unknown"


def test_missing_sin_produces_zero_score():
    result = estimate_support_compatibility(
        requirements=[
            {"sin": "Gloom", "amount": 4}
        ],
        activation_type="owned",
        logical_operator="single",
        team_sin_distribution={"Lust": 1.0},
    )

    assert result["score"] == 0.0
