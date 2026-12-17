
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[2]

PLAYABILITY_AUDIT_PATH = (
    PROJECT_ROOT
    / "data"
    / "interim"
    / "identity_playability_audit_v2.csv"
)


def load_playability_audit(
    path: Path | None = None,
) -> pd.DataFrame:
    """Load and validate identity playability statuses."""

    audit_path = path or PLAYABILITY_AUDIT_PATH

    if not audit_path.is_file():
        raise FileNotFoundError(
            f"Playability audit not found: {audit_path}"
        )

    df = pd.read_csv(
        audit_path,
        dtype=str,
    ).fillna("")

    required = {"id_code", "playability_status"}

    if not required.issubset(df.columns):
        raise ValueError(
            "Playability audit is missing required columns"
        )

    if df["id_code"].duplicated().any():
        raise ValueError(
            "Duplicate identity IDs in playability audit"
        )

    if df["id_code"].str.strip().eq("").any():
        raise ValueError(
            "Empty identity IDs in playability audit"
        )

    return df


def get_event_only_ids(
    audit: pd.DataFrame,
) -> set[str]:
    """Return IDs marked as event-only."""

    return set(
        audit.loc[
            audit["playability_status"]
            .str.strip()
            .str.lower()
            .eq("event_only"),
            "id_code",
        ]
    )


def validate_playability_coverage(
    identities: pd.DataFrame,
    audit: pd.DataFrame,
) -> None:
    """Ensure every catalog identity has an audit entry."""

    identity_ids = set(identities["id_code"])
    audit_ids = set(audit["id_code"])

    missing = identity_ids - audit_ids
    extra = audit_ids - identity_ids

    if missing or extra:
        raise ValueError(
            "Playability audit does not match catalog. "
            f"Missing: {len(missing)}, extra: {len(extra)}"
        )
