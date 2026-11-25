"""
Train few-shot models on expert-labeled teams + active learning batch selection.

Targets (priority):
  1. expert_rating_1_5 (manual review)
  2. aggregated_external_tier_score (LimbusDeck community prior — weak supervision)

Does NOT train on heuristic_proxy_score as target.

Run from project root (after labeling):
    python scripts/train_expert_labeled_ranker.py
"""

from __future__ import annotations

import sys
import warnings
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

SOURCE_BASED_CSV = PROJECT_ROOT / "data" / "interim" / "source_based_recommended_teams.csv"
LEGACY_QUEUE_CSV = PROJECT_ROOT / "data" / "interim" / "expert_team_labeling_queue.csv"
DEFENSE = PROJECT_ROOT / "defense_artifacts"
TABLES = DEFENSE / "tables"
FIGURES = DEFENSE / "figures"
REPORT_INPUTS = DEFENSE / "report_inputs"
ACTIVE_CSV = PROJECT_ROOT / "data" / "interim" / "active_learning_next_batch.csv"

MIN_LABELED = 20
RECOMMENDED_LABELED = 30
PROFILE_DUMMIES = True

KNOWN_SINNERS = (
    "Yi Sang",
    "Don Quixote",
    "Ryoshu",
    "Meursault",
    "Hong Lu",
    "Heathcliff",
    "Ishmael",
    "Rodion",
    "Sinclair",
    "Outis",
    "Gregor",
    "Faust",
)

MEMBER_COLS = [
    "member_1_full_identity",
    "member_2_full_identity",
    "member_3_full_identity",
    "member_4_full_identity",
    "member_5_full_identity",
    "member_6_optional",
    "member_7_bench",
]

LEGACY_FEATURE_COLUMNS = [
    "unique_sinners",
    "verified_count",
    "unverified_count",
    "unique_archetypes",
    "unique_status_tags",
    "unique_passive_tags",
    "unique_sin_values",
    "unique_attack_types",
    "quality_risk_proxy",
]


def to_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def load_labeling_dataset() -> tuple[pd.DataFrame, Path]:
    if SOURCE_BASED_CSV.is_file():
        return pd.read_csv(SOURCE_BASED_CSV, dtype=str).fillna(""), SOURCE_BASED_CSV
    if LEGACY_QUEUE_CSV.is_file():
        return pd.read_csv(LEGACY_QUEUE_CSV, dtype=str).fillna(""), LEGACY_QUEUE_CSV
    return pd.DataFrame(), SOURCE_BASED_CSV


def extract_sinner(name: str) -> str:
    for s in KNOWN_SINNERS:
        if name.endswith(s):
            return s
    return ""


