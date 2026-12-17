
from unittest.mock import patch

from src.recommender.unified_support_parser import (
    extract_unified_support_requirement,
)


def test_conflicting_requirements_are_not_silently_accepted():
    multi_result = {
        "requirements": [
            {"sin": "Wrath", "amount": 2},
            {"sin": "Lust", "amount": 3},
        ],
        "activation_type": "owned",
        "logical_operator": "unknown",
    }

    simple_result = {
        "sin": "Pride",
        "amount": 4,
        "type": "res",
    }

    with (
        patch(
            "src.recommender.unified_support_parser."
            "extract_multi_sin_requirement",
            return_value=multi_result,
        ),
        patch(
            "src.recommender.unified_support_parser."
            "extract_support_requirement_from_html",
            return_value=simple_result,
        ),
    ):
        result = extract_unified_support_requirement(
            "<html></html>",
            "Test Passive",
        )

    assert result is not None

    assert result["parse_status"] == "needs_review"
    assert result["logical_operator"] == "unknown"
