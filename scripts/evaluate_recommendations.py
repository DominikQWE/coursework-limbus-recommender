"""
MVP 0.7.4 — Offline proxy evaluation for optimized build recommendations.

Run from project root:

    python scripts/evaluate_recommendations.py
    python scripts/evaluate_recommendations.py --regenerate
    python scripts/evaluate_recommendations.py --profile bleed
"""

from __future__ import annotations

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.recommender.build_profiles import list_profile_ids
from src.recommender.evaluation import (
    evaluate_profile_results,
    load_teams_from_optimization_csv,
)

SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
EGO_AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "ego_seed_auto.csv"
OPT_SUMMARY = PROJECT_ROOT / "data" / "interim" / "build_optimization_demo_results.csv"
OPT_DETAILS = PROJECT_ROOT / "data" / "interim" / "build_optimization_team_details.csv"
OUT_SUMMARY = PROJECT_ROOT / "data" / "interim" / "recommendation_evaluation_summary.csv"
OUT_DETAILS = PROJECT_ROOT / "data" / "interim" / "recommendation_evaluation_profile_details.csv"

SUMMARY_COLUMNS = [
    "profile_id",
    "profile_name",
    "evaluated_teams",
    "best_team_score",
    "best_overall_proxy_score",
    "avg_overall_proxy_score",
    "avg_core_tag_coverage",
    "avg_secondary_tag_coverage",
    "avg_unique_mechanic_coverage",
    "avg_sin_coverage",
    "avg_ego_coverage",
    "avg_team_diversity",
    "avg_identity_quality",
    "avg_quality_risk_score",
    "avg_passive_uncertainty_score",
    "avg_explainability_score",
    "main_strengths",
    "main_weaknesses",
    "evaluation_notes",
]

DETAIL_COLUMNS = [
    "profile_id",
    "team_rank",
    "team_score",
    "overall_proxy_score",
    "core_tag_coverage",
    "secondary_tag_coverage",
    "unique_mechanic_coverage",
    "sin_coverage",
    "ego_coverage",
    "team_diversity",
    "average_identity_quality",
    "quality_risk_score",
    "passive_uncertainty_score",
    "explainability_score",
    "strengths",
    "weaknesses",
    "notes",
]


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def ego_auto_sha256() -> str:
    if not EGO_AUTO_PATH.is_file():
        return ""
    return hashlib.sha256(EGO_AUTO_PATH.read_bytes()).hexdigest()


