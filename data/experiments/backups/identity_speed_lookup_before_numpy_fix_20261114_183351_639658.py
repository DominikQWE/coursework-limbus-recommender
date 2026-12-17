"""
Retrieve base Speed ranges for Identity records.

This module does not estimate actual Speed in combat.
It only reads catalog characteristics.
"""

import math
import re

import pandas as pd


def _parse_speed(value, field_name):
    """
    Convert a catalog Speed value into a nonnegative int.

    Accept integers, integral floats and integer strings.
    Reject missing, fractional and invalid values.
    """

    if value is None or isinstance(value, bool):
        raise ValueError(
            f"Invalid {field_name}: {value!r}"
        )

    try:
        if pd.isna(value):
            raise ValueError(
                f"Missing {field_name}"
            )
    except (TypeError, ValueError):
        # Non-scalar values are invalid.
        raise ValueError(
            f"Invalid {field_name}: {value!r}"
        )

    if isinstance(value, str):
        text = value.strip()

        if not re.fullmatch(r"[0-9]+", text):
            raise ValueError(
                f"Invalid {field_name}: {value!r}"
            )

        number = int(text)

    elif isinstance(value, (int, float)):
        if not math.isfinite(value):
            raise ValueError(
                f"Invalid {field_name}: {value!r}"
            )

        if not float(value).is_integer():
            raise ValueError(
                f"Noninteger {field_name}: {value!r}"
            )

        number = int(value)

    else:
        raise ValueError(
            f"Invalid {field_name}: {value!r}"
        )

    if number < 0:
        raise ValueError(
            f"Negative {field_name}: {number}"
        )

    return number


def get_identity_speed_range(
    catalog: pd.DataFrame,
    identity_id: str,
) -> tuple[int, int] | None:
    """
    Return (speed_min, speed_max) for one Identity.

    Return None when the Identity is absent.
    Raise ValueError for invalid or duplicate records.

    The input DataFrame is never modified.
    """

    if not isinstance(catalog, pd.DataFrame):
        raise TypeError(
            "catalog must be a pandas DataFrame"
        )

    required_columns = {
        "id_code",
        "speed_min",
        "speed_max",
    }

    missing_columns = required_columns - set(
        catalog.columns
    )

    if missing_columns:
        raise ValueError(
            "Missing columns: "
            + ", ".join(sorted(missing_columns))
        )

    if not isinstance(identity_id, str):
        raise TypeError(
            "identity_id must be a string"
        )

    matches = catalog.loc[
        catalog["id_code"] == identity_id
    ]

    if matches.empty:
        return None

    if len(matches) != 1:
        raise ValueError(
            f"Duplicate Identity ID: {identity_id}"
        )

    row = matches.iloc[0]

    speed_min = _parse_speed(
        row["speed_min"],
        "speed_min",
    )

    speed_max = _parse_speed(
        row["speed_max"],
        "speed_max",
    )

    if speed_min > speed_max:
        raise ValueError(
            "speed_min cannot exceed speed_max"
        )

    return (speed_min, speed_max)
