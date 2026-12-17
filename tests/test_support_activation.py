
from src.recommender.support_activation import (
    evaluate_support_activation,
)


def test_owned_active():
    result = evaluate_support_activation(
        requirements=[
            {"sin": "Lust", "amount": 4}
        ],
        activation_type="owned",
        logical_operator="single",
        owned_resources={"Lust": 5},
    )

    assert result["status"] == "active"


def test_owned_inactive():
    result = evaluate_support_activation(
        requirements=[
            {"sin": "Lust", "amount": 4}
        ],
        activation_type="owned",
        logical_operator="single",
        owned_resources={"Lust": 2},
    )

    assert result["status"] == "inactive"


def test_resonance_unknown():
    result = evaluate_support_activation(
        requirements=[
            {"sin": "Pride", "amount": 3}
        ],
        activation_type="res",
        logical_operator="single",
        owned_resources={"Pride": 10},
    )

    assert result["status"] == "unknown"


def test_complex_unknown():
    result = evaluate_support_activation(
        requirements=[
            {"sin": "Lust", "amount": 1},
            {"sin": "Envy", "amount": 2},
        ],
        activation_type="owned",
        logical_operator="unknown",
        owned_resources={
            "Lust": 5,
            "Envy": 5,
        },
    )

    assert result["status"] == "unknown"


def test_owned_missing_resources():
    result = evaluate_support_activation(
        requirements=[
            {"sin": "Gloom", "amount": 3}
        ],
        activation_type="owned",
        logical_operator="single",
    )

    assert result["status"] == "unknown"
