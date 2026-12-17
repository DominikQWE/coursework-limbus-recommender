"""
MVP 0.7.0 / 0.7.2 — Demo CLI for quality-aware identity + optional E.G.O recommendations.

Run from project root:

    python scripts/demo_recommend_build.py --profile bleed --top-n 10
    python scripts/demo_recommend_build.py --profile bleed --team-size 6 --include-ego
    python scripts/demo_recommend_build.py --profile bleed --ego-only
    python scripts/demo_recommend_build.py --all-demos --include-ego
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
from src.recommender.ego_recommender import (
    load_ego_dataset,
    recommend_ego_for_identity,
    score_ego_for_profile,
)
from src.recommender.build_profiles import get_build_profile
from src.recommender.quality_aware_recommender import QualityAwareRecommender

SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
EGO_AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "ego_seed_auto.csv"
OUT_CSV = PROJECT_ROOT / "data" / "interim" / "recommendation_demo_results.csv"
EGO_OUT_CSV = PROJECT_ROOT / "data" / "interim" / "ego_recommendation_demo_results.csv"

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

EGO_RESULT_COLUMNS = [
    "demo_id",
    "result_type",
    "profile_id",
    "rank",
    "identity_id_code",
    "ego_id_code",
    "ego_name",
    "sinner",
    "total_score",
    "matched_core_tags",
    "matched_secondary_tags",
    "matched_status_tags",
    "matched_unique_mechanics",
    "matched_sins",
    "matched_attack_types",
    "sin_resource_cost",
    "resource_match_score",
    "missing_sins",
    "is_verified",
    "unknown_field_count",
    "warnings",
    "explanation",
    "source_url",
]

ALL_PROFILES = list_profile_ids()


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def ego_auto_sha256() -> str:
    if not EGO_AUTO_PATH.is_file():
        return ""
    return hashlib.sha256(EGO_AUTO_PATH.read_bytes()).hexdigest()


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
        "id_code": str(rec.get("id_code", rec.get("ego_id_code", ""))),
        "display_name": str(rec.get("display_name", rec.get("ego_name", ""))),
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


def row_from_ego_rec(demo_id: str, profile_id: str, rec: dict, result_type: str) -> dict[str, str]:
    return {
        "demo_id": demo_id,
        "result_type": result_type,
        "profile_id": profile_id,
        "rank": str(rec.get("rank", "")),
        "identity_id_code": str(rec.get("identity_id_code", "")),
        "ego_id_code": str(rec.get("ego_id_code", "")),
        "ego_name": str(rec.get("ego_name", "")),
        "sinner": str(rec.get("sinner", "")),
        "total_score": str(rec.get("total_score", "")),
        "matched_core_tags": str(rec.get("matched_core_tags", "")),
        "matched_secondary_tags": str(rec.get("matched_secondary_tags", "")),
        "matched_status_tags": str(rec.get("matched_status_tags", "")),
        "matched_unique_mechanics": str(rec.get("matched_unique_mechanics", "")),
        "matched_sins": str(rec.get("matched_sins", "")),
        "matched_attack_types": str(rec.get("matched_attack_types", "")),
        "sin_resource_cost": str(rec.get("sin_resource_cost", "")),
        "resource_match_score": str(rec.get("resource_match_score", "")),
        "missing_sins": str(rec.get("missing_sins", "")),
        "is_verified": str(rec.get("is_verified", "")),
        "unknown_field_count": str(rec.get("unknown_field_count", "")),
        "warnings": str(rec.get("warnings", "")),
        "explanation": str(rec.get("explanation", "")),
        "source_url": str(rec.get("source_url", "")),
    }


def print_identity_recommendations(profile_id: str, recs: list[dict]) -> None:
    print(f"\n--- Рекомендації Identity: профіль «{profile_id}» (топ {len(recs)}) ---")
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


def print_team_recommendation(profile_id: str, team, include_ego: bool) -> None:
    print(f"\n--- Команда Identity: профіль «{profile_id}» ({len(team.members)} учасників) ---")
    print(f"  Сумарний score: {team.total_score:.2f}")
    print(f"  {team.explanation}")
    for m in team.members:
        print(
            f"  {m['rank']}. {m['display_name']} ({m['sinner']}) — score={m['total_score']}"
        )

    if not include_ego:
        return

    print(f"\n--- Проксі генерації гріхів команди (skill sin coverage) ---")
    tsg = team.team_sin_generation or {}
    counts = tsg.get("sin_generation_counts", {})
    active = {k: v for k, v in counts.items() if v}
    print(f"  Лічильники: {active or '—'}")
    print(f"  Покриті гріхи: {', '.join(tsg.get('covered_sins', [])) or '—'}")
    print(f"  {team.ego_resource_coverage or '—'}")

    print(f"\n--- Рекомендовані E.G.O по учасниках ---")
    if not team.ego_per_member:
        print("  (немає E.G.O у датасеті для Sinners команди)")
        return
    for member in team.ego_per_member:
        print(f"\n  Identity: {member['display_name']} ({member['sinner']})")
        options = member.get("ego_options") or []
        if not options:
            print("    E.G.O не знайдено для цього Sinner")
            continue
        for ego in options:
            warn = ego.get("warnings", "")
            warn_txt = f" ⚠ {warn}" if warn else ""
            print(
                f"    {ego['rank']}. {ego['ego_name']} — score={ego['total_score']}, "
                f"вартість={ego.get('sin_resource_cost', '—')}, "
                f"ресурси={ego.get('resource_match_score', '—')}{warn_txt}"
            )
            print(f"       теги: {ego.get('matched_core_tags', '—')}")
            print(f"       {ego.get('explanation', '')}")


def print_ego_only(profile_id: str, ego_recs: list[dict]) -> None:
    print(f"\n--- Рекомендації E.G.O: профіль «{profile_id}» (усі наявні в POC) ---")
    if not ego_recs:
        print("  (немає E.G.O у датасеті)")
        return
    for rec in ego_recs:
        print(
            f"  {rec['rank']}. {rec['ego_name']} ({rec['sinner']}) — score={rec['total_score']}, "
            f"вартість={rec.get('sin_resource_cost', '—')}"
        )
        print(f"     {rec.get('explanation', '')}")
        if rec.get("warnings"):
            print(f"     ⚠ {rec['warnings']}")


def run_ego_only_demo(
    profile_id: str,
    top_n: int,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    ego_df = load_ego_dataset()
    profile = get_build_profile(profile_id)
    demo_id = f"{profile_id}_ego_only_{top_n}"
    ego_rows: list[dict[str, str]] = []
    identity_rows: list[dict[str, str]] = []

    if ego_df.empty:
        print_ego_only(profile_id, [])
        return identity_rows, ego_rows

    scored: list[dict] = []
    for _, ego_row in ego_df.iterrows():
        result = score_ego_for_profile(ego_row, profile)
        scored.append(result)

    scored.sort(key=lambda r: r.total_score, reverse=True)
    for i, result in enumerate(scored[:top_n]):
        rec = dict(result.to_recommendation_dict(i + 1))
        ego_rows.append(row_from_ego_rec(demo_id, profile_id, rec, "ego"))
    print_ego_only(
        profile_id,
        [result.to_recommendation_dict(i + 1) for i, result in enumerate(scored[:top_n])],
    )
    return identity_rows, ego_rows


def run_single_demo(
    engine: QualityAwareRecommender,
    profile_id: str,
    top_n: int,
    team_size: int | None,
    require_verified: bool,
    allow_unverified: bool,
    include_ego: bool,
    ego_top_n: int,
    ego_only: bool,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    if ego_only:
        return run_ego_only_demo(profile_id, top_n)

    rows: list[dict[str, str]] = []
    ego_rows: list[dict[str, str]] = []

    if team_size:
        demo_id = f"{profile_id}_team_{team_size}" + ("_ego" if include_ego else "")
        team = engine.recommend_team(
            profile_id,
            team_size=team_size,
            require_verified=require_verified,
            allow_unverified=allow_unverified,
            include_ego=include_ego,
            ego_top_n=ego_top_n,
        )
        print_team_recommendation(profile_id, team, include_ego)
        summary = team.to_summary_dict(profile_id)
        rows.append(row_from_rec(demo_id, profile_id, summary, "team"))
        for m in team.members:
            rows.append(row_from_rec(demo_id, profile_id, m, "identity"))
        if include_ego:
            for rec in team.ego_recommendations:
                ego_rows.append(row_from_ego_rec(demo_id, profile_id, rec, "ego"))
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
        if include_ego:
            ego_df = load_ego_dataset()
            profile = get_build_profile(profile_id)
            for rec in recs:
                id_code = rec.get("id_code", "")
                id_row = engine.identities[engine.identities["id_code"] == id_code]
                if id_row.empty:
                    continue
                ego_recs = recommend_ego_for_identity(
                    id_row.iloc[0], profile, ego_df, top_n=ego_top_n
                )
                for er in ego_recs:
                    ego_rows.append(row_from_ego_rec(demo_id, profile_id, er, "ego"))

    return rows, ego_rows


def run_all_demos(
    engine: QualityAwareRecommender,
    include_ego: bool,
    ego_top_n: int,
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    all_rows: list[dict[str, str]] = []
    all_ego: list[dict[str, str]] = []
    for profile_id in ALL_PROFILES:
        id_rows, ego_rows = run_single_demo(
            engine,
            profile_id,
            top_n=10,
            team_size=None,
            require_verified=False,
            allow_unverified=True,
            include_ego=False,
            ego_top_n=ego_top_n,
            ego_only=False,
        )
        all_rows.extend(id_rows)
    team_id, team_ego = run_single_demo(
        engine,
        "tremor",
        top_n=0,
        team_size=6,
        require_verified=False,
        allow_unverified=True,
        include_ego=include_ego,
        ego_top_n=ego_top_n,
        ego_only=False,
    )
    all_rows.extend(team_id)
    all_ego.extend(team_ego)
    if include_ego:
        for profile_id in ("bleed", "rupture"):
            _, ego_rows = run_single_demo(
                engine,
                profile_id,
                top_n=0,
                team_size=6,
                require_verified=False,
                allow_unverified=True,
                include_ego=True,
                ego_top_n=ego_top_n,
                ego_only=False,
            )
            all_ego.extend(ego_rows)
    return all_rows, all_ego


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(
        description="MVP 0.7.0/0.7.2 quality-aware build recommender demo"
    )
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
        "--include-ego",
        action="store_true",
        help="Include E.G.O recommendations (MVP 0.7.2)",
    )
    parser.add_argument(
        "--ego-top-n",
        type=int,
        default=2,
        help="Max E.G.O per Sinner when --include-ego",
    )
    parser.add_argument(
        "--ego-only",
        action="store_true",
        help="Only score available E.G.O for profile (no identity team)",
    )
    parser.add_argument(
        "--all-demos",
        action="store_true",
        help="Run demo for all profiles (top 10 each) + tremor team",
    )
    parser.add_argument("--output", type=Path, default=OUT_CSV, help="Identity demo CSV")
    parser.add_argument(
        "--ego-output",
        type=Path,
        default=EGO_OUT_CSV,
        help="E.G.O demo CSV",
    )
    args = parser.parse_args()

    if not SEED_PATH.is_file():
        print(f"Відсутній seed: {SEED_PATH}", file=sys.stderr)
        return 1

    sha_before = seed_sha256()
    ego_sha_before = ego_auto_sha256()
    verified_before = verified_distribution()

    engine = QualityAwareRecommender()
    ego_df = load_ego_dataset()
    demo_commands: list[str] = []
    identity_rows: list[dict[str, str]] = []
    ego_rows: list[dict[str, str]] = []

    if args.all_demos:
        print("=== MVP 0.7.2 — демо всіх профілів ===")
        identity_rows, ego_rows = run_all_demos(
            engine, include_ego=args.include_ego, ego_top_n=args.ego_top_n
        )
        demo_commands.append(
            "python scripts/demo_recommend_build.py --all-demos"
            + (" --include-ego" if args.include_ego else "")
        )
    elif args.profile:
        team_size = args.team_size if args.team_size > 0 else None
        label = "0.7.2" if args.include_ego or args.ego_only else "0.7.0"
        print(f"=== MVP {label} — демо профіль {args.profile} ===")
        identity_rows, ego_rows = run_single_demo(
            engine,
            args.profile,
            top_n=args.top_n,
            team_size=team_size,
            require_verified=args.require_verified,
            allow_unverified=args.allow_unverified,
            include_ego=args.include_ego,
            ego_top_n=args.ego_top_n,
            ego_only=args.ego_only,
        )
        cmd = f"python scripts/demo_recommend_build.py --profile {args.profile}"
        if args.ego_only:
            cmd += " --ego-only"
        elif team_size:
            cmd += f" --team-size {team_size}"
            if args.include_ego:
                cmd += f" --include-ego --ego-top-n {args.ego_top_n}"
        else:
            cmd += f" --top-n {args.top_n}"
        demo_commands.append(cmd)
    else:
        parser.print_help()
        return 1

    if identity_rows:
        out_df = pd.DataFrame(identity_rows, columns=RESULT_COLUMNS)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        out_df.to_csv(args.output, index=False, encoding="utf-8")

    if ego_rows:
        ego_df_out = pd.DataFrame(ego_rows, columns=EGO_RESULT_COLUMNS)
        args.ego_output.parent.mkdir(parents=True, exist_ok=True)
        ego_df_out.to_csv(args.ego_output, index=False, encoding="utf-8")

    sha_after = seed_sha256()
    ego_sha_after = ego_auto_sha256()
    verified_after = verified_distribution()

    print("\n=== Підсумок MVP 0.7.2 ===")
    print("Створено/оновлено:")
    print("  - src/recommender/ego_recommender.py")
    print("  - src/recommender/quality_aware_recommender.py")
    print("  - src/recommender/build_profiles.py")
    print("  - scripts/demo_recommend_build.py")
    if identity_rows:
        print(f"  - {args.output.relative_to(PROJECT_ROOT)}")
    if ego_rows:
        print(f"  - {args.ego_output.relative_to(PROJECT_ROOT)}")

    print(f"\nЗавантажено E.G.O рядків: {len(ego_df)}")
    print("\nКоманди демо:")
    for c in demo_commands:
        print(f"  - {c}")

    if identity_rows:
        print(f"\nРядків identity demo CSV: {len(identity_rows)}")
    if ego_rows:
        print(f"Рядків ego_recommendation_demo_results.csv: {len(ego_rows)}")

    print(f"\nSHA256 identities_seed.csv: {sha_before}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ'}")
    print(f"ego_seed_auto.csv без змін: {'так' if ego_sha_before == ego_sha_after else 'НІ'}")
    print(f"is_verified identity: {verified_before} → {verified_after}")

    print("\nВідомі обмеження:")
    print("  - лише 5 E.G.O у POC (ego_seed_auto.csv)")
    print("  - corrosion/passive часто UNKNOWN_FROM_SOURCE")
    print("  - генерація ресурсів гріха — проксі за skill_*_sin, не точна симуляція бою")

    print("\nНаступний крок: MVP 0.7.3 — combinatorial build optimizer")

    ok = (
        sha_before == sha_after
        and ego_sha_before == ego_sha_after
        and verified_before == verified_after
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
