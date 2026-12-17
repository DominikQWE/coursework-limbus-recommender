import pandas as pd
import pytest

from src.recommender.identity_speed_lookup import (
    get_identity_speed_range,
)


def make_catalog():
    return pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": 3,
            "speed_max": 7,
        },
        {
            "id_code": "identity_b",
            "speed_min": 4,
            "speed_max": 6,
        },
    ])


def test_existing_identity_speed():
    result = get_identity_speed_range(
        make_catalog(),
        "identity_a",
    )
    assert result == (3, 7)


def test_second_identity_speed():
    result = get_identity_speed_range(
        make_catalog(),
        "identity_b",
    )
    assert result == (4, 6)


def test_missing_identity_returns_none():
    result = get_identity_speed_range(
        make_catalog(),
        "unknown_identity",
    )
    assert result is None


def test_duplicate_identity_rejected():
    df = pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": 3,
            "speed_max": 7,
        },
        {
            "id_code": "identity_a",
            "speed_min": 4,
            "speed_max": 6,
        },
    ])

    with pytest.raises(ValueError):
        get_identity_speed_range(
            df,
            "identity_a",
        )


def test_invalid_speed_range_rejected():
    df = pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": 8,
            "speed_max": 4,
        },
    ])

    with pytest.raises(ValueError):
        get_identity_speed_range(
            df,
            "identity_a",
        )


def test_missing_speed_value_rejected():
    df = pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": None,
            "speed_max": 7,
        },
    ])

    with pytest.raises(ValueError):
        get_identity_speed_range(
            df,
            "identity_a",
        )


def test_noninteger_speed_rejected():
    df = pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": 3.5,
            "speed_max": 7,
        },
    ])

    with pytest.raises(ValueError):
        get_identity_speed_range(
            df,
            "identity_a",
        )


def test_string_speed_values_supported():
    df = pd.DataFrame([
        {
            "id_code": "identity_a",
            "speed_min": "4",
            "speed_max": "8",
        },
    ])

    assert get_identity_speed_range(
        df, "identity_a"
    ) == (4, 8)


def test_catalog_not_modified():
    df = make_catalog()
    original = df.copy(deep=True)

    get_identity_speed_range(
        df,
        "identity_a",
    )

    pd.testing.assert_frame_equal(
        df,
        original,
    )
