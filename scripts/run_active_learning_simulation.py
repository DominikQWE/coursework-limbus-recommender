"""
Active learning simulation (query-by-committee) on human-labeled teams.

Run: python scripts/run_active_learning_simulation.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_CSV = PROJECT_ROOT / "data" / "interim" / "human_annotated_teams.csv"
CURVE_CSV = PROJECT_ROOT / "data" / "interim" / "active_learning_learning_curve.csv"
BATCH_CSV = PROJECT_ROOT / "data" / "interim" / "active_learning_next_batch.csv"
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
FIGURES = PROJECT_ROOT / "defense_artifacts" / "figures"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"

MIN_FOR_SIM = 30
KEYWORDS = ("burn", "bleed", "tremor", "rupture", "sinking", "poise", "charge")


def to_md_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    out["members_count"] = pd.to_numeric(df.get("members_count", 0), errors="coerce").fillna(0)
    out["has_optional_bench"] = (df.get("has_optional_bench", "") == "yes").astype(int)
    out["is_hybrid_profile"] = (df.get("is_hybrid_profile", "") == "yes").astype(int)
    out["aggregated_external_tier_score"] = pd.to_numeric(
        df.get("aggregated_external_tier_score", ""), errors="coerce"
    ).fillna(0)
    text = (df.get("profile", "").astype(str) + " " + df.get("synergy_notes", "").astype(str)).str.lower()
    for kw in KEYWORDS:
        out[f"kw_{kw}"] = text.str.contains(kw).astype(int)
    if "profile" in df.columns:
        out = pd.concat([out, pd.get_dummies(df["profile"].astype(str), prefix="profile")], axis=1)
    if "source_type" in df.columns:
        out = pd.concat([out, pd.get_dummies(df["source_type"].astype(str), prefix="stype")], axis=1)
    if "variant_type" in df.columns:
        out = pd.concat([out, pd.get_dummies(df["variant_type"].astype(str), prefix="variant")], axis=1)
    return out.fillna(0.0)


def feature_matrix(df: pd.DataFrame, columns: list[str]) -> np.ndarray:
    return build_features(df).reindex(columns=columns, fill_value=0.0).values


def get_labeled(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    work["human_score"] = pd.to_numeric(work.get("human_score", work.get("expert_rating_1_5")), errors="coerce")
    return work[work["human_score"].between(1, 5)].copy()


def predict_committee(
    X_train: np.ndarray, y_train: np.ndarray, X_pred: np.ndarray, seed: int
) -> tuple[np.ndarray, np.ndarray]:
    from sklearn.ensemble import RandomForestRegressor

    m1 = RandomForestRegressor(n_estimators=80, random_state=seed, min_samples_leaf=2)
    m2 = RandomForestRegressor(n_estimators=80, random_state=seed + 7, min_samples_leaf=2)
    m1.fit(X_train, y_train)
    m2.fit(X_train, y_train)
    return m1.predict(X_pred), m2.predict(X_pred)


def mae_on_holdout(X_train, y_train, X_hold, y_hold, seed: int) -> float:
    from sklearn.ensemble import RandomForestRegressor

    m = RandomForestRegressor(n_estimators=100, random_state=seed, min_samples_leaf=2)
    m.fit(X_train, y_train)
    return float(np.mean(np.abs(m.predict(X_hold) - y_hold)))


def write_plan(n_labeled: int) -> None:
    plan = (
        "# Active learning plan\n\n"
        f"Labeled teams: **{n_labeled}** (< {MIN_FOR_SIM} required for full simulation).\n\n"
        "Human-in-the-loop few-shot experiment:\n"
        "1. Label seed teams (expert_rating_1_5).\n"
        "2. Train query-by-committee (two RandomForest models).\n"
        "3. Query top-uncertainty unlabeled teams.\n"
        "4. Re-train and repeat.\n\n"
        "This is not production-ready ML — it reduces manual labeling effort.\n"
    )
    (REPORT_INPUTS / "active_learning_plan.md").write_text(plan, encoding="utf-8")
    (TABLES / "active_learning_results.md").write_text(plan, encoding="utf-8")
    (REPORT_INPUTS / "active_learning_text.md").write_text(plan, encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    for p in (TABLES, FIGURES, REPORT_INPUTS):
        p.mkdir(parents=True, exist_ok=True)

    if not INPUT_CSV.is_file():
        print("Missing human_annotated_teams.csv", file=sys.stderr)
        return 1

    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    labeled = get_labeled(df)
    n = len(labeled)

    if n < MIN_FOR_SIM:
        write_plan(n)
        unlabeled = df[df.get("has_human_label", "no") != "yes"].copy()
        if len(unlabeled) == 0:
            unlabeled = df.copy()
        unlabeled = unlabeled.head(10)
        unlabeled["uncertainty_score"] = ""
        unlabeled["selection_reason"] = "priority_for_manual_labeling"
        unlabeled.to_csv(BATCH_CSV, index=False, encoding="utf-8-sig")
        batch_md = (
            "# Active learning — next batch\n\n"
            "Simulation skipped — insufficient labeled rows. Top unlabeled teams for manual review:\n\n"
            + to_md_table(
                ["team_id", "profile", "build_name"],
                [[str(r.team_id), str(r.profile), str(r.build_name)] for r in unlabeled.itertuples()],
            )
        )
        (TABLES / "active_learning_next_batch.md").write_text(batch_md, encoding="utf-8")
        print(f"WARNING: only {n} labeled teams; wrote plan + next batch ({len(unlabeled)} rows)")
        return 0

    from sklearn.ensemble import RandomForestRegressor

    seed_n = 10
    hold_n = max(5, int(round(0.2 * n)))
    pool_df = labeled.iloc[seed_n + hold_n :].copy()
    train_df = labeled.iloc[:seed_n].copy()
    hold_df = labeled.iloc[seed_n : seed_n + hold_n].copy()

    feature_cols = list(build_features(labeled).columns)
    curve_rows: list[dict[str, Any]] = []
    rng = np.random.default_rng(42)

    pool_idx = list(pool_df.index)
    train_idx = list(train_df.index)

    max_iter = min(5, max(1, len(pool_idx) // 5))

    for it in range(1, max_iter + 1):
        train_part = labeled.loc[train_idx]
        X_train = feature_matrix(train_part, feature_cols)
        y_train = train_part["human_score"].astype(float).values

        X_hold = feature_matrix(hold_df, feature_cols)
        y_hold = hold_df["human_score"].astype(float).values

        mae_qbc = mae_on_holdout(X_train, y_train, X_hold, y_hold, 42)

        if not pool_idx:
            break
        X_pool = feature_matrix(labeled.loc[pool_idx], feature_cols)
        p1, p2 = predict_committee(X_train, y_train, X_pool, 42)
        disagreement = np.abs(p1 - p2)
        order = np.argsort(-disagreement)
        pick = [pool_idx[i] for i in order[:5]]

        rand_pick = rng.choice(pool_idx, size=min(5, len(pool_idx)), replace=False).tolist()
        X_rand_train_idx = train_idx + rand_pick
        train_rand = labeled.loc[X_rand_train_idx]
        mae_rand = mae_on_holdout(
            feature_matrix(train_rand, feature_cols),
            train_rand["human_score"].astype(float).values,
            X_hold,
            y_hold,
            99,
        )

        better = "QBC" if mae_qbc <= mae_rand else "Random sampling"
        curve_rows.append(
            {
                "iteration": it,
                "train_size": len(train_idx),
                "mae_query_by_committee": round(mae_qbc, 4),
                "mae_random_sampling": round(mae_rand, 4),
                "better_approach": better,
            }
        )

        for idx in pick:
            train_idx.append(idx)
            pool_idx.remove(idx)

    curve_df = pd.DataFrame(curve_rows)
    curve_df.to_csv(CURVE_CSV, index=False, encoding="utf-8-sig")

    unlabeled_all = df[df.get("has_human_label", "no") != "yes"].copy()
    if len(unlabeled_all) > 0 and feature_cols:
        Xu = feature_matrix(unlabeled_all, feature_cols)
        m1 = RandomForestRegressor(n_estimators=100, random_state=42)
        m2 = RandomForestRegressor(n_estimators=100, random_state=99)
        yt = labeled.loc[train_idx]
        Xtr = feature_matrix(yt, feature_cols)
        yv = yt["human_score"].astype(float).values
        m1.fit(Xtr, yv)
        m2.fit(Xtr, yv)
        unc = np.abs(m1.predict(Xu) - m2.predict(Xu))
        unlabeled_all["uncertainty_score"] = np.round(unc, 4)
        unlabeled_all = unlabeled_all.sort_values("uncertainty_score", ascending=False)
    else:
        unlabeled_all["uncertainty_score"] = ""

    next_batch = unlabeled_all.head(10)
    next_batch.to_csv(BATCH_CSV, index=False, encoding="utf-8-sig")

    al_interp = (
        "У поточній симуляції active learning використано query-by-committee на двох "
        "RandomForestRegressor. Отримана крива **не демонструє стабільної переваги QBC** над "
        "випадковим добором: на окремих ітераціях random sampling має менший MAE. Результат "
        "слід трактувати обережно — це POC human-in-the-loop pipeline, а не доказ переваги QBC.\n\n"
        "QBC не має стабільної переваги в усіх ітераціях. Це очікувано для малого набору "
        "міток і нестабільного holdout. AL-симуляція використовується як POC процесу, "
        "а не як доказ переваги QBC.\n"
    )
    results_md = (
        "# Active learning results\n\n"
        "Query-by-committee: two RandomForestRegressor models; uncertainty = |pred1 - pred2|.\n\n"
        "Human-in-the-loop experiment — not production-ready ML.\n\n"
        + al_interp
        + "\n"
        + to_md_table(
            [
                "iteration",
                "train_size",
                "MAE QBC",
                "MAE random",
                "Кращий підхід на ітерації",
            ],
            [
                [
                    str(r["iteration"]),
                    str(r["train_size"]),
                    str(r["mae_query_by_committee"]),
                    str(r["mae_random_sampling"]),
                    str(r["better_approach"]),
                ]
                for r in curve_rows
            ],
        )
    )
    (TABLES / "active_learning_results.md").write_text(results_md, encoding="utf-8")
    (REPORT_INPUTS / "active_learning_text.md").write_text(results_md, encoding="utf-8")
    batch_rows = [
        [
            str(r.get("team_id", "")),
            str(r.get("profile", "")),
            str(r.get("build_name", "")),
            str(r.get("uncertainty_score", "")),
        ]
        for _, r in next_batch.iterrows()
    ]
    (TABLES / "active_learning_next_batch.md").write_text(
        "# Active learning — next batch\n\n"
        + to_md_table(["team_id", "profile", "build_name", "uncertainty_score"], batch_rows),
        encoding="utf-8",
    )

    try:
        import matplotlib.pyplot as plt

        if not curve_df.empty:
            fig, ax = plt.subplots(figsize=(7, 4))
            ax.plot(curve_df["iteration"], curve_df["mae_query_by_committee"], marker="o", label="Query-by-committee")
            ax.plot(curve_df["iteration"], curve_df["mae_random_sampling"], marker="s", label="Random sampling")
            ax.set_xlabel("Iteration")
            ax.set_ylabel("Holdout MAE")
            ax.set_title("QBC vs random sampling (holdout MAE; mixed results)")
            ax.legend()
            fig.tight_layout()
            fig.savefig(FIGURES / "active_learning_curve.png", dpi=150)
            plt.close(fig)
    except Exception as exc:
        print(f"Figure warning: {exc}")

    print(f"Active learning simulation done ({n} labeled, {len(curve_rows)} iterations).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
