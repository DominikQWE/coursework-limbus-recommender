from __future__ import annotations

import pandas as pd


SIN_TYPES = ["wrath", "lust", "gluttony", "sloth", "gloom", "pride", "envy"]
STATUS_TYPES = ["burn", "bleed", "rupture", "sinking", "poise", "tremor", "charge"]


def team_feature_vector(team_df: pd.DataFrame) -> dict:
    if len(team_df) != 5:
        raise ValueError("team_df must contain exactly 5 identities for MVP setup.")

    status_totals = {status: float(team_df[status].sum()) for status in STATUS_TYPES}
    total_status_sum = sum(status_totals.values())

    if total_status_sum == 0:
        status_hhi = 0.0
    else:
        status_hhi = sum(v**2 for v in status_totals.values()) / (total_status_sum**2)

    dominant_status = max(status_totals, key=status_totals.get)

    faction_counts = team_df["faction"].value_counts()
    faction_coherence = float(faction_counts.iloc[0] / len(team_df))

    speed_mean = ((team_df["speed_min"] + team_df["speed_max"]) / 2.0).mean()

    sin_totals = {sin_type: float(team_df[sin_type].sum()) for sin_type in SIN_TYPES}
    sin_balance_sum = float(sum(sin_totals.values()))

    features = {
        "hp_mean": float(team_df["hp"].mean()),
        "speed_mean": float(speed_mean),
        "clash_mean": float(team_df["clash_power"].mean()),
        "tier_mean": float(team_df["tier_score"].mean()),
        "faction_coherence": faction_coherence,
        "status_hhi": float(status_hhi),
        "dominant_status": dominant_status,
        "total_burn": status_totals["burn"],
        "total_bleed": status_totals["bleed"],
        "total_rupture": status_totals["rupture"],
        "total_sinking": status_totals["sinking"],
        "total_poise": status_totals["poise"],
        "total_tremor": status_totals["tremor"],
        "total_charge": status_totals["charge"],
        "sin_balance_sum": sin_balance_sum,
        "total_wrath": sin_totals["wrath"],
        "total_lust": sin_totals["lust"],
        "total_gluttony": sin_totals["gluttony"],
        "total_sloth": sin_totals["sloth"],
        "total_gloom": sin_totals["gloom"],
        "total_pride": sin_totals["pride"],
        "total_envy": sin_totals["envy"],
    }
    return features
