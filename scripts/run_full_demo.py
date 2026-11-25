"""
MVP 0.7.5 — Full demo runner for quality-aware combinatorial recommender.

Runs recommender → optimizer → evaluation pipeline and writes final demo CSVs.

    python scripts/run_full_demo.py
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.recommender.build_profiles import list_profile_ids

INTERIM = PROJECT_ROOT / "data" / "interim"
SEED_PATH = INTERIM / "identities_seed.csv"
EGO_AUTO_PATH = INTERIM / "ego_seed_auto.csv"

OUT_SUMMARY = INTERIM / "final_demo_summary.csv"
OUT_PROFILES = INTERIM / "final_demo_profile_results.csv"

EVAL_SUMMARY = INTERIM / "recommendation_evaluation_summary.csv"
OPT_RESULTS = INTERIM / "build_optimization_demo_results.csv"
OPT_DETAILS = INTERIM / "build_optimization_team_details.csv"

DEMO_COMMANDS = [
    [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "demo_recommend_build.py"),
        "--all-demos",
        "--include-ego",
    ],
    [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "demo_optimize_build.py"),
        "--all-profiles",
        "--include-ego",
    ],
    [
        sys.executable,
        str(PROJECT_ROOT / "scripts" / "evaluate_recommendations.py"),
    ],
]

SUMMARY_COLUMNS = ["metric", "value", "source_file", "notes"]
PROFILE_COLUMNS = [
    "profile_id",
    "best_proxy_score",
    "best_team_score",
    "team_members",
    "main_strengths",
    "main_weaknesses",
    "covered_core_tags",
    "covered_unique_mechanics",
    "ego_summary",
    "quality_risk_summary",
    "demo_comment_uk",
]


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_csv_rows(path: Path) -> int:
    if not path.is_file():
        return 0
    df = pd.read_csv(path, dtype=str)
    return len(df)


def count_verified_identities() -> tuple[int, int, int]:
    df = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    total = len(df)
    verified = 0
    for raw in df.get("is_verified", pd.Series(dtype=str)):
        if str(raw).strip().lower() in {"true", "1", "yes"}:
            verified += 1
    return total, verified, total - verified


def run_step(step_num: int, total: int, cmd: list[str]) -> bool:
    label = " ".join(cmd[2:]) if len(cmd) > 2 else cmd[-1]
    print(f"\n[{step_num}/{total}] Запуск: {label}")
    print("—" * 50)
    result = subprocess.run(cmd, cwd=str(PROJECT_ROOT))
    if result.returncode != 0:
        print(f"\n✗ Команда завершилась з кодом {result.returncode}", file=sys.stderr)
        return False
    print(f"✓ Крок {step_num} виконано успішно")
    return True


def _demo_comment_uk(
    profile_id: str,
    proxy: float,
    strengths: str,
    weaknesses: str,
) -> str:
    if proxy >= 85:
        level = "сильний"
    elif proxy >= 75:
        level = "помірний"
    else:
        level = "слабший"
    parts = [
        f"Профіль «{profile_id}»: proxy score {proxy:.1f}/100 ({level} результат для демо).",
    ]
    if strengths and strengths != "—":
        parts.append(f"Сильні сторони: {strengths}.")
    if weaknesses and weaknesses != "—":
        parts.append(f"Обмеження: {weaknesses}.")
    parts.append("Оцінка proxy, без labeled ground truth.")
    return " ".join(parts)


def build_final_summary(
    sha_seed_before: str,
    sha_seed_after: str,
    sha_ego_before: str,
    sha_ego_after: str,
    demo_status: str,
) -> list[dict[str, str]]:
    identity_rows, verified_n, unverified_n = count_verified_identities()
    ego_rows = count_csv_rows(EGO_AUTO_PATH)
    profiles = list_profile_ids()

    eval_df = pd.read_csv(EVAL_SUMMARY, dtype=str).fillna("") if EVAL_SUMMARY.is_file() else pd.DataFrame()
    opt_df = pd.read_csv(OPT_RESULTS, dtype=str).fillna("") if OPT_RESULTS.is_file() else pd.DataFrame()
    opt_details_rows = count_csv_rows(OPT_DETAILS)

    best_profile = ""
    best_proxy = ""
    weakest_profile = ""
    weakest_proxy = ""
    avg_proxy = ""

    if not eval_df.empty and "best_overall_proxy_score" in eval_df.columns:
        eval_df["_proxy"] = pd.to_numeric(eval_df["best_overall_proxy_score"], errors="coerce")
        best_row = eval_df.loc[eval_df["_proxy"].idxmax()]
        weak_row = eval_df.loc[eval_df["_proxy"].idxmin()]
        best_profile = str(best_row.get("profile_id", ""))
        best_proxy = str(best_row.get("best_overall_proxy_score", ""))
        weakest_profile = str(weak_row.get("profile_id", ""))
        weakest_proxy = str(weak_row.get("best_overall_proxy_score", ""))
        avg_proxy = f"{eval_df['_proxy'].mean():.2f}"

    rows = [
        {
            "metric": "identity_rows",
            "value": str(identity_rows),
            "source_file": "identities_seed.csv",
            "notes": "заморожений manual seed",
        },
        {
            "metric": "verified_identity_rows",
            "value": str(verified_n),
            "source_file": "identities_seed.csv",
            "notes": "is_verified=True",
        },
        {
            "metric": "unverified_identity_rows",
            "value": str(unverified_n),
            "source_file": "identities_seed.csv",
            "notes": "is_verified=False",
        },
        {
            "metric": "ego_poc_rows",
            "value": str(ego_rows),
            "source_file": "ego_seed_auto.csv",
            "notes": "POC E.G.O (не змінюється демо)",
        },
        {
            "metric": "build_profiles_count",
            "value": str(len(profiles)),
            "source_file": "src/recommender/build_profiles.py",
            "notes": "bleed, rupture, tremor, sinking, burn, poise, charge",
        },
        {
            "metric": "optimized_profiles_count",
            "value": str(opt_df["profile_id"].nunique() if not opt_df.empty else 0),
            "source_file": "build_optimization_demo_results.csv",
            "notes": "профілі з оптимізованими командами",
        },
        {
            "metric": "optimized_team_rows",
            "value": str(len(opt_df)),
            "source_file": "build_optimization_demo_results.csv",
            "notes": "усі команди (top-N на профіль)",
        },
        {
            "metric": "optimized_team_member_rows",
            "value": str(opt_details_rows),
            "source_file": "build_optimization_team_details.csv",
            "notes": "деталі учасників команд",
        },
        {
            "metric": "evaluation_profiles_count",
            "value": str(len(eval_df)),
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": "профілі з proxy evaluation",
        },
        {
            "metric": "best_profile_by_proxy_score",
            "value": best_profile,
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": f"найвищий proxy score={best_proxy}",
        },
        {
            "metric": "best_proxy_score",
            "value": best_proxy,
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": "0–100, не supervised accuracy",
        },
        {
            "metric": "weakest_profile_by_proxy_score",
            "value": weakest_profile,
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": f"найнижчий proxy score={weakest_proxy}",
        },
        {
            "metric": "weakest_proxy_score",
            "value": weakest_proxy,
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": "",
        },
        {
            "metric": "average_proxy_score",
            "value": avg_proxy,
            "source_file": "recommendation_evaluation_summary.csv",
            "notes": "середнє best_overall_proxy_score по профілях",
        },
        {
            "metric": "identities_seed_sha256_before",
            "value": sha_seed_before,
            "source_file": "identities_seed.csv",
            "notes": "перевірка цілісності до демо",
        },
        {
            "metric": "identities_seed_sha256_after",
            "value": sha_seed_after,
            "source_file": "identities_seed.csv",
            "notes": "перевірка цілісності після демо",
        },
        {
            "metric": "ego_seed_auto_sha256_before",
            "value": sha_ego_before,
            "source_file": "ego_seed_auto.csv",
            "notes": "",
        },
        {
            "metric": "ego_seed_auto_sha256_after",
            "value": sha_ego_after,
            "source_file": "ego_seed_auto.csv",
            "notes": "",
        },
        {
            "metric": "demo_status",
            "value": demo_status,
            "source_file": "run_full_demo.py",
            "notes": "passed якщо всі кроки без помилок і seed не змінено",
        },
    ]
    return rows


def build_profile_results() -> list[dict[str, str]]:
    if not EVAL_SUMMARY.is_file() or not OPT_RESULTS.is_file():
        return []

    eval_df = pd.read_csv(EVAL_SUMMARY, dtype=str).fillna("")
    opt_df = pd.read_csv(OPT_RESULTS, dtype=str).fillna("")

    # Best team per profile = team_rank 1
    best_teams = opt_df[opt_df["team_rank"].astype(str) == "1"].copy()
    if best_teams.empty:
        best_teams = opt_df.sort_values("team_score", ascending=False).groupby("profile_id").head(1)

    rows: list[dict[str, str]] = []
    for _, erow in eval_df.iterrows():
        pid = str(erow.get("profile_id", ""))
        match = best_teams[best_teams["profile_id"] == pid]
        orow = match.iloc[0] if not match.empty else None

        proxy = float(erow.get("best_overall_proxy_score") or 0)
        strengths = str(erow.get("main_strengths", "—"))
        weaknesses = str(erow.get("main_weaknesses", "—"))

        rows.append(
            {
                "profile_id": pid,
                "best_proxy_score": str(erow.get("best_overall_proxy_score", "")),
                "best_team_score": str(
                    orow.get("team_score", erow.get("best_team_score", "")) if orow is not None else erow.get("best_team_score", "")
                ),
                "team_members": str(orow.get("team_members", "")) if orow is not None else "",
                "main_strengths": strengths,
                "main_weaknesses": weaknesses,
                "covered_core_tags": str(orow.get("covered_core_tags", "")) if orow is not None else "",
                "covered_unique_mechanics": str(orow.get("covered_unique_mechanics", "")) if orow is not None else "",
                "ego_summary": str(orow.get("ego_recommendation_summary", "")) if orow is not None else "",
                "quality_risk_summary": str(orow.get("quality_risk_summary", "")) if orow is not None else "",
                "demo_comment_uk": _demo_comment_uk(pid, proxy, strengths, weaknesses),
            }
        )
    return rows


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    if not SEED_PATH.is_file():
        print(f"Відсутній seed: {SEED_PATH}", file=sys.stderr)
        return 1

    print("=" * 60)
    print("MVP 0.7.5 — повний демо-прогон recommender pipeline")
    print("=" * 60)

    sha_seed_before = sha256_file(SEED_PATH)
    sha_ego_before = sha256_file(EGO_AUTO_PATH) if EGO_AUTO_PATH.is_file() else ""

    identity_before, verified_before, _ = count_verified_identities()
    ego_rows_before = count_csv_rows(EGO_AUTO_PATH)

    print(f"\nПеревірка до демо:")
    print(f"  identities_seed.csv: {identity_before} рядків ({verified_before} verified)")
    print(f"  ego_seed_auto.csv: {ego_rows_before} рядків")
    print(f"  SHA256 seed: {sha_seed_before[:16]}…")

    demo_status = "failed"
    commands_run: list[str] = []

    total = len(DEMO_COMMANDS)
    all_ok = True
    for i, cmd in enumerate(DEMO_COMMANDS, start=1):
        if not run_step(i, total, cmd):
            all_ok = False
            break
        commands_run.append(" ".join(cmd[1:]))
    if all_ok:
        demo_status = "passed"

    sha_seed_after = sha256_file(SEED_PATH)
    sha_ego_after = sha256_file(EGO_AUTO_PATH) if EGO_AUTO_PATH.is_file() else ""
    identity_after, verified_after, _ = count_verified_identities()
    ego_rows_after = count_csv_rows(EGO_AUTO_PATH)

    seeds_ok = (
        sha_seed_before == sha_seed_after
        and sha_ego_before == sha_ego_after
        and identity_before == identity_after
        and verified_before == verified_after
        and ego_rows_before == ego_rows_after
    )
    if demo_status == "passed" and not seeds_ok:
        demo_status = "failed_seed_changed"
        print("\n✗ Seed файли або лічильники рядків змінились!", file=sys.stderr)

    summary_rows = build_final_summary(
        sha_seed_before, sha_seed_after, sha_ego_before, sha_ego_after, demo_status
    )
    profile_rows = build_profile_results()

    INTERIM.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(summary_rows, columns=SUMMARY_COLUMNS).to_csv(
        OUT_SUMMARY, index=False, encoding="utf-8"
    )
    pd.DataFrame(profile_rows, columns=PROFILE_COLUMNS).to_csv(
        OUT_PROFILES, index=False, encoding="utf-8"
    )

    # Console report
    print("\n" + "=" * 60)
    print("Підсумок MVP 0.7.5 — demo readiness package")
    print("=" * 60)

    print("\nСтворено/оновлено:")
    print("  - scripts/run_full_demo.py")
    print("  - docs/demo_scenario.md")
    print("  - docs/demo_commands.md")
    print("  - docs/demo_explanation_for_supervisor.md")
    print(f"  - {OUT_SUMMARY.relative_to(PROJECT_ROOT)}")
    print(f"  - {OUT_PROFILES.relative_to(PROJECT_ROOT)}")

    print("\nКоманди виконано:")
    for c in commands_run:
        print(f"  - python {c}")

    print(f"\nСтатус демо: {demo_status}")

    if profile_rows:
        ranked = sorted(profile_rows, key=lambda r: float(r.get("best_proxy_score") or 0), reverse=True)
        print(f"\nНайкращий профіль (proxy): {ranked[0]['profile_id']} — {ranked[0]['best_proxy_score']}")
        print(f"Найслабший профіль (proxy): {ranked[-1]['profile_id']} — {ranked[-1]['best_proxy_score']}")

    print("\nВихідні файли:")
    print("  - data/interim/final_demo_summary.csv")
    print("  - data/interim/final_demo_profile_results.csv")
    print("  - data/interim/recommendation_demo_results.csv")
    print("  - data/interim/ego_recommendation_demo_results.csv")
    print("  - data/interim/build_optimization_demo_results.csv")
    print("  - data/interim/build_optimization_team_details.csv")
    print("  - data/interim/recommendation_evaluation_summary.csv")
    print("  - data/interim/recommendation_evaluation_profile_details.csv")

    print(f"\nSHA256 identities_seed.csv: {sha_seed_before}")
    print(f"Seed без змін: {'так' if sha_seed_before == sha_seed_after else 'НІ'}")
    print(f"ego_seed_auto.csv без змін: {'так' if sha_ego_before == sha_ego_after else 'НІ'}")
    print(f"Рядків final_demo_profile_results.csv: {len(profile_rows)} (очікується 7)")

    print("\nНаступний крок: оновити курсовий звіт результатами MVP 0.7.3–0.7.5")

    if demo_status != "passed":
        return 1
    if len(profile_rows) < 7:
        print(f"⚠ Очікувалось 7 профілів, отримано {len(profile_rows)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
