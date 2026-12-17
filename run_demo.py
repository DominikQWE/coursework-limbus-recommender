from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd

from src.data_loader import load_identities


def _load_legacy_recommender_module():
    project_root = Path(__file__).resolve().parent
    module_path = project_root / "src" / "recommender.py"
    spec = importlib.util.spec_from_file_location("legacy_recommender_module", module_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load legacy recommender module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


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
    legacy_recommender = _load_legacy_recommender_module()
    project_root = Path(__file__).resolve().parent
    dataset_path = project_root / "data" / "raw" / "identities_sample.csv"

    df = load_identities(str(dataset_path))

    n_teams = 1000
    top_k = 10
    random_state = 42

    candidates_df = legacy_recommender.generate_candidate_teams(
        df=df,
        n_teams=n_teams,
        team_size=5,
        random_state=random_state,
    )
    top_df = legacy_recommender.recommend_top_teams(
        df=df,
        n_teams=n_teams,
        top_k=top_k,
        random_state=random_state,
    )
    bleed_top5 = legacy_recommender.recommend_top_teams(
        df=df,
        n_teams=n_teams,
        top_k=5,
        random_state=random_state,
        archetype="bleed",
    )
    burn_top5 = legacy_recommender.recommend_top_teams(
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
