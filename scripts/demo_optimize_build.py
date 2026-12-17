"""
MVP 0.7.3 — Combinatorial build optimizer demo CLI.

Run from project root:

    python scripts/demo_optimize_build.py --profile bleed --team-size 6 --include-ego
    python scripts/demo_optimize_build.py --all-profiles --include-ego
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.recommender.build_profiles import list_profile_ids
from src.recommender.combinatorial_optimizer import optimize_build
from src.recommender.ego_recommender import load_ego_dataset
from src.recommender.quality_aware_recommender import QualityAwareRecommender

SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
EGO_AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "ego_seed_auto.csv"
OUT_SUMMARY = PROJECT_ROOT / "data" / "interim" / "build_optimization_demo_results.csv"
OUT_DETAILS = PROJECT_ROOT / "data" / "interim" / "build_optimization_team_details.csv"

ALL_PROFILES = list_profile_ids()

SUMMARY_COLUMNS = [
    "profile_id",
    "profile_name",
    "team_rank",
    "team_score",
    "team_members",
    "identity_score_sum",
    "core_tag_coverage_bonus",
    "secondary_tag_coverage_bonus",
    "unique_mechanic_bonus",
    "sin_resource_coverage_bonus",
    "ego_compatibility_bonus",
    "sinner_diversity_bonus",
    "quality_risk_penalty",
    "passive_uncertainty_penalty",
    "covered_core_tags",
    "covered_secondary_tags",
    "covered_unique_mechanics",
    "sin_generation_summary",
    "ego_recommendation_summary",
    "quality_risk_summary",
    "explanation_uk",
]

DETAIL_COLUMNS = [
    "profile_id",
    "team_rank",
    "member_rank",
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "individual_score",
    "quality_tier",
    "is_verified",
    "audit_priority",
    "matched_core_tags",
    "matched_secondary_tags",
    "matched_unique_mechanics",
    "recommended_ego",
    "ego_score",
    "ego_cost",
    "notes",
]


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def ego_auto_sha256() -> str:
    if not EGO_AUTO_PATH.is_file():
        return ""
    return hashlib.sha256(EGO_AUTO_PATH.read_bytes()).hexdigest()


def print_optimized_team(result) -> None:
    print(
        f"\n--- Команда #{result.team_rank} | профіль «{result.profile_name}» | "
        f"score={result.team_score:.2f} ---"
    )
    print(f"  Учасники: {result.team_members}")
    print(
        f"  Компоненти: identity_sum={result.identity_score_sum:.2f}; "
        f"core_bonus={result.core_tag_coverage_bonus:.2f}; "
        f"sec_bonus={result.secondary_tag_coverage_bonus:.2f}; "
        f"unique={result.unique_mechanic_bonus:.2f}; "
        f"sin={result.sin_resource_coverage_bonus:.2f}; "
        f"ego={result.ego_compatibility_bonus:.2f}; "
        f"diversity={result.sinner_diversity_bonus:.2f}; "
        f"risk_penalty=-{result.quality_risk_penalty:.2f}; "
        f"passive_penalty=-{result.passive_uncertainty_penalty:.2f}"
    )
    print(f"  Ядро: {result.covered_core_tags or '—'}")
    print(f"  Другорядні: {result.covered_secondary_tags or '—'}")
    print(f"  Унікальні механіки: {result.covered_unique_mechanics or '—'}")
    print(f"  Гріхи (proxy): {result.sin_generation_summary}")
    print(f"  E.G.O: {result.ego_recommendation_summary}")
    print(f"  Ризики: {result.quality_risk_summary}")
    print(f"\n  Пояснення: {result.explanation_uk}")

    print("\n  Деталі учасників:")
    for i, m in enumerate(result.member_details, start=1):
        verified = "✓" if m.is_verified else "—"
        ego_txt = ""
        if m.recommended_ego:
            ego_txt = f" | E.G.O: {m.recommended_ego} (score={m.ego_score:.2f}, cost={m.ego_cost})"
        print(
            f"    {i}. {m.display_name} ({m.sinner}) — score={m.individual_score:.2f}, "
            f"tier={m.quality_tier}, verified={verified}{ego_txt}"
        )
        if m.notes:
            print(f"       ⚠ {m.notes}")


def result_to_rows(result) -> tuple[dict[str, str], list[dict[str, str]]]:
    summary = {k: str(v) for k, v in result.to_summary_row().items()}
    details: list[dict[str, str]] = []
    for i, m in enumerate(result.member_details, start=1):
        details.append(
            {
                "profile_id": result.profile_id,
                "team_rank": str(result.team_rank),
                "member_rank": str(i),
                "id_code": m.id_code,
                "display_name": m.display_name,
                "sinner": m.sinner,
                "archetype": m.archetype,
                "individual_score": str(round(m.individual_score, 4)),
                "quality_tier": m.quality_tier,
                "is_verified": str(m.is_verified),
                "audit_priority": m.audit_priority,
                "matched_core_tags": ";".join(m.matched_core_tags),
                "matched_secondary_tags": ";".join(m.matched_secondary_tags),
                "matched_unique_mechanics": ";".join(m.matched_unique_mechanics),
                "recommended_ego": m.recommended_ego,
                "ego_score": str(round(m.ego_score, 4)),
                "ego_cost": m.ego_cost,
                "notes": m.notes,
            }
        )
    return summary, details


def run_profile_demo(
    engine: QualityAwareRecommender,
    profile_id: str,
    team_size: int,
    candidate_pool_size: int,
    include_ego: bool,
    top_teams: int,
    strategy: str,
) -> tuple[list[dict[str, str]], list[dict[str, str]], str]:
    print(f"\n{'=' * 60}")
    print(f"Оптимізація профілю: {profile_id}")
    print(f"{'=' * 60}")

    teams = optimize_build(
        profile_id,
        team_size=team_size,
        candidate_pool_size=candidate_pool_size,
        include_ego=include_ego,
        strategy=strategy,
        top_teams=top_teams,
        recommender=engine,
    )

    if not teams:
        print("  (немає результатів — перевірте candidate pool)")
        return [], [], ""

    summaries: list[dict[str, str]] = []
    all_details: list[dict[str, str]] = []
    for team in teams:
        print_optimized_team(team)
        s, d = result_to_rows(team)
        summaries.append(s)
        all_details.extend(d)

    cmd = (
        f"python scripts/demo_optimize_build.py --profile {profile_id} "
        f"--team-size {team_size}"
    )
    if include_ego:
        cmd += " --include-ego"
    cmd += f" --candidate-pool-size {candidate_pool_size} --top-teams {top_teams}"
    return summaries, all_details, cmd


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="MVP 0.7.3 combinatorial build optimizer demo"
    )
    parser.add_argument("--profile", choices=ALL_PROFILES, help="Build profile id")
    parser.add_argument("--team-size", type=int, default=6, help="Team size")
    parser.add_argument(
        "--candidate-pool-size",
        type=int,
        default=40,
        help="Top identities in candidate pool",
    )
    parser.add_argument(
        "--include-ego",
        action="store_true",
        help="Include E.G.O compatibility in team score",
    )
    parser.add_argument("--top-teams", type=int, default=3, help="Number of top teams to return")
    parser.add_argument(
        "--strategy",
        choices=["beam", "greedy"],
        default="beam",
        help="Search strategy",
    )
    parser.add_argument(
        "--all-profiles",
        action="store_true",
        help="Optimize all build profiles",
    )
    parser.add_argument("--output", type=Path, default=OUT_SUMMARY)
    parser.add_argument("--details-output", type=Path, default=OUT_DETAILS)
    parser.add_argument("--builder-request", metavar="JSON", help="Read /builder/build input from a file or - for stdin")
    args = parser.parse_args()

    if args.builder_request is not None:
        from fastapi import HTTPException
        from pydantic import ValidationError

        from api.team_builder import BuildRequest, build_mechanical_team

        try:
            raw = sys.stdin.read() if args.builder_request == "-" else Path(args.builder_request).read_bytes()
            report = build_mechanical_team(BuildRequest.model_validate_json(raw))
        except HTTPException as error:
            parser.exit(1, f"{error.detail}\n")
        except (OSError, ValidationError) as error:
            parser.exit(1, f"{error}\n")
        print(json.dumps(report, ensure_ascii=False, allow_nan=False))
        return 0

    if not SEED_PATH.is_file():
        print(f"Відсутній seed: {SEED_PATH}", file=sys.stderr)
        return 1

    if not args.profile and not args.all_profiles:
        parser.print_help()
        return 1

    sha_before = seed_sha256()
    ego_sha_before = ego_auto_sha256()

    engine = QualityAwareRecommender()
    ego_df = load_ego_dataset()

    all_summaries: list[dict[str, str]] = []
    all_details: list[dict[str, str]] = []
    demo_commands: list[str] = []
    profiles_run: list[str] = []

    profiles = ALL_PROFILES if args.all_profiles else [args.profile]

    for profile_id in profiles:
        summaries, details, cmd = run_profile_demo(
            engine,
            profile_id,
            team_size=args.team_size,
            candidate_pool_size=args.candidate_pool_size,
            include_ego=args.include_ego,
            top_teams=args.top_teams,
            strategy=args.strategy,
        )
        all_summaries.extend(summaries)
        all_details.extend(details)
        if cmd:
            demo_commands.append(cmd)
            profiles_run.append(profile_id)

    if all_summaries:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(all_summaries, columns=SUMMARY_COLUMNS).to_csv(
            args.output, index=False, encoding="utf-8"
        )
    if all_details:
        args.details_output.parent.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(all_details, columns=DETAIL_COLUMNS).to_csv(
            args.details_output, index=False, encoding="utf-8"
        )

    sha_after = seed_sha256()
    ego_sha_after = ego_auto_sha256()

    print("\n" + "=" * 60)
    print("Підсумок MVP 0.7.3 — combinatorial build optimizer")
    print("=" * 60)

    print("\nСтворено/оновлено:")
    print("  - src/recommender/combinatorial_optimizer.py")
    print("  - scripts/demo_optimize_build.py")
    if all_summaries:
        print(f"  - {args.output.relative_to(PROJECT_ROOT)}")
    if all_details:
        print(f"  - {args.details_output.relative_to(PROJECT_ROOT)}")

    print(f"\nЗавантажено E.G.O рядків: {len(ego_df)}")

    print("\nКоманди демо:")
    for c in demo_commands:
        print(f"  - {c}")

    print(f"\nПрофілі оптимізовано: {', '.join(profiles_run) or '—'}")
    print(f"Рядків build_optimization_demo_results.csv: {len(all_summaries)}")
    print(f"Рядків build_optimization_team_details.csv: {len(all_details)}")

    print(f"\nSHA256 identities_seed.csv: {sha_before}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ'}")
    print(f"ego_seed_auto.csv без змін: {'так' if ego_sha_before == ego_sha_after else 'НІ'}")

    print("\nВідомі обмеження:")
    print("  - E.G.O датасет лише POC (5 рядків)")
    print("  - оптимізатор використовує евристичний scoring, не exhaustive search")
    print("  - немає розміченого ground truth для команд")
    print("  - генерація гріхів команди — проксі за skill_*_sin")

    print("\nНаступний крок: MVP 0.7.4 — recommendation evaluation metrics")

    ok = sha_before == sha_after and ego_sha_before == ego_sha_after
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
