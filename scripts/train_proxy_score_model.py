from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.simulator import pseudo_score

INTERIM = PROJECT_ROOT / "data" / "interim"
DEFENSE = PROJECT_ROOT / "defense_artifacts"
TABLES = DEFENSE / "tables"
FIGURES = DEFENSE / "figures"
REPORT_INPUTS = DEFENSE / "report_inputs"
LOGS = DEFENSE / "logs"


def ensure_dirs() -> None:
    for p in (DEFENSE, TABLES, FIGURES, REPORT_INPUTS, LOGS):
        p.mkdir(parents=True, exist_ok=True)


def split_semicolon(raw: Any) -> set[str]:
    text = str(raw or "").strip()
    if not text:
        return set()
    parts = [p.strip().lower() for p in text.split(";") if p.strip()]
    return {p for p in parts if p and p not in {"unknown_from_source", "unknown"}}


def build_team_features(team_df: pd.DataFrame) -> dict[str, float]:
    sinner_count = team_df["sinner"].astype(str).nunique() if "sinner" in team_df.columns else len(team_df)
    verified_count = 0
    if "is_verified" in team_df.columns:
        for raw in team_df["is_verified"].astype(str):
            if raw.strip().lower() in {"true", "1", "yes"}:
                verified_count += 1

    unique_archetypes = team_df["archetype"].astype(str).nunique() if "archetype" in team_df.columns else 0

    status_tags = set()
    passive_tags = set()
    for _, row in team_df.iterrows():
        status_tags |= split_semicolon(row.get("status_tags", ""))
        passive_tags |= split_semicolon(row.get("passive_tags", ""))

    unique_sin_values: set[str] = set()
    for col in ("skill_1_sin", "skill_2_sin", "skill_3_sin"):
        if col in team_df.columns:
            unique_sin_values |= {
                str(v).strip().lower()
                for v in team_df[col].astype(str)
                if str(v).strip() and str(v).strip().upper() != "UNKNOWN_FROM_SOURCE"
            }

    unique_attack_types: set[str] = set()
    for col in ("skill_1_attack_type", "skill_2_attack_type", "skill_3_attack_type"):
        if col in team_df.columns:
            unique_attack_types |= {
                str(v).strip().lower()
                for v in team_df[col].astype(str)
                if str(v).strip() and str(v).strip().upper() != "UNKNOWN_FROM_SOURCE"
            }

    return {
        "identity_count": float(len(team_df)),
        "unique_sinners": float(sinner_count),
        "verified_count": float(verified_count),
        "unverified_count": float(len(team_df) - verified_count),
        "unique_archetypes": float(unique_archetypes),
        "unique_status_tags": float(len(status_tags)),
        "unique_passive_tags": float(len(passive_tags)),
        "unique_sin_values": float(len(unique_sin_values)),
        "unique_attack_types": float(len(unique_attack_types)),
    }


def build_target(team_df: pd.DataFrame) -> float:
    """Approximates internal proxy score; this is not external ground truth."""
    features = {
        "status_hhi": min(1.0, build_team_features(team_df)["unique_status_tags"] / 30.0),
        "dominant_status": "bleed",
        "total_bleed": build_team_features(team_df)["unique_status_tags"],
        "sin_balance_sum": build_team_features(team_df)["unique_sin_values"] * 3.0,
        "clash_mean": 10.0 + build_team_features(team_df)["unique_attack_types"],
        "hp_mean": 120.0 + build_team_features(team_df)["verified_count"] * 10.0,
        "speed_mean": 2.0 + build_team_features(team_df)["unique_sinners"] / 2.0,
    }
    return float(pseudo_score(features)["final_score"])


def sample_teams(df: pd.DataFrame, n_teams: int = 2000, team_size: int = 5) -> pd.DataFrame:
    rng = random.Random(42)
    rows: list[dict[str, float]] = []
    all_indices = list(df.index)
    for _ in range(n_teams):
        indices = rng.sample(all_indices, team_size)
        team = df.loc[indices].copy()
        if "sinner" in team.columns and team["sinner"].astype(str).nunique() < team_size:
            continue
        feats = build_team_features(team)
        feats["proxy_score_target"] = build_target(team)
        rows.append(feats)
    return pd.DataFrame(rows)


def to_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ensure_dirs()
    seed_path = INTERIM / "identities_seed.csv"
    if not seed_path.is_file():
        print("identities_seed.csv not found", file=sys.stderr)
        return 1

    df = pd.read_csv(seed_path, dtype=str).fillna("")
    team_df = sample_teams(df, n_teams=2500, team_size=5)
    if team_df.empty:
        print("No sampled teams for experiment.", file=sys.stderr)
        return 1

    X = team_df.drop(columns=["proxy_score_target"])
    y = team_df["proxy_score_target"].astype(float)

    x_train, x_test, y_train, y_test = train_test_split(
        X, y, test_size=0.2, random_state=42
    )

    models: list[tuple[str, Any]] = [
        ("DummyRegressor", DummyRegressor(strategy="mean")),
        ("LinearRegression", LinearRegression()),
        ("RandomForestRegressor", RandomForestRegressor(n_estimators=200, random_state=42)),
    ]

    result_rows: list[list[str]] = []
    chart_labels: list[str] = []
    chart_r2: list[float] = []

    for name, model in models:
        model.fit(x_train, y_train)
        pred = model.predict(x_test)
        mae = mean_absolute_error(y_test, pred)
        rmse = mean_squared_error(y_test, pred) ** 0.5
        r2 = r2_score(y_test, pred)
        result_rows.append([name, f"{mae:.4f}", f"{rmse:.4f}", f"{r2:.4f}"])
        chart_labels.append(name)
        chart_r2.append(float(r2))

    md = (
        "# Proxy ML experiment results\n\n"
        "**This experiment approximates proxy-score, not external game-performance ground truth.**\n\n"
        + to_markdown_table(["Model", "MAE", "RMSE", "R2"], result_rows)
    )
    (TABLES / "proxy_ml_experiment_results.md").write_text(md, encoding="utf-8")

    text = (
        "# Proxy ML experiment text\n\n"
        "This experiment approximates proxy-score, not external game-performance ground truth.\n\n"
        "Мета: показати, що team-level ознаки можна використати для апроксимації internal proxy-score як baseline.\n"
        "Це не замінює основну rule-based систему і не є supervised моделлю на реальних бойових мітках.\n"
    )
    (REPORT_INPUTS / "proxy_ml_experiment_text.md").write_text(text, encoding="utf-8")

    try:
        import matplotlib.pyplot as plt  # type: ignore

        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(chart_labels, chart_r2, color=["#94a3b8", "#3b82f6", "#10b981"])
        ax.set_title("Proxy ML model comparison (R2)")
        ax.set_ylim(min(-0.2, min(chart_r2) - 0.1), 1.0)
        fig.tight_layout()
        fig.savefig(FIGURES / "proxy_ml_model_comparison.png", dpi=150)
        plt.close(fig)
    except Exception as exc:
        (LOGS / "issues_found.md").write_text(
            f"- [WARN] proxy_ml_model_comparison.png was not generated: {exc}\n",
            encoding="utf-8",
        )

    print("Proxy ML experiment completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
