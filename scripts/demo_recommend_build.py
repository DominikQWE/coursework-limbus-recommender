"""
MVP 0.7.0 — Demo CLI for quality-aware identity build recommendations.

Run from project root:

    python scripts/demo_recommend_build.py --profile bleed --top-n 10
    python scripts/demo_recommend_build.py --all-demos
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.recommender.build_profiles import list_profile_ids
from src.recommender.quality_aware_recommender import QualityAwareRecommender

SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
OUT_CSV = PROJECT_ROOT / "data" / "interim" / "recommendation_demo_results.csv"

RESULT_COLUMNS = [
    "demo_id",
    "result_type",
    "profile_id",
    "rank",
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "total_score",
    "matched_core_tags",
    "matched_secondary_tags",
    "matched_passive_tags",
    "matched_unique_mechanics",
    "matched_attack_types",
    "matched_sins",
    "quality_tier",
    "is_verified",
    "audit_priority",
    "explanation",
    "source_url",
]

ALL_PROFILES = list_profile_ids()


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def verified_distribution() -> dict[str, int]:
    df = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    out: dict[str, int] = {}
    for raw, n in df["is_verified"].value_counts().items():
        key = str(raw).strip().lower()
        if key in {"true", "1", "yes"}:
            out["true"] = int(n)
        elif key in {"false", "0", "no"}:
            out["false"] = int(n)
    return out


def row_from_rec(demo_id: str, profile_id: str, rec: dict, result_type: str) -> dict[str, str]:
    return {
        "demo_id": demo_id,
        "result_type": result_type,
        "profile_id": profile_id,
        "rank": str(rec.get("rank", "")),
        "id_code": str(rec.get("id_code", "")),
        "display_name": str(rec.get("display_name", "")),
        "sinner": str(rec.get("sinner", "")),
        "archetype": str(rec.get("archetype", "")),
        "total_score": str(rec.get("total_score", "")),
        "matched_core_tags": str(rec.get("matched_core_tags", "")),
        "matched_secondary_tags": str(rec.get("matched_secondary_tags", "")),
        "matched_passive_tags": str(rec.get("matched_passive_tags", "")),
        "matched_unique_mechanics": str(rec.get("matched_unique_mechanics", "")),
        "matched_attack_types": str(rec.get("matched_attack_types", "")),
        "matched_sins": str(rec.get("matched_sins", "")),
        "quality_tier": str(rec.get("quality_tier", "")),
        "is_verified": str(rec.get("is_verified", "")),
        "audit_priority": str(rec.get("audit_priority", "")),
        "explanation": str(rec.get("explanation", "")),
        "source_url": str(rec.get("source_url", "")),
    }


def print_identity_recommendations(profile_id: str, recs: list[dict]) -> None:
    print(f"\n--- Рекомендації: профіль «{profile_id}» (топ {len(recs)}) ---")
    if not recs:
        print("  (немає результатів)")
        return
    for rec in recs:
        print(
            f"  {rec['rank']}. {rec['display_name']} ({rec['sinner']}) "
            f"— score={rec['total_score']}, tier={rec['quality_tier']}, "
            f"verified={rec['is_verified']}"
        )
        print(f"     {rec['explanation']}")


def print_team_recommendation(profile_id: str, team) -> None:
    print(f"\n--- Команда: профіль «{profile_id}» ({len(team.members)} учасників) ---")
    print(f"  Сумарний score: {team.total_score:.2f}")
    print(f"  {team.explanation}")
    for m in team.members:
        print(
            f"  {m['rank']}. {m['display_name']} ({m['sinner']}) — score={m['total_score']}"
        )


def run_single_demo(
    engine: QualityAwareRecommender,
    profile_id: str,
    top_n: int,
    team_size: int | None,
    require_verified: bool,
    allow_unverified: bool,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    if team_size:
        demo_id = f"{profile_id}_team_{team_size}"
        team = engine.recommend_team(
            profile_id,
            team_size=team_size,
            require_verified=require_verified,
            allow_unverified=allow_unverified,
        )
        print_team_recommendation(profile_id, team)
        summary = team.to_summary_dict(profile_id)
        rows.append(row_from_rec(demo_id, profile_id, summary, "team"))
        for m in team.members:
            rows.append(row_from_rec(demo_id, profile_id, m, "identity"))
    else:
        demo_id = f"{profile_id}_top_{top_n}"
        recs = engine.recommend_identities(
            build_profile_id=profile_id,
            top_n=top_n,
            require_verified=require_verified,
            allow_unverified=allow_unverified,
        )
        print_identity_recommendations(profile_id, recs)
        for rec in recs:
            rows.append(row_from_rec(demo_id, profile_id, rec, "identity"))
    return rows


def run_all_demos(engine: QualityAwareRecommender) -> list[dict[str, str]]:
    all_rows: list[dict[str, str]] = []
    for profile_id in ALL_PROFILES:
        all_rows.extend(
            run_single_demo(
                engine,
                profile_id,
                top_n=10,
                team_size=None,
                require_verified=False,
                allow_unverified=True,
            )
        )
    team_rows = run_single_demo(
        engine, "tremor", top_n=0, team_size=6, require_verified=False, allow_unverified=True
    )
    all_rows.extend(team_rows)
    return all_rows


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="MVP 0.7.0 quality-aware build recommender demo")
    parser.add_argument("--profile", choices=ALL_PROFILES, help="Build profile id")
    parser.add_argument("--top-n", type=int, default=10, help="Number of identity recommendations")
    parser.add_argument("--team-size", type=int, default=0, help="If >0, recommend a team")
    parser.add_argument("--require-verified", action="store_true", help="Only verified identities")
    parser.add_argument(
        "--allow-unverified",
        action="store_true",
        default=True,
        help="Include unverified rows (default: true)",
    )
    parser.add_argument(
        "--no-allow-unverified",
        action="store_false",
        dest="allow_unverified",
        help="Exclude unverified identities",
    )
    parser.add_argument(
        "--all-demos",
        action="store_true",
        help="Run demo for all profiles (top 10 each) + tremor team",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=OUT_CSV,
        help="CSV path for demo results",
    )
    args = parser.parse_args()

    if not SEED_PATH.is_file():
        print(f"Відсутній seed: {SEED_PATH}", file=sys.stderr)
        return 1

    sha_before = seed_sha256()
    verified_before = verified_distribution()

    engine = QualityAwareRecommender()
    demo_commands: list[str] = []

    if args.all_demos:
        print("=== MVP 0.7.0 — демо всіх профілів ===")
        rows = run_all_demos(engine)
        demo_commands.append("python scripts/demo_recommend_build.py --all-demos")
    elif args.profile:
        team_size = args.team_size if args.team_size > 0 else None
        print(f"=== MVP 0.7.0 — демо профіль {args.profile} ===")
        rows = run_single_demo(
            engine,
            args.profile,
            top_n=args.top_n,
            team_size=team_size,
            require_verified=args.require_verified,
            allow_unverified=args.allow_unverified,
        )
        cmd = f"python scripts/demo_recommend_build.py --profile {args.profile}"
        if team_size:
            cmd += f" --team-size {team_size}"
        else:
            cmd += f" --top-n {args.top_n}"
        demo_commands.append(cmd)
    else:
        parser.print_help()
        return 1

    out_df = pd.DataFrame(rows, columns=RESULT_COLUMNS)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(args.output, index=False, encoding="utf-8")

    sha_after = seed_sha256()
    verified_after = verified_distribution()
    identity_rows = int((out_df["result_type"] == "identity").sum())
    profiles_covered = sorted(out_df["profile_id"].unique().tolist())

    print("\n=== Підсумок MVP 0.7.0 ===")
    print("Створено/оновлено:")
    print("  - src/recommender/build_profiles.py")
    print("  - src/recommender/quality_aware_recommender.py")
    print("  - src/recommender/__init__.py")
    print("  - scripts/demo_recommend_build.py")
    print(f"  - {args.output.relative_to(PROJECT_ROOT)}")
    print("  - docs/recommender_mvp_0_7.md")
    print("\nКоманди демо:")
    for c in demo_commands:
        print(f"  - {c}")
    print(f"\nРядків рекомендацій у CSV: {len(out_df)} (identity: {identity_rows})")
    print(f"Профілі: {', '.join(profiles_covered)}")
    print(f"\nSHA256 identities_seed.csv: {sha_before}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ'}")
    print(f"is_verified: {verified_before} → {verified_after}")
    print(
        "\nВисновок: MVP 0.7.0 надає демонстраційний quality-aware recommendation engine "
        "над замороженим identity dataset."
    )

    ok = (
        sha_before == sha_after
        and verified_before == verified_after
        and len(pd.read_csv(SEED_PATH)) == 175
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
