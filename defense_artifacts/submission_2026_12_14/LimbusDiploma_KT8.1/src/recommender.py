from __future__ import annotations

import random

import pandas as pd

from src.explainer import explain_recommendation
from src.feature_engineering import STATUS_TYPES
from src.feature_engineering import team_feature_vector
from src.simulator import pseudo_score


def generate_random_team(df, team_size=5, random_state=None) -> pd.DataFrame:
    if team_size > len(df):
        raise ValueError("team_size cannot be larger than number of identities")
    return df.sample(n=team_size, replace=False, random_state=random_state)


def generate_candidate_teams(df, n_teams=1000, team_size=5, random_state=42) -> pd.DataFrame:
    if team_size > len(df):
        raise ValueError("team_size cannot be larger than number of identities")

    rng = random.Random(random_state)
    records = []

    all_indices = list(df.index)
    for team_idx in range(n_teams):
        selected_indices = rng.sample(all_indices, team_size)
        team_df = df.loc[selected_indices].copy()

        features = team_feature_vector(team_df)
        scores = pseudo_score(features)

        members = team_df["id_code"].astype(str).tolist()
        member_names = team_df["display_name"].astype(str).tolist()
        records.append(
            {
                "team_id": f"team_{team_idx + 1}",
                "members": members,
                "member_names": member_names,
                "dominant_status": features["dominant_status"],
                "final_score": scores["final_score"],
                "syn": scores["syn"],
                "aff": scores["aff"],
                "clh": scores["clh"],
                "sta": scores["sta"],
                "spd": scores["spd"],
            }
        )

    return pd.DataFrame(records)


def recommend_top_teams(df, n_teams=1000, top_k=10, random_state=42, archetype: str | None = None) -> pd.DataFrame:
    if archetype is not None and archetype not in STATUS_TYPES:
        raise ValueError(f"Unsupported archetype: {archetype}. Allowed: {STATUS_TYPES}")

    target_candidates = max(n_teams, top_k * 20)
    filtered_df = pd.DataFrame()

    for attempt in range(5):
        current_n_teams = target_candidates * (2**attempt)
        candidates_df = generate_candidate_teams(
            df=df,
            n_teams=current_n_teams,
            team_size=5,
            random_state=random_state + attempt,
        )

        if archetype is None:
            filtered_df = candidates_df
            break

        filtered_df = candidates_df[candidates_df["dominant_status"] == archetype]
        if len(filtered_df) >= top_k:
            break

    result_df = filtered_df.sort_values("final_score", ascending=False).head(top_k).reset_index(drop=True)
    result_df["explanation"] = result_df.apply(lambda row: explain_recommendation(row.to_dict()), axis=1)
    return result_df
