"""
MVP 0.6.10 — Build high-priority manual review queues from identity effects audit.

Run from project root:

    python scripts/build_identity_review_queue.py

Reads only (does not modify seed):
    data/interim/identities_seed.csv
    data/interim/identity_effects_audit_report.csv
    data/interim/identity_effects_audit_summary.csv

Writes:
    data/interim/identity_review_queue_high.csv
    data/interim/identity_review_queue_fields.csv
    data/interim/identity_review_queue_summary.csv
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
REPORT_PATH = PROJECT_ROOT / "data" / "interim" / "identity_effects_audit_report.csv"
SUMMARY_PATH = PROJECT_ROOT / "data" / "interim" / "identity_effects_audit_summary.csv"

OUT_HIGH = PROJECT_ROOT / "data" / "interim" / "identity_review_queue_high.csv"
OUT_FIELDS = PROJECT_ROOT / "data" / "interim" / "identity_review_queue_fields.csv"
OUT_SUMMARY = PROJECT_ROOT / "data" / "interim" / "identity_review_queue_summary.csv"

SEED_REQUIRED = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "source_url",
    "source_note",
    "skill_1_name",
    "skill_1_effect_tags",
    "skill_1_effect_text_short",
    "skill_2_name",
    "skill_2_effect_tags",
    "skill_2_effect_text_short",
    "skill_3_name",
    "skill_3_effect_tags",
    "skill_3_effect_text_short",
    "defense_skill_name",
    "defense_skill_effect_tags",
    "defense_skill_effect_text_short",
    "passive_tags",
    "status_tags",
]

AUDIT_SUMMARY_REQUIRED = [
    "id_code",
    "total_issues",
    "high_issues",
    "medium_issues",
    "low_issues",
    "audit_priority",
    "recommended_action",
]

AUDIT_REPORT_REQUIRED = [
    "id_code",
    "field",
    "issue_type",
    "severity",
    "current_value",
    "related_text",
    "expected_or_missing",
    "recommendation",
    "source_url",
]

SUGGESTED_MANUAL_CHECK = {
    "missing_effect_tags": "Check source skill text and add missing effect_tags if confirmed.",
    "missing_expected_tag": "Check whether expected tag is valid; add tag or update audit alias if false positive.",
    "tag_without_text_support": "Check whether tag is supported by source_note/passives or should be removed.",
    "source_url_invalid": "Check source_url; replace UNKNOWN with canonical wiki.gg URL if available.",
    "passive_source_note_weak": "Check passive/support passive text manually.",
    "support_passive_documentation_gap": "Check passive/support passive text manually.",
    "suspicious_generic_text": "Check whether importer failed to parse effect text.",
    "text_too_short": "Check whether short text is actually valid or incomplete.",
}


def cell_str(val) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def parse_verified(val) -> bool:
    return cell_str(val).lower() in {"true", "1", "yes"}


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def validate_columns(df: pd.DataFrame, name: str, required: list[str]) -> None:
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise SystemExit(f"ERROR {name}: missing columns: {missing}")


def suggest_check(issue_type: str) -> str:
    return SUGGESTED_MANUAL_CHECK.get(issue_type, "Manual review required.")


def main() -> int:
    for p, label in (
        (SEED_PATH, "identities_seed.csv"),
        (REPORT_PATH, "identity_effects_audit_report.csv"),
        (SUMMARY_PATH, "identity_effects_audit_summary.csv"),
    ):
        if not p.is_file():
            print(f"ERROR: missing {label}: {p}", file=sys.stderr)
            return 1

    hash_before = file_sha256(SEED_PATH)
    print(f"SHA256 identities_seed.csv (до запуску): {hash_before}")

    seed_df = pd.read_csv(SEED_PATH, dtype=object, encoding="utf-8")
    report_df = pd.read_csv(REPORT_PATH, dtype=object, encoding="utf-8")
    audit_summary_df = pd.read_csv(SUMMARY_PATH, dtype=object, encoding="utf-8")

    validate_columns(seed_df, "identities_seed.csv", SEED_REQUIRED)
    validate_columns(audit_summary_df, "identity_effects_audit_summary.csv", AUDIT_SUMMARY_REQUIRED)
    validate_columns(report_df, "identity_effects_audit_report.csv", AUDIT_REPORT_REQUIRED)

    summ = audit_summary_df.copy()
    summ["high_issues"] = pd.to_numeric(summ["high_issues"], errors="coerce").fillna(0).astype(int)
    summ["total_issues"] = pd.to_numeric(summ["total_issues"], errors="coerce").fillna(0).astype(int)
    summ["medium_issues"] = pd.to_numeric(summ["medium_issues"], errors="coerce").fillna(0).astype(int)
    summ["low_issues"] = pd.to_numeric(summ["low_issues"], errors="coerce").fillna(0).astype(int)

    priority_ok = summ["audit_priority"].astype(str).str.strip().str.lower() == "high"
    high_ct_ok = summ["high_issues"] > 0
    filt = summ[priority_ok | high_ct_ok].copy()

    seed_cols = [
        "id_code",
        "display_name",
        "sinner",
        "archetype",
        "is_verified",
        "source_url",
    ]
    seed_mini = seed_df[seed_cols].copy()

    merged = seed_mini.merge(
        filt[
            [
                "id_code",
                "total_issues",
                "high_issues",
                "medium_issues",
                "low_issues",
                "audit_priority",
                "recommended_action",
            ]
        ],
        on="id_code",
        how="inner",
    )

    merged["_verified_bool"] = merged["is_verified"].apply(parse_verified)

    # Aggregates from full report per id_code
    def issue_types_for(ids: pd.Series) -> dict[str, str]:
        out: dict[str, str] = {}
        for ic in ids.astype(str).unique():
            sub = report_df[report_df["id_code"].astype(str) == ic]
            types = sorted(sub["issue_type"].astype(str).unique())
            out[ic] = ";".join(types)
        return out

    def high_fields_for(ids: pd.Series) -> dict[str, str]:
        out: dict[str, str] = {}
        for ic in ids.astype(str).unique():
            sub = report_df[
                (report_df["id_code"].astype(str) == ic)
                & (report_df["severity"].astype(str).str.lower() == "high")
            ]
            fields = sorted(sub["field"].astype(str).unique())
            out[ic] = ";".join(fields)
        return out

    i_types = issue_types_for(merged["id_code"])
    h_fields = high_fields_for(merged["id_code"])
    merged["main_issue_types"] = merged["id_code"].astype(str).map(lambda x: i_types.get(x, ""))
    merged["high_issue_fields"] = merged["id_code"].astype(str).map(lambda x: h_fields.get(x, ""))

    merged["review_notes"] = merged["_verified_bool"].map(
        lambda v: (
            "Verified row has high audit issues; check whether audit is too strict or manual tags need cleanup."
            if v
            else "Auto-merged row; review source page and effects before using for recommender scoring."
        )
    )

    merged = merged.sort_values(
        by=["high_issues", "total_issues", "_verified_bool", "sinner", "display_name"],
        ascending=[False, False, False, True, True],
    ).reset_index(drop=True)
    merged.insert(0, "review_rank", range(1, len(merged) + 1))
    merged = merged.drop(columns=["_verified_bool"])

    high_cols = [
        "review_rank",
        "id_code",
        "display_name",
        "sinner",
        "archetype",
        "is_verified",
        "total_issues",
        "high_issues",
        "medium_issues",
        "low_issues",
        "main_issue_types",
        "high_issue_fields",
        "source_url",
        "recommended_action",
        "review_notes",
    ]
    merged[[c for c in high_cols if c in merged.columns]].to_csv(OUT_HIGH, index=False, encoding="utf-8")

    high_ids = set(merged["id_code"].astype(str))
    fields_raw = report_df[
        (report_df["id_code"].astype(str).isin(high_ids))
        & (report_df["severity"].astype(str).str.lower().isin(["high", "medium"]))
    ].copy()

    rank_map = dict(zip(merged["id_code"].astype(str), merged["review_rank"]))
    fields_raw["review_rank"] = fields_raw["id_code"].astype(str).map(rank_map)

    fields_join = fields_raw.merge(seed_mini, on="id_code", how="left", suffixes=("", "_seed"))
    # Prefer seed columns if duplicated
    for c in ["display_name", "sinner", "archetype", "is_verified", "source_url"]:
        if f"{c}_seed" in fields_join.columns:
            fields_join[c] = fields_join[f"{c}_seed"].combine_first(fields_join[c])
            fields_join.drop(columns=[f"{c}_seed"], inplace=True)

    fields_join["suggested_manual_check"] = fields_join["issue_type"].astype(str).map(suggest_check)

    col_order = [
        "review_rank",
        "id_code",
        "display_name",
        "sinner",
        "archetype",
        "is_verified",
        "field",
        "issue_type",
        "severity",
        "current_value",
        "related_text",
        "expected_or_missing",
        "recommendation",
        "source_url",
        "suggested_manual_check",
    ]
    fields_join = fields_join[[c for c in col_order if c in fields_join.columns]]
    fields_join["_sev_ord"] = (
        fields_join["severity"].astype(str).str.lower().map({"high": 0, "medium": 1}).fillna(9).astype(int)
    )
    fields_join.sort_values(
        by=["review_rank", "_sev_ord", "id_code", "field"],
        ascending=[True, True, True, True],
    ).drop(columns=["_sev_ord"]).reset_index(drop=True).to_csv(OUT_FIELDS, index=False, encoding="utf-8")

    verified_hp = merged["is_verified"].apply(parse_verified).sum()
    unverified_hp = len(merged) - verified_hp

    fq_high = (fields_raw["severity"].astype(str).str.lower() == "high").sum()
    fq_med = (fields_raw["severity"].astype(str).str.lower() == "medium").sum()

    it_counts = fields_raw["issue_type"].astype(str).value_counts()
    top3 = list(it_counts.head(3).items())
    while len(top3) < 3:
        top3.append(("", 0))

    sinner_counts = merged.groupby(merged["sinner"].astype(str)).size().sort_values(ascending=False)
    top_sinner = ""
    if len(sinner_counts):
        top_sinner = f"{sinner_counts.index[0]} ({int(sinner_counts.iloc[0])})"

    src_invalid_fields = (fields_raw["issue_type"].astype(str) == "source_url_invalid").sum()

    summary_rows = [
        ("total_identities", str(len(seed_df))),
        ("high_priority_identities", str(len(merged))),
        ("verified_high_priority", str(int(verified_hp))),
        ("unverified_high_priority", str(int(unverified_hp))),
        ("total_high_queue_field_issues", str(len(fields_raw))),
        ("high_severity_field_issues", str(int(fq_high))),
        ("medium_severity_field_issues", str(int(fq_med))),
        ("top_issue_type_1", top3[0][0] if top3[0][0] else ""),
        ("top_issue_type_1_count", str(int(top3[0][1]) if top3 else 0)),
        ("top_issue_type_2", top3[1][0] if len(top3) > 1 and top3[1][0] else ""),
        ("top_issue_type_2_count", str(int(top3[1][1]) if len(top3) > 1 else 0)),
        ("top_issue_type_3", top3[2][0] if len(top3) > 2 and top3[2][0] else ""),
        ("top_issue_type_3_count", str(int(top3[2][1]) if len(top3) > 2 else 0)),
        ("top_sinner_by_high_queue_count", top_sinner),
        ("source_url_invalid_count", str(int(src_invalid_fields))),
    ]
    pd.DataFrame(summary_rows, columns=["metric", "value"]).to_csv(OUT_SUMMARY, index=False, encoding="utf-8")

    hash_after = file_sha256(SEED_PATH)
    print(f"SHA256 identities_seed.csv (після запуску): {hash_after}")
    print(f"Файл seed без змін: {'ТАК' if hash_before == hash_after else 'НІ — УВАГА!'}")

    # --- Консоль українською ---
    print("\n=== MVP 0.6.10 — черга ручного рев’ю (effects/passives) ===\n")
    print(f"Усього ідентичностей у seed: {len(seed_df)}")
    print(f"Ідентичностей високого пріоритету в черзі: {len(merged)}")
    print(f"  із них перевірені вручну (is_verified=True): {int(verified_hp)}")
    print(f"  із них авто-змержені (is_verified=False): {int(unverified_hp)}")
    print(f"Записів у черзі по полях (high+medium лише для цієї черги): {len(fields_raw)}")
    print(f"  з них severity=high: {int(fq_high)}, severity=medium: {int(fq_med)}")
    print("\nТоп-20 ідентичностей у черзі (review_rank):")
    top20 = merged.head(20)[["review_rank", "id_code", "high_issues", "total_issues", "is_verified", "sinner"]]
    print(top20.to_string(index=False))
    print("\nТипи порушень у полевій черзі (issue_type):")
    print(fields_raw["issue_type"].astype(str).value_counts().head(25).to_string())
    print("\nРозподіл по sinner (кількість у high-черзі):")
    print(sinner_counts.head(15).to_string())
    print("\nСтворені файли:")
    print(f"  {OUT_HIGH}")
    print(f"  {OUT_FIELDS}")
    print(f"  {OUT_SUMMARY}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