def engineer_team_features(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    if all(c in out.columns for c in LEGACY_FEATURE_COLUMNS):
        for c in LEGACY_FEATURE_COLUMNS:
            out[c] = pd.to_numeric(out[c], errors="coerce").fillna(0.0)
    else:
        members = out[MEMBER_COLS].fillna("").astype(str) if all(c in out.columns for c in MEMBER_COLS) else pd.DataFrame()
        sinners = []
        filled_counts = []
        for _, row in out.iterrows():
            names = [str(row.get(c, "")).strip() for c in MEMBER_COLS if c in row.index]
            names = [n for n in names if n]
            filled_counts.append(len(names))
            sinners.append({extract_sinner(n) for n in names if extract_sinner(n)})
        out["member_count"] = filled_counts
        out["unique_sinners"] = [len(s) for s in sinners]
        out["source_confidence_num"] = out.get("source_confidence", "").map(
            {"high": 3, "medium": 2, "low": 1}
        ).fillna(1)
        out["aggregated_external_tier_score_num"] = pd.to_numeric(
            out.get("aggregated_external_tier_score", ""), errors="coerce"
        ).fillna(0.0)
    return out


def resolve_target(df: pd.DataFrame) -> tuple[pd.Series, str]:
    work = df.copy()
    work["expert_rating_1_5"] = pd.to_numeric(work.get("expert_rating_1_5", ""), errors="coerce")
    expert_mask = work["expert_rating_1_5"].between(1, 5)
    if expert_mask.sum() >= MIN_LABELED:
        return work.loc[expert_mask, "expert_rating_1_5"], "expert_rating_1_5"

    work["aggregated_external_tier_score"] = pd.to_numeric(
        work.get("aggregated_external_tier_score", ""), errors="coerce"
    )
    ext_mask = work["aggregated_external_tier_score"].between(1, 5)
    if ext_mask.sum() >= MIN_LABELED:
        return work.loc[ext_mask, "aggregated_external_tier_score"], "aggregated_external_tier_score"

    if expert_mask.sum() > 0:
        return work.loc[expert_mask, "expert_rating_1_5"], "expert_rating_1_5"
    return pd.Series(dtype=float), ""


def get_labeled_frame(df: pd.DataFrame) -> tuple[pd.DataFrame, str]:
    y_all, target_col = resolve_target(df)
    if not target_col:
        return pd.DataFrame(), ""
    labeled = df.loc[y_all.index].copy()
    labeled["_target"] = y_all.values
    labeled = labeled[labeled.get("keep_for_ml", "yes").astype(str).str.lower() != "no"]
    return labeled, target_col


def build_feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    engineered = engineer_team_features(df)
    numeric_cols = [
        c
        for c in engineered.columns
        if c
        not in {
            "team_id",
            "profile",
            "build_name",
            "source_name",
            "source_type",
            "expert_rating_1_5",
            "expert_is_relevant",
            "expert_comment",
            "keep_for_ml",
            "aggregated_external_tier_score",
            "_target",
        }
        and not c.startswith("member_")
    ]
    numeric_cols = [
        c
        for c in numeric_cols
        if pd.api.types.is_numeric_dtype(engineered[c])
        or engineered[c].astype(str).str.replace(".", "", regex=False).str.isnumeric().any()
    ]
    X = engineered[numeric_cols].apply(pd.to_numeric, errors="coerce").fillna(0.0)
    if PROFILE_DUMMIES and "profile" in engineered.columns:
        X = pd.concat([X, pd.get_dummies(engineered["profile"].astype(str), prefix="profile")], axis=1)
    return X


def spearman_corr(a: pd.Series, b: pd.Series) -> float | None:
    try:
        from scipy.stats import spearmanr

        if len(a) < 3:
            return None
        corr, _ = spearmanr(a, b)
        if corr != corr:
            return None
        return float(corr)
    except Exception:
        return None


def cross_validate_model(name: str, model: Any, X: np.ndarray, y: np.ndarray, n_splits: int) -> dict[str, float]:
    from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
    from sklearn.model_selection import KFold

    kf = KFold(n_splits=n_splits, shuffle=True, random_state=42)
    maes: list[float] = []
    rmses: list[float] = []
    r2s: list[float] = []

    for train_idx, test_idx in kf.split(X):
        model.fit(X[train_idx], y[train_idx])
        pred = model.predict(X[test_idx])
        maes.append(mean_absolute_error(y[test_idx], pred))
        rmses.append(mean_squared_error(y[test_idx], pred) ** 0.5)
        r2s.append(r2_score(y[test_idx], pred))

    return {
        "MAE": float(np.mean(maes)),
        "RMSE": float(np.mean(rmses)),
        "R2": float(np.mean(r2s)),
    }


def predict_uncertainty(model: Any, X: np.ndarray) -> np.ndarray:
    if hasattr(model, "estimators_"):
        preds = np.stack([t.predict(X) for t in model.estimators_], axis=0)
        return np.std(preds, axis=0)
    pred = model.predict(X)
    return np.abs(pred - np.round(pred))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    for p in (TABLES, FIGURES, REPORT_INPUTS):
        p.mkdir(parents=True, exist_ok=True)

    df, dataset_path = load_labeling_dataset()
    if df.empty:
        print("No labeling dataset found.", file=sys.stderr)
        print("Run: python scripts/import_limbusdeck_sources.py", file=sys.stderr)
        return 1

    labeled, target_col = get_labeled_frame(df)
    n_labeled = len(labeled)

    if n_labeled < MIN_LABELED:
        msg = (
            f"Need at least {MIN_LABELED} labeled teams for a minimal ML experiment. "
            f"Found {n_labeled}. Fill expert_rating_1_5 in {dataset_path} "
            f"(or ensure aggregated_external_tier_score is populated from LimbusDeck import)."
        )
        print(f"WARNING: {msg}")
        (TABLES / "expert_labeled_ml_results.md").write_text(
            f"# Expert-labeled ML results\n\n**Status:** insufficient labels ({n_labeled}/{MIN_LABELED}).\n\n{msg}\n",
            encoding="utf-8",
        )
        (REPORT_INPUTS / "expert_labeled_ml_text.md").write_text(
            "# Expert-labeled ML\n\n"
            f"Недостатньо міток у `{dataset_path.name}`. "
            "Заповніть expert_rating_1_5 після імпорту LimbusDeck.\n",
            encoding="utf-8",
        )
        return 0

    from sklearn.dummy import DummyRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge

    y = labeled["_target"].astype(float).values
    X_df = build_feature_matrix(labeled)
    X = X_df.values.astype(float)
    n_splits = min(5, n_labeled)

    models: list[tuple[str, Any]] = [
        ("DummyRegressor", DummyRegressor(strategy="mean")),
        ("Ridge", Ridge(alpha=1.0)),
        (
            "RandomForestRegressor",
            RandomForestRegressor(n_estimators=200, random_state=42, min_samples_leaf=2),
        ),
    ]

    result_rows: list[list[str]] = []
    chart_labels: list[str] = []
    chart_mae: list[float] = []
    best_model: Any | None = None
    best_name = "RandomForestRegressor"

    for name, model in models:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            metrics = cross_validate_model(name, model, X, y, n_splits)
        result_rows.append(
            [
                name,
                f"{metrics['MAE']:.4f}",
                f"{metrics['RMSE']:.4f}",
                f"{metrics['R2']:.4f}",
                f"KFold n={n_splits}",
            ]
        )
        chart_labels.append(name)
        chart_mae.append(metrics["MAE"])
        if name == best_name:
            best_model = model

    spearman_lines: list[str] = []
    if target_col == "expert_rating_1_5" and "aggregated_external_tier_score" in labeled.columns:
        ext = pd.to_numeric(labeled["aggregated_external_tier_score"], errors="coerce")
        corr = spearman_corr(ext, labeled["_target"])
        if corr is not None:
            spearman_lines.append(
                f"- Spearman(aggregated_external_tier_score, expert_rating): **{corr:.4f}**"
            )

    md = (
        "# Expert-labeled ML results\n\n"
        f"Target column: **`{target_col}`** (not heuristic_proxy_score).\n\n"
        f"- Labeled teams: **{n_labeled}**\n"
        f"- Dataset: `{dataset_path.name}`\n"
        f"- Cross-validation: **KFold**, n_splits={n_splits}\n"
        + ("\n".join(spearman_lines) + "\n\n" if spearman_lines else "\n")
        + "**Увага:** на малому датасеті R² нестабільний; LimbusDeck tier — weak supervision, не ground truth.\n\n"
        + to_markdown_table(
            ["Model", "MAE", "RMSE", "R2 (mean CV)", "Notes"],
            result_rows,
        )
    )
    (TABLES / "expert_labeled_ml_results.md").write_text(md, encoding="utf-8")

    report_text = (
        "# Expert-labeled ML text\n\n"
        "Основний ML-контур — few-shot на `expert_rating_1_5` (пріоритет) або "
        "`aggregated_external_tier_score` з LimbusDeck (weak supervision).\n\n"
        f"Поточна вибірка: {n_labeled} команд; target=`{target_col}`.\n\n"
        "Proxy-score / RandomForest approximation thereof — лише sanity-check евристики, не validation.\n"
    )
    (REPORT_INPUTS / "expert_labeled_ml_text.md").write_text(report_text, encoding="utf-8")

    try:
        import matplotlib.pyplot as plt  # type: ignore

        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(chart_labels, chart_mae, color=["#94a3b8", "#3b82f6", "#10b981"])
        ax.set_title(f"Few-shot model comparison (target={target_col})")
        ax.set_ylabel("MAE (lower is better)")
        fig.tight_layout()
        fig.savefig(FIGURES / "expert_labeled_model_comparison.png", dpi=150)
        plt.close(fig)
    except Exception as exc:
        print(f"Warning: figure not saved: {exc}")

    labeled_ids = set(labeled["team_id"].astype(str))
    unlabeled = df[~df["team_id"].astype(str).isin(labeled_ids)].copy()
    unlabeled = unlabeled[unlabeled.get("keep_for_ml", "yes").astype(str).str.lower() != "no"]

    if best_model is not None and len(unlabeled) > 0:
        best_model.fit(X, y)
        Xu = build_feature_matrix(unlabeled).reindex(columns=X_df.columns, fill_value=0.0)
        Xu_arr = Xu.values.astype(float)
        pred = best_model.predict(Xu_arr)
        unc = predict_uncertainty(best_model, Xu_arr)
        unlabeled = unlabeled.copy()
        unlabeled["predicted_rating"] = np.round(pred, 2)
        unlabeled["uncertainty_score"] = np.round(unc, 4)
        unlabeled = unlabeled.sort_values("uncertainty_score", ascending=False)
        next_batch = unlabeled.head(10)
        next_batch.to_csv(ACTIVE_CSV, index=False, encoding="utf-8-sig")

        batch_md = (
            "# Active learning — next batch\n\n"
            f"Target used for training: `{target_col}`.\n\n"
            + to_markdown_table(
                ["team_id", "profile", "build_name", "uncertainty_score", "predicted_rating"],
                [
                    [
                        str(r.get("team_id", "")),
                        str(r.get("profile", "")),
                        str(r.get("build_name", "")),
                        str(r.get("uncertainty_score", "")),
                        str(r.get("predicted_rating", "")),
                    ]
                    for _, r in next_batch.iterrows()
                ],
            )
        )
        (TABLES / "active_learning_next_batch.md").write_text(batch_md, encoding="utf-8")
        print(f"Active learning batch -> {ACTIVE_CSV}")

    print("Expert-labeled ML training completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
