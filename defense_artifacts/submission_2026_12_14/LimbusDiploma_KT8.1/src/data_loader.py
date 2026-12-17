from __future__ import annotations

import pandas as pd


REQUIRED_COLUMNS = [
    "id_code",
    "sinner",
    "faction",
    "display_name",
    "skill_1_attack_type",
    "skill_2_attack_type",
    "skill_3_attack_type",
    "skill_1_sin",
    "skill_2_sin",
    "skill_3_sin",
    "passive_tags",
    "ego_focus",
    "hp",
    "speed_min",
    "speed_max",
    "clash_power",
    "wrath",
    "lust",
    "gluttony",
    "sloth",
    "gloom",
    "pride",
    "envy",
    "burn",
    "bleed",
    "rupture",
    "sinking",
    "poise",
    "tremor",
    "charge",
    "tier_score",
]

KEY_FIELDS = ["id_code", "display_name", "sinner", "faction", "hp", "clash_power", "tier_score"]


def load_identities(path: str) -> pd.DataFrame:
    df = pd.read_csv(path)
    validate_identities(df)
    return df


def validate_identities(df: pd.DataFrame) -> None:
    missing_columns = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing_columns:
        raise ValueError(f"Missing required columns: {missing_columns}")

    if not df["id_code"].is_unique:
        duplicated = df[df["id_code"].duplicated()]["id_code"].tolist()
        raise ValueError(f"Duplicate id_code found: {duplicated}")

    empty_mask = df[KEY_FIELDS].isna().any(axis=1)
    # Display names should be human-readable and non-empty.
    empty_mask = empty_mask | (df["display_name"].astype(str).str.strip() == "")
    if empty_mask.any():
        bad_ids = df.loc[empty_mask, "id_code"].tolist()
        raise ValueError(f"Empty values in key fields for rows: {bad_ids}")
