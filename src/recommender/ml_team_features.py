"""
Numerical ML features from Identity data and team mechanics.
"""

import math
import pandas as pd

from src.mechanics.team_interactions import SCHEMA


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


TARGET_FEATURE_NAMES = (
    "observed_count_paths", "observed_potency_paths", "observed_same_target_paths",
    "observed_support_paths", "observed_ego_paths",
    "ego_requirements_with_attack_affinity", "ego_requirements_without_attack_affinity",
)


def build_target_team_features(model: dict, capabilities: dict, *, tier_conflicts=()) -> dict[str, int | None]:
    """Project observed conditional paths and S1–S3 coverage into a fixed feature schema."""
    if model["schema_version"] != SCHEMA:
        raise ValueError("Expected team_mechanics_v1")
    structure = model["structure"]
    if (structure["active_count"], structure["support_count"], structure["distinct_sinners"]) != (7, 5, 12):
        raise ValueError("Expected 7 active and 5 support Identity for 12 distinct Sinners")
    requirements = model["equipped_ego_requirements"]
    if structure["ego_equipment_status"] != "valid" or not requirements:
        raise ValueError("Expected a valid E.G.O. loadout")

    links = tuple(capabilities.values())
    coverage = [row["affinity_coverage"] if slug not in tier_conflicts else None
                for slug, row in requirements.items()]
    known_affinities = all(row and set(row.values()) <= {"present", "absent"} for row in coverage)
    conditions = (
        (row["unit"] == "count" for row in links),
        (row["unit"] == "potency" for row in links),
        (row["requires_same_target"] for row in links),
        (row["supplier"]["role"] == "support" for row in links),
        (any(row[endpoint]["source"]["source_entity_type"].startswith("ego_")
             for endpoint in ("supplier", "consumer")) for row in links),
    )
    path_counts = (None,) * len(conditions) if model["missing_entity_sources"] else tuple(map(sum, conditions))
    affinity_counts = tuple(
        sum(value == status for row in coverage for value in row.values()) if known_affinities else None
        for status in ("present", "absent")
    )
    return dict(zip(TARGET_FEATURE_NAMES, path_counts + affinity_counts, strict=True))
