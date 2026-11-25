"""
Few-shot team ranker on human labels (not proxy-score).

Run: python scripts/train_few_shot_team_ranker.py
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INPUT_CSV = PROJECT_ROOT / "data" / "interim" / "human_annotated_teams.csv"
OUT_PRED = PROJECT_ROOT / "data" / "interim" / "few_shot_team_ranker_predictions.csv"
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
FIGURES = PROJECT_ROOT / "defense_artifacts" / "figures"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"

MIN_LABELED = 20
KEYWORDS = ("burn", "bleed", "tremor", "rupture", "sinking", "poise", "charge")


def to_md_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def filter_labeled(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    work["human_score"] = pd.to_numeric(work.get("human_score", work.get("expert_rating_1_5")), errors="coerce")
    labeled = work[work["human_score"].between(1, 5)].copy()
    if "keep_for_ml" in labeled.columns:
        labeled = labeled[labeled["keep_for_ml"].astype(str).str.lower() != "no"]
    if "expert_is_relevant" in labeled.columns:
        rel = labeled["expert_is_relevant"].astype(str).str.lower()
        labeled = labeled[(rel != "no") | (labeled["human_score"] <= 2)]
    return labeled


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
    out["has_synergy_notes"] = df.get("has_synergy_notes", "").astype(str).str.lower().isin(("yes", "true", "1")).astype(int)
    return out.fillna(0.0)


def align_features(parts: list[pd.DataFrame], ref_columns: list[str] | None = None) -> tuple[list[pd.DataFrame], list[str]]:
    """One-hot columns must match across train/holdout splits."""
    combined = pd.concat([build_features(p) for p in parts], axis=0)
    columns = ref_columns or list(combined.columns)
    aligned = [build_features(p).reindex(columns=columns, fill_value=0.0) for p in parts]
    return aligned, columns


def cross_validate(name: str, model: Any, X: np.ndarray, y: np.ndarray, n_splits: int) -> dict[str, float]:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import KFold

    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    maes, rmses, r2s = [], [], []
    for tr, te in kf.split(X):
        model.fit(X[tr], y[tr])
        pred = model.predict(X[te])
        maes.append(mean_absolute_error(y[te], pred))
        rmses.append(mean_squared_error(y[te], pred) ** 0.5)
        r2s.append(r2_score(y[te], pred))
    return {"MAE": float(np.mean(maes)), "RMSE": float(np.mean(rmses)), "R2": float(np.mean(r2s))}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    for p in (TABLES, FIGURES, REPORT_INPUTS):
        p.mkdir(parents=True, exist_ok=True)

    if not INPUT_CSV.is_file():
        print("Run prepare_human_annotated_team_dataset.py first.", file=sys.stderr)
        return 1

    df = pd.read_csv(INPUT_CSV, dtype=str).fillna("")
    labeled = filter_labeled(df)
    n = len(labeled)

    warn_msg = (
        "Need at least 20 labeled teams. Metrics not computed — fill expert_rating_1_5 "
        f"in human_annotated_teams.csv (current: {n})."
    )

    if n < MIN_LABELED:
        md = (
            "# Few-shot ML results\n\n"
            f"**Status:** insufficient labels ({n}/{MIN_LABELED}).\n\n"
            f"{warn_msg}\n"
        )
        (TABLES / "few_shot_ml_results.md").write_text(md, encoding="utf-8")
        (REPORT_INPUTS / "few_shot_ml_text.md").write_text(
            "# Few-shot ML\n\n" + warn_msg + "\n", encoding="utf-8"
        )
        print(f"WARNING: {warn_msg}")
        return 0

    from sklearn.dummy import DummyRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.neighbors import KNeighborsRegressor

    y = labeled["human_score"].astype(float).values
    X_df = align_features([labeled])[0][0]
    X = X_df.values.astype(float)
    n_splits = min(5, n)

    models: list[tuple[str, Any]] = [
        ("DummyRegressor", DummyRegressor(strategy="mean")),
        ("KNeighborsRegressor_k3", KNeighborsRegressor(n_neighbors=min(3, n - 1))),
        ("Ridge", Ridge(alpha=1.0)),
        ("RandomForestRegressor", RandomForestRegressor(n_estimators=100, random_state=42, min_samples_leaf=2)),
    ]

    result_rows: list[list[str]] = []
    chart_labels, chart_mae = [], []
    best_rf: Any | None = None

    for name, model in models:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            m = cross_validate(name, model, X, y, n_splits)
        result_rows.append([name, f"{m['MAE']:.4f}", f"{m['RMSE']:.4f}", f"{m['R2']:.4f}", f"KFold={n_splits}"])
        chart_labels.append(name)
        chart_mae.append(m["MAE"])
        if name == "RandomForestRegressor":
            best_rf = model

    # Few-shot seed/holdout
    fs_note = "not enough rows for holdout"
    if n >= 15:
        seed_n, hold_n = 10, min(5, n - 10)
        seed = labeled.iloc[:seed_n]
        hold = labeled.iloc[seed_n : seed_n + hold_n]
        knn = KNeighborsRegressor(n_neighbors=min(3, len(seed)))
        aligned_parts, _feat_cols = align_features([seed, hold])
        Xs_df, Xh_df = aligned_parts
        Xs = Xs_df.values
        Xh = Xh_df.values
        knn.fit(Xs, seed["human_score"].astype(float).values)
        fs_mae = float(np.mean(np.abs(knn.predict(Xh) - hold["human_score"].astype(float).values)))
        fs_note = f"seed={seed_n}, holdout={hold_n}, KNN MAE={fs_mae:.4f}"
        result_rows.append(["Few-shot KNN (seed=10)", f"{fs_mae:.4f}", "-", "-", fs_note])

    spearman_line = ""
    try:
        from scipy.stats import spearmanr

        if best_rf is not None and n >= 5:
            best_rf.fit(X, y)
            pred = best_rf.predict(X)
            rho, _ = spearmanr(pred, y)
            if rho == rho:
                spearman_line = f"- Spearman(pred, human_score): **{rho:.4f}**\n"
    except Exception:
        pass

    md = (
        "# Few-shot ML results\n\n"
        "Target: **human_score** / expert_rating_1_5 — not heuristic_proxy_score.\n\n"
        f"- Labeled teams: **{n}**\n"
        f"- Few-shot note: {fs_note}\n"
        f"{spearman_line}\n"
        "**Warning:** R² is unstable on small few-shot datasets.\n\n"
        + to_md_table(["Model", "MAE", "RMSE", "R2", "Notes"], result_rows)
    )
    (TABLES / "few_shot_ml_results.md").write_text(md, encoding="utf-8")
    (REPORT_INPUTS / "few_shot_ml_text.md").write_text(
        "# Few-shot ML text\n\nОсновний ML-контур на human labels.\n\n" + md,
        encoding="utf-8",
    )

    if best_rf is not None:
        best_rf.fit(X, y)
        all_df = df.copy()
        Xu = build_features(all_df).reindex(columns=X_df.columns, fill_value=0.0)
        all_df["predicted_human_score"] = np.round(best_rf.predict(Xu.values), 2)
        all_df.to_csv(OUT_PRED, index=False, encoding="utf-8-sig")

    try:
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(8, 4))
        ax.bar(chart_labels, chart_mae, color="#3b82f6")
        ax.set_title("Few-shot model comparison (CV MAE)")
        ax.set_ylabel("MAE")
        plt.xticks(rotation=20, ha="right")
        fig.tight_layout()
        fig.savefig(FIGURES / "few_shot_model_comparison.png", dpi=150)
        plt.close(fig)
    except Exception as exc:
        print(f"Figure warning: {exc}")

    print(f"Few-shot training done ({n} labeled teams).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
