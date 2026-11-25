import pytest

from src.recommender.support_fastest_ally import (
    assess_fastest_ally,
)


def test_guaranteed_unique_fastest():
    ranges = {
        "ally_a": (6, 8),
        "ally_b": (2, 5),
        "ally_c": (3, 4),
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "guaranteed_unique"
    assert result["can_be_fastest"] is True


def test_possibly_fastest():
    ranges = {
        "ally_a": (3, 7),
        "ally_b": (4, 6),
        "ally_c": (2, 5),
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "possible"
    assert result["can_be_fastest"] is True


def test_impossible_to_be_fastest():
    ranges = {
        "ally_a": (2, 4),
        "ally_b": (5, 7),
        "ally_c": (3, 6),
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "impossible"
    assert result["can_be_fastest"] is False


def test_speed_tie_not_guaranteed_unique():
    ranges = {
        "ally_a": (6, 6),
        "ally_b": (6, 6),
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "possible"
    assert result["can_be_fastest"] is True


def test_missing_other_ally_speed_unknown():
    ranges = {
        "ally_a": (4, 7),
        "ally_b": None,
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "unknown"
    assert result["can_be_fastest"] is None


def test_missing_target_identity_rejected():
    with pytest.raises(ValueError):
        assess_fastest_ally(
            "missing_identity",
            {"ally_a": (3, 7)},
        )


def test_invalid_range_rejected():
    with pytest.raises(ValueError):
        assess_fastest_ally(
            "ally_a",
            {
                "ally_a": (7, 3),
                "ally_b": (2, 5),
            },
        )


def test_equal_maximum_not_automatically_impossible():
    ranges = {
        "ally_a": (3, 6),
        "ally_b": (6, 8),
    }

    result = assess_fastest_ally(
        "ally_a", ranges
    )

    assert result["status"] == "possible"
    assert result["can_be_fastest"] is True


def test_input_dictionary_not_modified():
    ranges = {
        "ally_a": (4, 7),
        "ally_b": (3, 6),
    }
    original = ranges.copy()

    assess_fastest_ally("ally_a", ranges)

    assert ranges == original
