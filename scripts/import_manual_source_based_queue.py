"""
Import manual source-based labeling queue from Excel into interim CSVs.

Run: python scripts/import_manual_source_based_queue.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPORTS = PROJECT_ROOT / "reports"
INTERIM = PROJECT_ROOT / "data" / "interim"
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"

OUT_SOURCE = INTERIM / "source_based_recommended_teams.csv"
OUT_HUMAN = INTERIM / "human_annotated_teams.csv"

SHEET_CANDIDATES = ("named_queue", "named_queue_no_links", "expanded_queue", "curated_labeling_queue")
XLSX_PATTERNS = (
    "limbus_source_based_labeling_queue*no_links*.xlsx",
    "limbus_source_based_labeling_queue*named*.xlsx",
)

MEMBER_COLS = [
    "member_1_full_identity",
    "member_2_full_identity",
    "member_3_full_identity",
    "member_4_full_identity",
    "member_5_full_identity",
    "member_6_optional",
    "member_6_full_identity",
    "member_7_bench",
    "member_7_optional_bench",
]

REQUIRED_OUTPUT_COLS = [
    "team_id",
    "queue_id",
    "profile",
    "build_name",
    "source_build_name",
    "variant_type",
    "member_1_full_identity",
    "member_2_full_identity",
    "member_3_full_identity",
    "member_4_full_identity",
    "member_5_full_identity",
    "member_6_optional",
    "member_7_bench",
    "synergy_notes",
    "source_name",
    "source_type",
    "aggregated_external_tier_score",
    "expert_rating_1_5",
    "expert_is_relevant",
    "expert_comment",
    "keep_for_ml",
    "manual_notes",
]


def find_xlsx() -> Path | None:
    for pat in XLSX_PATTERNS:
        matches = sorted(REPORTS.glob(pat))
        if matches:
            return matches[0]
    fallback = REPORTS / "limbus_source_based_labeling_queue_52_named_no_links.xlsx"
    return fallback if fallback.is_file() else None


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    mapping = {c: re.sub(r"\s+", "_", str(c).strip().lower()) for c in df.columns}
    return df.rename(columns=mapping)


def pick_sheet(path: Path) -> str:
    xl = pd.ExcelFile(path)
    for name in SHEET_CANDIDATES:
        if name in xl.sheet_names:
            return name
    for name in xl.sheet_names:
        df = pd.read_excel(path, sheet_name=name, nrows=2, dtype=str)
        cols = " ".join(df.columns).lower()
        if "member_1" in cols:
            return name
    return xl.sheet_names[0]


def to_md_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def derive_fields(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    if "member_6_full_identity" in out.columns and "member_6_optional" in out.columns:
        m6 = out["member_6_optional"].astype(str).str.strip()
        m6full = out["member_6_full_identity"].astype(str).str.strip()
        out["member_6_optional"] = m6.where(m6 != "", m6full)

    if "member_7_optional_bench" in out.columns and "member_7_bench" in out.columns:
        m7 = out["member_7_bench"].astype(str).str.strip()
        m7b = out["member_7_optional_bench"].astype(str).str.strip()
        out["member_7_bench"] = m7.where(m7 != "", m7b)

    if "team_id" not in out.columns or out["team_id"].astype(str).str.strip().eq("").all():
        out["team_id"] = [f"source_team_{i:03d}" for i in range(1, len(out) + 1)]

    if "build_name" not in out.columns:
        out["build_name"] = ""
    out["build_name"] = out["build_name"].astype(str)
    empty_build = out["build_name"].str.strip() == ""
    if "source_build_name" in out.columns:
        out.loc[empty_build, "build_name"] = out.loc[empty_build, "source_build_name"].astype(str)

    if "source_name" not in out.columns:
        out["source_name"] = "LimbusDeck"
    if "source_type" not in out.columns:
        out["source_type"] = "fan_resource_external"
    if "aggregated_external_tier_score" not in out.columns:
        out["aggregated_external_tier_score"] = ""

    ratings = pd.to_numeric(out.get("expert_rating_1_5", ""), errors="coerce")
    out["human_score"] = ratings
    out["has_human_label"] = ratings.notna().map({True: "yes", False: "no"})
    out["label_type"] = out["has_human_label"].map(lambda x: "human_rating_1_5" if x == "yes" else "unlabeled")
    out["annotator_id"] = "student_annotator_1"
    out["source_based"] = "true"

    profile_text = out.get("profile", "").astype(str) + " " + out.get("synergy_notes", "").astype(str)
    out["is_hybrid_profile"] = profile_text.str.contains(r"[+/]|mixed|hybrid", case=False, regex=True).map(
        {True: "yes", False: "no"}
    )

    count_cols = [c for c in MEMBER_COLS if c in out.columns and "member_" in c and "optional" not in c and "bench" not in c]
    out["members_count"] = out[count_cols].apply(lambda r: sum(1 for v in r if str(v).strip()), axis=1)

    bench_cols = [c for c in ("member_6_optional", "member_7_bench") if c in out.columns]
    out["has_optional_bench"] = out[bench_cols].apply(
        lambda r: "yes" if any(str(v).strip() for v in r) else "no", axis=1
    )
    out["has_synergy_notes"] = out.get("synergy_notes", "").astype(str).str.strip().ne("").map(
        {True: "yes", False: "no"}
    )
    out["member_names_joined"] = out[count_cols].apply(
        lambda r: "; ".join(str(v).strip() for v in r if str(v).strip()), axis=1
    )

    rel = out.get("expert_is_relevant", "").astype(str).str.lower()
    kfm = out.get("keep_for_ml", "").astype(str).str.strip()
    derived_keep: list[str] = []
    for i in range(len(out)):
        if kfm.iloc[i]:
            derived_keep.append(kfm.iloc[i])
        elif rel.iloc[i] == "no":
            derived_keep.append("no")
        elif pd.notna(ratings.iloc[i]):
            derived_keep.append("yes")
        else:
            derived_keep.append("maybe")
    out["keep_for_ml"] = derived_keep

    flags: list[str] = []
    for i in range(len(out)):
        issues = []
        if out["members_count"].iloc[i] < 5:
            issues.append("incomplete_team")
        if rel.iloc[i] == "uncertain":
            issues.append("uncertain_relevance")
        flags.append(";".join(issues) if issues else "ok")
    out["label_quality_flag"] = flags

    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    TABLES.mkdir(parents=True, exist_ok=True)
    REPORT_INPUTS.mkdir(parents=True, exist_ok=True)

    xlsx = find_xlsx()
    if xlsx is None:
        print("No labeling queue xlsx found in reports/", file=sys.stderr)
        return 1

    sheet = pick_sheet(xlsx)
    df = normalize_columns(pd.read_excel(xlsx, sheet_name=sheet, dtype=str).fillna(""))
    print(f"Reading {xlsx.name} / sheet={sheet} ({len(df)} rows)")

    for col in REQUIRED_OUTPUT_COLS:
        if col not in df.columns and col not in ("source_name",):
            df[col] = ""

    df = derive_fields(df)

    out_cols = [c for c in REQUIRED_OUTPUT_COLS if c in df.columns]
    extra = [
        "has_human_label",
        "human_score",
        "annotator_id",
        "label_type",
        "source_based",
        "is_hybrid_profile",
        "members_count",
        "has_optional_bench",
        "has_synergy_notes",
        "member_names_joined",
        "label_quality_flag",
    ]
    export_cols = out_cols + [c for c in extra if c in df.columns]

    source_out = df[export_cols].copy()
    INTERIM.mkdir(parents=True, exist_ok=True)
    source_out.to_csv(OUT_SOURCE, index=False, encoding="utf-8-sig")
    source_out.to_csv(OUT_HUMAN, index=False, encoding="utf-8-sig")

    ratings = pd.to_numeric(df["expert_rating_1_5"], errors="coerce")
    labeled = int(ratings.notna().sum())
    total = len(df)

    dist_rows = [[str(int(k)), str(int(v))] for k, v in ratings.value_counts().sort_index().items() if pd.notna(k)]
    profile_rows = [[str(k), str(v)] for k, v in df["profile"].value_counts().head(12).items()]
    rel_rows = [[str(k), str(v)] for k, v in df.get("expert_is_relevant", pd.Series(dtype=str)).value_counts().items()]
    keep_rows = [[str(k), str(v)] for k, v in pd.Series(df["keep_for_ml"]).value_counts().items()]

    summary = (
        f"# Manual source queue summary\n\n"
        f"- Source file: `{xlsx.name}` / `{sheet}`\n"
        f"- Output: `{OUT_SOURCE.name}`, `{OUT_HUMAN.name}`\n"
        f"- Total rows: **{total}**\n"
        f"- Labeled (expert_rating_1_5): **{labeled}**\n"
        f"- Unlabeled: **{total - labeled}**\n"
        f"- Average rating: **{ratings.mean():.2f}**\n"
        f"- Hybrid builds: **{(df['is_hybrid_profile']=='yes').sum()}**\n"
        f"- With optional bench: **{(df['has_optional_bench']=='yes').sum()}**\n\n"
        + "## Rating distribution\n\n"
        + to_md_table(["rating", "count"], dist_rows)
        + "\n## Profiles\n\n"
        + to_md_table(["profile", "count"], profile_rows)
        + "\n## expert_is_relevant\n\n"
        + to_md_table(["value", "count"], rel_rows)
        + "\n## keep_for_ml\n\n"
        + to_md_table(["value", "count"], keep_rows)
    )
    (TABLES / "manual_source_queue_summary.md").write_text(summary, encoding="utf-8")
    (REPORT_INPUTS / "manual_source_queue_text.md").write_text(
        "# Manual source queue\n\n"
        f"Імпортовано **{total}** source-based команд з ручною розміткою (**{labeled}** з rating 1–5).\n\n"
        "Target для ML: `human_score` / `expert_rating_1_5`. LimbusDeck — fan-resource weak supervision, not ground truth.\n",
        encoding="utf-8",
    )

    print(f"Wrote {OUT_SOURCE} and {OUT_HUMAN}: {total} teams, {labeled} labeled")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