def run_regenerate() -> int:
    cmd = [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "demo_optimize_build.py"),
        "--all-profiles",
        "--include-ego",
    ]
    print("Запуск регенерації оптимізації:")
    print("  " + " ".join(cmd))
    return subprocess.call(cmd, cwd=str(PROJECT_ROOT))


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="MVP 0.7.4 offline proxy evaluation for build recommendations"
    )
    parser.add_argument(
        "--regenerate",
        action="store_true",
        help="Run demo_optimize_build.py --all-profiles --include-ego first",
    )
    parser.add_argument("--profile", choices=list_profile_ids(), help="Evaluate one profile only")
    parser.add_argument("--optimization-summary", type=Path, default=OPT_SUMMARY)
    parser.add_argument("--optimization-details", type=Path, default=OPT_DETAILS)
    parser.add_argument("--output", type=Path, default=OUT_SUMMARY)
    parser.add_argument("--details-output", type=Path, default=OUT_DETAILS)
    args = parser.parse_args()

    if not SEED_PATH.is_file():
        print(f"Відсутній seed: {SEED_PATH}", file=sys.stderr)
        return 1

    sha_before = seed_sha256()
    ego_sha_before = ego_auto_sha256()

    if args.regenerate:
        rc = run_regenerate()
        if rc != 0:
            print(f"Регенерація завершилась з кодом {rc}", file=sys.stderr)
            return rc

    if not args.optimization_summary.is_file():
        print(
            f"Відсутній {args.optimization_summary}. "
            "Запустіть: python scripts/demo_optimize_build.py --all-profiles --include-ego",
            file=sys.stderr,
        )
        return 1
    if not args.optimization_details.is_file():
        print(f"Відсутній {args.optimization_details}", file=sys.stderr)
        return 1

    print("=== MVP 0.7.4 — offline proxy evaluation ===\n")

    teams_by_profile = load_teams_from_optimization_csv(
        args.optimization_summary,
        args.optimization_details,
        profile_filter=args.profile,
        include_ego=True,
    )

    if not teams_by_profile:
        print("Немає команд для оцінки.", file=sys.stderr)
        return 1

    summary_rows: list[dict[str, str]] = []
    detail_rows: list[dict[str, str]] = []

    for profile_id in sorted(teams_by_profile.keys()):
        teams = teams_by_profile[profile_id]
        profile_summary, team_metrics = evaluate_profile_results(profile_id, teams)
        summary_rows.append(
            {k: str(v) for k, v in profile_summary.to_summary_row().items()}
        )
        for tm in team_metrics:
            detail_rows.append({k: str(v) for k, v in tm.to_detail_row().items()})

    args.output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS).to_csv(
        args.output, index=False, encoding="utf-8"
    )
    pd.DataFrame(detail_rows, columns=DETAIL_COLUMNS).to_csv(
        args.details_output, index=False, encoding="utf-8"
    )

    sha_after = seed_sha256()
    ego_sha_after = ego_auto_sha256()

    # Rank profiles by best overall proxy score
    ranked = sorted(
        summary_rows,
        key=lambda r: float(r.get("best_overall_proxy_score") or 0),
        reverse=True,
    )
    weakest = sorted(
        summary_rows,
        key=lambda r: float(r.get("best_overall_proxy_score") or 0),
    )

    print("Створено/оновлено:")
    print("  - src/recommender/evaluation.py")
    print("  - scripts/evaluate_recommendations.py")
    print(f"  - {args.output.relative_to(PROJECT_ROOT)}")
    print(f"  - {args.details_output.relative_to(PROJECT_ROOT)}")

    print(f"\nПрофілів оцінено: {len(summary_rows)}")
    print(f"Рядків recommendation_evaluation_summary.csv: {len(summary_rows)}")
    print(f"Рядків recommendation_evaluation_profile_details.csv: {len(detail_rows)}")

    print("\nНайкращі профілі (best overall_proxy_score):")
    for row in ranked[:3]:
        strengths = row.get("main_strengths", "—")
        if len(strengths) > 70:
            strengths = strengths[:67] + "…"
        print(f"  - {row['profile_id']}: {row['best_overall_proxy_score']} ({strengths})")

    print("\nНайслабші профілі:")
    for row in weakest[:3]:
        print(
            f"  - {row['profile_id']}: {row['best_overall_proxy_score']} — "
            f"{row['main_weaknesses']}"
        )

    # NaN check on details
    details_df = pd.read_csv(args.details_output)
    numeric_cols = [
        "overall_proxy_score",
        "core_tag_coverage",
        "secondary_tag_coverage",
        "sin_coverage",
        "ego_coverage",
    ]
    nan_issues = []
    for col in numeric_cols:
        if col in details_df.columns and details_df[col].isna().any():
            nan_issues.append(col)
    if nan_issues:
        print(f"\n⚠ NaN у колонках: {', '.join(nan_issues)}")
    else:
        print("\nПеревірка NaN: ключові метрики без NaN")

    print(f"\nSHA256 identities_seed.csv: {sha_before}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ'}")
    print(f"ego_seed_auto.csv без змін: {'так' if ego_sha_before == ego_sha_after else 'НІ'}")

    print("\nВідомі обмеження:")
    print("  - proxy-метрики, не supervised accuracy")
    print("  - E.G.O датасет лише POC (5 рядків)")
    print("  - немає player feedback / ground truth labels")

    print("\nНаступний крок: MVP 0.7.5 — demo readiness package and final report update")

    return 0 if sha_before == sha_after and ego_sha_before == ego_sha_after else 1


if __name__ == "__main__":
    raise SystemExit(main())
