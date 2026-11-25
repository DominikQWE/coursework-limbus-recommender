"""
Prepare human annotation dataset from LimbusDeck source-based teams.

Run: python scripts/prepare_human_annotated_team_dataset.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_CSV = PROJECT_ROOT / "data" / "interim" / "source_based_recommended_teams.csv"
OUT_CSV = PROJECT_ROOT / "data" / "interim" / "human_annotated_teams.csv"
TABLES = PROJECT_ROOT / "defense_artifacts" / "tables"
REPORT_INPUTS = PROJECT_ROOT / "defense_artifacts" / "report_inputs"

MEMBER_COLS = [
    "member_1_full_identity",
    "member_2_full_identity",
    "member_3_full_identity",
    "member_4_full_identity",
    "member_5_full_identity",
    "member_6_optional",
    "member_7_bench",
]

REQUIRED = [
    "team_id",
    "profile",
    "build_name",
    *MEMBER_COLS,
    "synergy_notes",
    "aggregated_external_tier_score",
    "expert_rating_1_5",
    "expert_is_relevant",
    "expert_comment",
    "keep_for_ml",
]


def to_markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    sep = ["---"] * len(headers)
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) + " |"]
    out.extend("| " + " | ".join(r) + " |" for r in rows)
    return "\n".join(out) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    TABLES.mkdir(parents=True, exist_ok=True)
    REPORT_INPUTS.mkdir(parents=True, exist_ok=True)

    if not SOURCE_CSV.is_file():
        print(f"Missing {SOURCE_CSV}. Run import_limbusdeck_sources.py first.", file=sys.stderr)
        return 1

    df = pd.read_csv(SOURCE_CSV, dtype=str).fillna("")
    for col in REQUIRED:
        if col not in df.columns:
            df[col] = ""

    members = df[MEMBER_COLS].apply(lambda row: sum(1 for v in row if str(v).strip()), axis=1)
    df["members_count"] = members
    df["has_optional_bench"] = (
        (df["member_6_optional"].astype(str).str.strip() != "")
        | (df["member_7_bench"].astype(str).str.strip() != "")
    ).map({True: "yes", False: "no"})

    profile_text = df["profile"].astype(str) + " " + df["synergy_notes"].astype(str)
    df["is_hybrid_profile"] = profile_text.str.contains(r"[+/]|mixed", case=False, regex=True).map(
        {True: "yes", False: "no"}
    )

    ratings = pd.to_numeric(df["expert_rating_1_5"], errors="coerce")
    df["human_score"] = ratings
    df["has_human_label"] = ratings.notna().map({True: "yes", False: "no"})
    df["label_type"] = df["has_human_label"].map(
        lambda x: "human_rating_1_5" if x == "yes" else "unlabeled"
    )
    if "annotator_id" not in df.columns:
        df["annotator_id"] = ""
    df.loc[df["annotator_id"].astype(str).str.strip() == "", "annotator_id"] = "student_annotator_1"
    df["source_based"] = "true"

    df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")

    labeled = int((df["has_human_label"] == "yes").sum())
    total = len(df)
    unlabeled = total - labeled

    dist_rows: list[list[str]] = []
    for score in range(1, 6):
        n = int((ratings == score).sum())
        if n:
            dist_rows.append([str(score), str(n)])

    profile_counts = df["profile"].value_counts().head(10)
    profile_rows = [[str(k), str(v)] for k, v in profile_counts.items()]

    warning = ""
    if labeled < 20:
        warning = (
            "For a minimal ML experiment, at least 20 labeled teams are recommended. "
            "For a stronger result, label 40–50 teams."
        )

    summary_md = (
        "# Human annotation dataset summary\n\n"
        f"- Source: `{SOURCE_CSV.name}`\n"
        f"- Output: `{OUT_CSV.name}`\n"
        f"- Total teams: **{total}**\n"
        f"- Labeled: **{labeled}**\n"
        f"- Unlabeled: **{unlabeled}**\n\n"
    )
    if warning:
        summary_md += f"**Warning:** {warning}\n\n"
    if dist_rows:
        summary_md += "## Rating distribution (1–5)\n\n" + to_markdown_table(["rating", "count"], dist_rows)
    summary_md += "\n## Profile distribution\n\n" + to_markdown_table(["profile", "count"], profile_rows)

    (TABLES / "human_annotation_dataset_summary.md").write_text(summary_md, encoding="utf-8")
    (REPORT_INPUTS / "human_annotation_dataset_text.md").write_text(
        "# Human annotation dataset\n\n"
        "Основний dataset для ручної розмітки — source-based recommended teams з LimbusDeck.\n\n"
        f"Зараз розмічено **{labeled}** з **{total}** команд.\n\n"
        + (warning + "\n" if warning else "")
        + "Target для ML: `human_score` / `expert_rating_1_5`, не proxy-score.\n",
        encoding="utf-8",
    )

    print(f"Wrote {OUT_CSV} ({total} teams, {labeled} labeled)")
    if warning:
        print(f"WARNING: {warning}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
