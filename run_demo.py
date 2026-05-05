from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.data_loader import load_identities
from src.recommender import generate_candidate_teams, recommend_top_teams


def main() -> None:
    project_root = Path(__file__).resolve().parent
    dataset_path = project_root / "data" / "raw" / "identities_sample.csv"

    df = load_identities(str(dataset_path))

    n_teams = 1000
    top_k = 10
    random_state = 42

    candidates_df = generate_candidate_teams(
        df=df,
        n_teams=n_teams,
        team_size=5,
        random_state=random_state,
    )
    top_df = recommend_top_teams(
        df=df,
        n_teams=n_teams,
        top_k=top_k,
        random_state=random_state,
    ).copy()

    top_df.insert(0, "rank", range(1, len(top_df) + 1))

    score_cols = ["final_score", "syn", "aff", "clh", "sta", "spd"]
    for col in score_cols:
        top_df[col] = top_df[col].map(lambda x: round(float(x), 4))

    display_cols = [
        "rank",
        "team_id",
        "members",
        "dominant_status",
        "final_score",
        "syn",
        "aff",
        "clh",
        "sta",
        "spd",
    ]

    pd.set_option("display.max_colwidth", 120)

    print("=== Limbus Recommender MVP Demo ===")
    print(f"Dataset rows: {len(df)}")
    print(f"Generated candidate teams: {len(candidates_df)}")
    print(f"Top-{top_k} recommended teams:\n")
    print(top_df[display_cols].to_string(index=False))
    print(
        "\nfinal_score is a weighted pseudo-score based on synergy, affinity, clash, stability and speed."
    )


if __name__ == "__main__":
    main()
