
"""Exact skill-tag features for six-Identity teams."""

import pandas as pd

STATUSES = (
    "bleed",
    "burn",
    "sinking",
    "rupture",
    "tremor",
    "poise",
    "charge",
)

STATUS_FEATURE_NAMES = tuple(
    f"{status}_member_count"
    for status in STATUSES
) + (
    "status_team_coverage",
    "status_max_specialization",
    "bleed_count_member_count",
    "rupture_count_member_count",
)

TAG_COLUMNS = tuple(
    f"skill_{number}_effect_tags"
    for number in (1, 2, 3)
)


def exact_tokens(value):
    """Parse semicolon-separated tags without substring matches."""
    if pd.isna(value):
        return set()

    return {
        token.strip().casefold()
        for token in str(value).split(";")
        if token.strip()
    }


def build_ml_status_features(catalog, identity_ids):
    """Count explicitly tagged mechanics across six distinct Sinners."""
    if len(identity_ids) != 6:
        raise ValueError("Exactly six Identities required")

    if len(set(identity_ids)) != 6:
        raise ValueError("Duplicate Identity IDs")

    required = {"id_code", "sinner", *TAG_COLUMNS}
    missing = required - set(catalog.columns)

    if missing:
        raise ValueError(f"Missing columns: {sorted(missing)}")

    if catalog["id_code"].duplicated().any():
        raise ValueError("Duplicate catalog IDs")

    indexed = catalog.set_index("id_code")

    unknown = [
        identity_id for identity_id in identity_ids
        if identity_id not in indexed.index
    ]

    if unknown:
        raise ValueError(f"Unknown Identity IDs: {unknown}")

    team = indexed.loc[identity_ids]
    sinners = team["sinner"].astype(str).str.strip()

    if sinners.eq("").any() or sinners.nunique() != 6:
        raise ValueError("Six distinct Sinners required")

    counts = {
        status: 0
        for status in STATUSES
    }

    bleed_count_members = 0
    rupture_count_members = 0

    for _, row in team.iterrows():
        tokens = set()

        for column in TAG_COLUMNS:
            tokens.update(exact_tokens(row[column]))

        for status in STATUSES:
            if status in tokens:
                counts[status] += 1

        if "bleed_count" in tokens:
            bleed_count_members += 1

        if "rupture_count" in tokens:
            rupture_count_members += 1

    features = {
        f"{status}_member_count": float(counts[status])
        for status in STATUSES
    }

    features.update({
        "status_team_coverage": float(
            sum(count > 0 for count in counts.values())
        ),
        "status_max_specialization": float(
            max(counts.values())
        ),
        "bleed_count_member_count": float(
            bleed_count_members
        ),
        "rupture_count_member_count": float(
            rupture_count_members
        ),
    })

    return features
