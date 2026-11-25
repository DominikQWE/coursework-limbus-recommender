"""
Numerical ML features derived from actual Identity data.

No source metadata, labels, or heuristic proxy scores
are used. A team consists of six distinct Sinners.
"""

import math
import pandas as pd


FEATURE_NAMES = (
    "speed_min_mean",
    "speed_max_mean",
    "speed_min_team",
    "speed_max_team",
    "speed_range_mean",
    "sin_unique_count",
    "attack_type_unique_count",
    "skill_slots_count",
)


def build_ml_team_features(
    catalog: pd.DataFrame,
    identity_ids: list[str],
) -> dict[str, float]:
    """Build deterministic numerical features for six Identities."""

    if len(identity_ids) != 6:
        raise ValueError("Exactly six Identity IDs required")

    if len(set(identity_ids)) != 6:
        raise ValueError("Duplicate Identity IDs are not allowed")

    required = {
        "id_code", "sinner", "speed_min", "speed_max",
    }

    for number in (1, 2, 3):
        required.add(f"skill_{number}_sin")
        required.add(f"skill_{number}_attack_type")

    missing = required - set(catalog.columns)

    if missing:
        raise ValueError(
            f"Missing catalog columns: {sorted(missing)}"
        )

    if catalog["id_code"].duplicated().any():
        raise ValueError("Catalog contains duplicate Identity IDs")

    indexed = catalog.set_index("id_code")

    absent = [
        identity_id
        for identity_id in identity_ids
        if identity_id not in indexed.index
    ]

    if absent:
        raise ValueError(
            f"Unknown Identity IDs: {absent}"
        )

    team = indexed.loc[identity_ids]

    sinners = team["sinner"].astype(str).str.strip()

    if sinners.eq("").any() or sinners.nunique() != 6:
        raise ValueError(
            "Team must contain six distinct known Sinners"
        )

    minimum = pd.to_numeric(
        team["speed_min"],
        errors="coerce",
    )

    maximum = pd.to_numeric(
        team["speed_max"],
        errors="coerce",
    )

    if (
        minimum.isna().any()
        or maximum.isna().any()
        or not all(
            math.isfinite(float(value))
            for value in list(minimum) + list(maximum)
        )
        or (minimum > maximum).any()
    ):
        raise ValueError("Invalid team Speed ranges")

    sins = set()
    attack_types = set()
    slots = 0

    for _, row in team.iterrows():
        for number in (1, 2, 3):
            sin = str(
                row[f"skill_{number}_sin"]
            ).strip().casefold()

            attack_type = str(
                row[f"skill_{number}_attack_type"]
            ).strip().casefold()

            if not sin or not attack_type:
                raise ValueError(
                    "Missing skill Sin or attack type"
                )

            sins.add(sin)
            attack_types.add(attack_type)
            slots += 1

    return {
        "speed_min_mean": float(minimum.mean()),
        "speed_max_mean": float(maximum.mean()),
        "speed_min_team": float(minimum.min()),
        "speed_max_team": float(maximum.max()),
        "speed_range_mean": float(
            (maximum - minimum).mean()
        ),
        "sin_unique_count": float(len(sins)),
        "attack_type_unique_count": float(
            len(attack_types)
        ),
        "skill_slots_count": float(slots),
    }
