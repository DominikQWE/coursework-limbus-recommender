from __future__ import annotations

import csv
import hashlib
import sys
from pathlib import Path
from statistics import mean
from typing import Any

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"
DEFENSE = PROJECT_ROOT / "defense_artifacts"
TABLES = DEFENSE / "tables"
FIGURES = DEFENSE / "figures"
LOGS = DEFENSE / "logs"
REPORT_INPUTS = DEFENSE / "report_inputs"


def ensure_dirs() -> None:
    for p in (DEFENSE, TABLES, FIGURES, LOGS, REPORT_INPUTS):
        p.mkdir(parents=True, exist_ok=True)


def write_log(lines: list[str]) -> None:
    (LOGS / "prepare_defense_artifacts.log").write_text(
        "\n".join(lines) + "\n", encoding="utf-8"
    )


def read_csv_if_exists(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    return pd.read_csv(path, dtype=str).fillna("")


def parse_metrics_df(df: pd.DataFrame | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if df is None or df.empty:
        return out
    if {"metric", "value"}.issubset(df.columns):
        for _, row in df.iterrows():
            out[str(row["metric"]).strip()] = str(row["value"]).strip()
    return out


def to_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    for row in rows:
        out.append("| " + " | ".join(row) + " |")
    return "\n".join(out) + "\n"


def build_dataset_quality_summary(
    identities_df: pd.DataFrame,
    metrics_map: dict[str, str],
) -> str:
    identity_rows = str(len(identities_df))
    columns_count = str(len(identities_df.columns))
    verified = metrics_map.get("identity_verified_true") or metrics_map.get(
        "verified_identity_rows", "requires manual check"
    )
    unverified = metrics_map.get("identity_verified_false") or metrics_map.get(
        "unverified_identity_rows", "requires manual check"
    )
    duplicates = metrics_map.get("duplicate_id_code_count", "requires manual check")
    audit_issues = metrics_map.get("audit_total_issues", "requires manual check")
    high_issues = metrics_map.get("audit_high_issues", "requires manual check")
    profiles_count = metrics_map.get("build_profiles_count", "requires manual check")

    rows = [
        ["identity rows", identity_rows, "identities_seed.csv"],
        ["columns", columns_count, "identities_seed.csv"],
        ["verified rows", verified, "coursework_dataset_metrics.csv / final_demo_summary.csv"],
        ["unverified rows", unverified, "coursework_dataset_metrics.csv / final_demo_summary.csv"],
        ["duplicate id_code", duplicates, "coursework_dataset_metrics.csv"],
        ["audit issues", audit_issues, "coursework_dataset_metrics.csv"],
        ["high-priority issues", high_issues, "coursework_dataset_metrics.csv"],
        ["build profiles", profiles_count, "final_demo_summary.csv / build_profiles.py"],
    ]
    title = "# Dataset quality summary\n\n"
    return title + to_markdown_table(["Metric", "Value", "Source"], rows)


def build_evaluation_summary(
    final_demo_map: dict[str, str],
    eval_df: pd.DataFrame | None,
) -> str:
    best_profile = final_demo_map.get("best_profile_by_proxy_score", "requires manual check")
    best_proxy = final_demo_map.get("best_proxy_score", "requires manual check")
    weak_profile = final_demo_map.get("weakest_profile_by_proxy_score", "requires manual check")
    weak_proxy = final_demo_map.get("weakest_proxy_score", "requires manual check")
    avg_proxy = final_demo_map.get("average_proxy_score", "requires manual check")
    demo_status = final_demo_map.get("demo_status", "requires manual check")
    profiles_count = final_demo_map.get("evaluation_profiles_count", "requires manual check")
    if profiles_count == "requires manual check" and eval_df is not None:
        profiles_count = str(len(eval_df))

    rows = [
        ["demo_status", demo_status, "final_demo_summary.csv"],
        ["build_profiles_count", profiles_count, "final_demo_summary.csv / recommendation_evaluation_summary.csv"],
        ["best profile by proxy score", best_profile, "final_demo_summary.csv"],
        ["best proxy score", best_proxy, "final_demo_summary.csv"],
        ["weakest profile by proxy score", weak_profile, "final_demo_summary.csv"],
        ["weakest proxy score", weak_proxy, "final_demo_summary.csv"],
        ["average proxy score", avg_proxy, "final_demo_summary.csv"],
    ]
    return "# Evaluation summary\n\n" + to_markdown_table(
        ["Metric", "Value", "Source"], rows
    )


def build_business_to_ml_objectives() -> str:
    rows = [
        [
            "Скоротити час ручного підбору команди",
            "Ранжування top-N кандидатних команд",
            "scripts/run_full_demo.py / src/recommender/",
        ],
        [
            "Пояснити рекомендацію",
            "Score breakdown / explanation",
            "recommendation outputs (demo/evaluation CSV)",
        ],
        [
            "Працювати без ground truth",
            "Proxy-score / pseudo-labeling",
            "simulator/scoring/evaluation",
        ],
        [
            "Підготувати основу для ML",
            "Learning-to-Rank plan",
            "docs / feature engineering",
        ],
    ]
    return "# Business to ML objectives\n\n" + to_markdown_table(
        ["Business objective", "ML objective", "Artifact in project"], rows
    )


def build_ml_canvas() -> str:
    rows = [
        ["Predictive task", "Оцінити релевантність комбінації Identity (та E.G.O) під build profile."],
        ["Decision", "Яку команду показати у top-N для вибраного профілю."],
        ["Value proposition", "Швидший і пояснюваний підбір команди за неповних даних."],
        ["Data sources", "identities_seed.csv, audit reports, E.G.O POC, demo/evaluation outputs."],
        ["Features", "Теги, sins, attack types, quality tiers, team-level coverage/diversity."],
        ["Model", "Rule-based baseline + heuristic combinatorial optimizer (beam/greedy)."],
        ["Metrics", "Proxy metrics: coverage, risk, explainability, overall_proxy_score."],
        ["Deployment", "CLI: run_demo.py (legacy), scripts/run_full_demo.py (main pipeline), FastAPI demo."],
        ["Monitoring", "Seed integrity, audit issues, score drift, schema drift, re-ranking triggers."],
    ]
    return "# ML canvas\n\n" + to_markdown_table(
        ["Section", "Description"], rows
    )


def build_deployment_commands() -> str:
    rows = [
        ["python run_demo.py", "Legacy demo (sample dataset, pseudo-score)."],
        ["python scripts/run_demo_summary.py", "Короткий підсумок legacy/main статусу для захисту."],
        ["python scripts/check_project_consistency.py", "Перевірка структури та ключових артефактів."],
        ["python scripts/run_full_demo.py", "Main coursework pipeline (recommend + optimize + evaluate)."],
        ["uvicorn api.main:app --reload", "Запуск legacy demo API."],
    ]
    return "# Deployment commands\n\n" + to_markdown_table(
        ["Command", "Purpose"], rows
    )


def build_monitoring_plan() -> str:
    rows = [
        ["audit issues", "Якщо high_issues росте >10% за спринт — перегляд taxonomy/parser.", "Контроль деградації якості тегів."],
        ["verified/unverified ratio", "Якщо verified <2% тривалий час — план ручного ревʼю.", "Надійність ключових записів."],
        ["duplicate id_code", "Якщо >0 — блокувати merge та виправляти seed.", "Порушення унікального ключа."],
        ["schema drift", "Якщо columns != template — оновити parser або схему з changelog.", "Сумісність пайплайну."],
        ["recommendation score drift", "Якщо середній top score змінюється аномально — перевірити scoring changes/data shifts.", "Стабільність рекомендацій."],
        ["retraining / re-ranking trigger", "При накопиченні feedback labels — запуск LTR експерименту.", "Перехід від baseline до навчуваного ранжування."],
    ]
    return "# Monitoring plan\n\n" + to_markdown_table(
        ["Metric", "Threshold/action", "Reason"], rows
    )


def build_project_structure_summary() -> str:
    rows = [
        ["data layer", "data/raw + data/interim (seed, metrics, demo/eval outputs)."],
        ["data acquisition layer", "scripts/import_* (wiki.gg/fallback, discovery, diagnostics)."],
        ["data quality layer", "audit/finalize/review queue scripts + taxonomy + passive proposals."],
        ["recommender layer", "src/recommender/: quality-aware scorer + E.G.O + optimizer."],
        ["evaluation layer", "src/recommender/evaluation.py + recommendation_evaluation_*.csv."],
        ["demo/deployment layer", "run_demo.py, scripts/run_full_demo.py, api/main.py."],
        ["documentation layer", "docs/*.md + reports/*.docx/*.pdf."],
    ]
    legacy_vs_main = (
        "## Legacy vs main pipeline\n\n"
        "- **legacy demo:** `run_demo.py` + `api/main.py` + `data/raw/identities_sample.csv`\n"
        "- **main coursework pipeline:** `scripts/run_full_demo.py` + `src/recommender/` + `data/interim/identities_seed.csv`\n"
    )
    return (
        "# Project structure summary\n\n"
        + to_markdown_table(["Layer", "Scope"], rows)
        + "\n"
        + legacy_vs_main
    )


def save_markdown(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def parse_eval_scores(eval_df: pd.DataFrame | None) -> tuple[list[str], list[float]]:
    if eval_df is None or eval_df.empty:
        return [], []
    ids = eval_df["profile_id"].astype(str).tolist() if "profile_id" in eval_df.columns else []
    scores: list[float] = []
    for raw in eval_df.get("best_overall_proxy_score", []):
        try:
            scores.append(float(raw))
        except (TypeError, ValueError):
            scores.append(0.0)
    return ids, scores


def generate_figures(
    identities_df: pd.DataFrame,
    metrics_map: dict[str, str],
    eval_df: pd.DataFrame | None,
    logs: list[str],
) -> None:
    try:
        import matplotlib.pyplot as plt  # type: ignore
    except Exception as exc:  # pragma: no cover
        logs.append(f"[WARN] matplotlib unavailable: {exc}")
        return

    # identity_verification_distribution.png
    verified = int(
        metrics_map.get("identity_verified_true")
        or metrics_map.get("verified_identity_rows")
        or 0
    )
    unverified = int(
        metrics_map.get("identity_verified_false")
        or metrics_map.get("unverified_identity_rows")
        or max(len(identities_df) - verified, 0)
    )
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.bar(["verified", "unverified"], [verified, unverified], color=["#3b82f6", "#94a3b8"])
    ax.set_title("Identity verification distribution")
    ax.set_ylabel("Rows")
    fig.tight_layout()
    fig.savefig(FIGURES / "identity_verification_distribution.png", dpi=150)
    plt.close(fig)

    # build_profile_proxy_scores.png
    profile_ids, proxy_scores = parse_eval_scores(eval_df)
    if profile_ids:
        fig, ax = plt.subplots(figsize=(8, 4))
        ax.bar(profile_ids, proxy_scores, color="#10b981")
        ax.set_title("Build profile proxy scores")
        ax.set_ylabel("Best proxy score")
        ax.set_ylim(0, 100)
        fig.tight_layout()
        fig.savefig(FIGURES / "build_profile_proxy_scores.png", dpi=150)
        plt.close(fig)
    else:
        logs.append("[WARN] build profile proxy scores figure skipped: no evaluation data.")

    # audit_issues_summary.png
    try:
        total = float(metrics_map.get("audit_total_issues", "0"))
        high = float(metrics_map.get("audit_high_issues", "0"))
        medium = float(metrics_map.get("audit_medium_issues", "0"))
        low = float(metrics_map.get("audit_low_issues", "0"))
        if total == 0 and (high + medium + low) == 0:
            raise ValueError("no audit metrics")
        fig, ax = plt.subplots(figsize=(7, 4))
        ax.bar(["high", "medium", "low"], [high, medium, low], color=["#ef4444", "#f59e0b", "#84cc16"])
        ax.set_title("Audit issues summary")
        ax.set_ylabel("Issue rows")
        fig.tight_layout()
        fig.savefig(FIGURES / "audit_issues_summary.png", dpi=150)
        plt.close(fig)
    except Exception:
        logs.append("[WARN] audit_issues_summary figure skipped: metrics not found.")


def build_report_inputs(
    final_demo_map: dict[str, str],
    eval_df: pd.DataFrame | None,
    warnings: list[str],
) -> tuple[str, str]:
    best = final_demo_map.get("best_profile_by_proxy_score", "requires manual check")
    best_score = final_demo_map.get("best_proxy_score", "requires manual check")
    weak = final_demo_map.get("weakest_profile_by_proxy_score", "requires manual check")
    weak_score = final_demo_map.get("weakest_proxy_score", "requires manual check")
    demo_status = final_demo_map.get("demo_status", "requires manual check")
    avg = final_demo_map.get("average_proxy_score", "requires manual check")
    eval_profiles = (
        str(len(eval_df)) if eval_df is not None and not eval_df.empty else "requires manual check"
    )

    defense_summary = (
        "# Defense summary\n\n"
        f"- Статус повного демо: **{demo_status}**.\n"
        f"- Оцінено профілів: **{eval_profiles}**.\n"
        f"- Найкращий профіль за proxy-score: **{best} ({best_score})**.\n"
        f"- Найслабший профіль за proxy-score: **{weak} ({weak_score})**.\n"
        f"- Середній proxy-score: **{avg}**.\n"
        "- Позиціонування: data-centric ML MVP, rule-based baseline, proxy-score, foundation for Learning-to-Rank.\n"
    )

    warning_lines = "\n".join(f"- {w}" for w in warnings) if warnings else "- Немає критичних warning."
    report_insertions = (
        "# Report insertions\n\n"
        "## Що вставити у DOCX/PDF вручну\n\n"
        "1. Таблиці з `defense_artifacts/tables/`:\n"
        "   - `dataset_quality_summary.md`\n"
        "   - `evaluation_summary.md`\n"
        "   - `business_to_ml_objectives.md`\n"
        "   - `ml_canvas.md`\n"
        "   - `deployment_commands.md`\n"
        "   - `monitoring_plan.md`\n"
        "   - `project_structure_summary.md`\n\n"
        "2. Графіки з `defense_artifacts/figures/` (якщо згенеровані).\n"
        "3. Короткий summary нижче для розділу висновків/захисту.\n\n"
        + defense_summary
        + "\n## Warnings\n\n"
        + warning_lines
    )
    return defense_summary, report_insertions


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    ensure_dirs()
    logs: list[str] = []

    identities_path = INTERIM / "identities_seed.csv"
    metrics_path = INTERIM / "coursework_dataset_metrics.csv"
    final_demo_path = INTERIM / "final_demo_summary.csv"
    eval_path = INTERIM / "recommendation_evaluation_summary.csv"

    if not identities_path.is_file():
        logs.append("[ERROR] identities_seed.csv is missing.")
        write_log(logs)
        print("ERROR: identities_seed.csv not found.", file=sys.stderr)
        return 1

    identities_df = pd.read_csv(identities_path, dtype=str).fillna("")
    metrics_df = read_csv_if_exists(metrics_path)
    final_demo_df = read_csv_if_exists(final_demo_path)
    eval_df = read_csv_if_exists(eval_path)

    if metrics_df is None:
        logs.append("[WARN] coursework_dataset_metrics.csv not found.")
    if final_demo_df is None:
        logs.append("[WARN] final_demo_summary.csv not found.")
    if eval_df is None:
        logs.append("[WARN] recommendation_evaluation_summary.csv not found.")

    metrics_map = parse_metrics_df(metrics_df)
    final_demo_map = parse_metrics_df(final_demo_df)

    save_markdown(TABLES / "dataset_quality_summary.md", build_dataset_quality_summary(identities_df, metrics_map))
    save_markdown(TABLES / "evaluation_summary.md", build_evaluation_summary(final_demo_map, eval_df))
    save_markdown(TABLES / "business_to_ml_objectives.md", build_business_to_ml_objectives())
    save_markdown(TABLES / "ml_canvas.md", build_ml_canvas())
    save_markdown(TABLES / "deployment_commands.md", build_deployment_commands())
    save_markdown(TABLES / "monitoring_plan.md", build_monitoring_plan())
    save_markdown(TABLES / "project_structure_summary.md", build_project_structure_summary())

    generate_figures(identities_df, metrics_map, eval_df, logs)

    defense_summary, report_insertions = build_report_inputs(final_demo_map, eval_df, logs)
    save_markdown(REPORT_INPUTS / "defense_summary.md", defense_summary)
    save_markdown(REPORT_INPUTS / "report_insertions.md", report_insertions)

    write_log(logs)
    print("Defense artifacts prepared.")
    print(f"Tables: {TABLES}")
    print(f"Figures: {FIGURES}")
    print(f"Log: {LOGS / 'prepare_defense_artifacts.log'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
