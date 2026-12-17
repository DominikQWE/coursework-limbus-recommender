"""
Build final model comparison table from experiment artifacts.

Run: python scripts/build_final_model_comparison.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"
CURVE_CSV = PROJECT_ROOT / "data" / "interim" / "active_learning_learning_curve.csv"


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def parse_table_metric(md: str, model_name: str) -> str:
    for line in md.splitlines():
        if model_name.lower() in line.lower() and line.strip().startswith("|"):
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) >= 2:
                return parts[1]
    return "not available"


def parse_spearman(md: str) -> str:
    for pattern in (
        r"heuristic_proxy vs human_score\)[^*]*\*\*([+-]?\d+\.\d+)",
        r"heuristic_proxy vs aggregated_external[^*]*\*\*([+-]?\d+\.\d+)",
        r"Spearman ρ[^:\n]*\*\*([+-]?\d+\.\d+)",
    ):
        m = re.search(pattern, md)
        if m:
            return m.group(1)
    return "not available"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    TABLES.mkdir(parents=True, exist_ok=True)
    REPORT_INPUTS.mkdir(parents=True, exist_ok=True)

    ext_md = read_text(TABLES / "external_tier_validation_summary.md")
    fs_md = read_text(TABLES / "few_shot_ml_results.md")
    al_md = read_text(TABLES / "active_learning_results.md")

    rho = parse_spearman(ext_md)
    knn_mae = "not available"
    ridge_mae = "not available"
    rf_mae = "not available"
    for line in fs_md.splitlines():
        if "KNeighbors" in line or "Few-shot KNN" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) > 1:
                knn_mae = parts[1]
        if line.strip().startswith("| Ridge"):
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) > 1:
                ridge_mae = parts[1]
        if "RandomForestRegressor" in line and "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) > 1:
                rf_mae = parts[1]

    al_iter3 = "not available"
    al_final = "not available"
    if CURVE_CSV.is_file():
        import pandas as pd

        curve = pd.read_csv(CURVE_CSV)
        if len(curve) >= 3:
            al_iter3 = str(curve.iloc[2].get("mae_query_by_committee", "not available"))
        if len(curve) >= 1:
            al_final = str(curve.iloc[-1].get("mae_query_by_committee", "not available"))

    rows = [
        [
            "Random baseline",
            "not available",
            "not available",
            "n/a",
            "DummyRegressor reference",
        ],
        [
            "Proxy-score (rule-based heuristic baseline)",
            "not available",
            rho,
            "internal proxy / profile baseline",
            "Weights not trained; not ML target",
        ],
        [
            "Few-shot KNN (seed=10)",
            knn_mae,
            "not available",
            "human_score",
            "Few-shot starting point",
        ],
        [
            "Ridge / RandomForest on human labels",
            ridge_mae if ridge_mae != "not available" else rf_mae,
            "not available",
            "human_score",
            "Main few-shot regressors",
        ],
        [
            "Active Learning iteration 3",
            al_iter3,
            "not available",
            "human_score (simulated)",
            "QBC не стабільно кращий за random sampling; результат використовується як POC AL loop.",
        ],
        [
            "Active Learning final",
            al_final,
            "not available",
            "human_score (simulated)",
            (
                "На фінальній ітерації QBC має трохи нижчий MAE, але на ітераціях 2–4 random sampling "
                "був кращим; стабільну перевагу QBC не доведено."
            ),
        ],
    ]

    md = (
        "# Final model comparison\n\n"
        "| Модель / підхід | MAE | Spearman ρ (tier / external weak proxy) | "
        "Тип ground truth / target | Коментар |\n"
        "| --- | --- | --- | --- | --- |\n"
    )
    for r in rows:
        md += "| " + " | ".join(r) + " |\n"

    (TABLES / "final_model_comparison.md").write_text(md, encoding="utf-8")
    (REPORT_INPUTS / "final_model_comparison_text.md").write_text(
        "# Final model comparison\n\n"
        "Порівняння rule-based baseline, few-shot ML на human labels та active learning.\n\n"
        + md
        + "\n\nНе інтерпретувати proxy ML R²≈0.99 як якість рекомендацій.\n",
        encoding="utf-8",
    )

    print("Wrote defense_artifacts/tables/final_model_comparison.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
