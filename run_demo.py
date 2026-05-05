from __future__ import annotations

from pathlib import Path

import pandas as pd

from src.data_loader import load_identities
from src.recommender import generate_candidate_teams, recommend_top_teams


def _prepare_display(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    result = df.copy()
    score_cols = ["final_score", "syn", "aff", "clh", "sta", "spd"]
    for col in score_cols:
        result[col] = result[col].map(lambda x: round(float(x), 4))
    result.insert(0, "rank", range(1, len(result) + 1))
    return result


def _print_block(title: str, table_df: pd.DataFrame) -> None:
    print(f"\n{title}")
    if table_df.empty:
        print("No teams available for this filter.")
        return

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
    print(table_df[display_cols].to_string(index=False))
    print("\nExplanations:")
    for _, row in table_df.iterrows():
        print(f"- {row['team_id']}: {row['explanation']}")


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
    )
    bleed_top5 = recommend_top_teams(
        df=df,
        n_teams=n_teams,
        top_k=5,
        random_state=random_state,
        archetype="bleed",
    )
    burn_top5 = recommend_top_teams(
        df=df,
        n_teams=n_teams,
        top_k=5,
        random_state=random_state,
        archetype="burn",
    )

    pd.set_option("display.max_colwidth", 120)

    print("=== Limbus Recommender MVP Demo ===")
    print(f"Dataset rows: {len(df)}")
    print(f"Generated candidate teams: {len(candidates_df)}")
    _print_block(f"Top-{top_k} recommended teams (all archetypes):", _prepare_display(top_df))
    _print_block("Top-5 recommended teams (archetype=bleed):", _prepare_display(bleed_top5))
    _print_block("Top-5 recommended teams (archetype=burn):", _prepare_display(burn_top5))
    print(
        "\nfinal_score is a weighted pseudo-score based on synergy, affinity, clash, stability and speed."
    )


if __name__ == "__main__":
    main()
