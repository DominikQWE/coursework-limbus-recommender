"""
MVP 0.8.0 — Collect coursework report metrics from interim CSV artifacts.

Run from project root:

    python scripts/collect_coursework_metrics.py

Reads available interim CSVs; does NOT modify identities_seed.csv or any seed data.
"""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"

SEED_MANUAL = INTERIM / "identities_seed.csv"
SEED_AUTO = INTERIM / "identities_seed_auto.csv"
SEED_TEMPLATE = INTERIM / "identities_seed_template.csv"
OUT_PATH = INTERIM / "coursework_dataset_metrics.csv"

# Layer status labels for the coursework report (MVP 0.8.0).
CURRENT_IDENTITY_LAYER_STATUS = "frozen_for_mvp_with_known_limitations"
CURRENT_EGO_LAYER_STATUS = "schema_created_but_not_populated"
CURRENT_RECOMMENDER_STATUS = "data_pipeline_ready_for_quality_aware_scoring"

OUTPUT_COLUMNS = ["metric", "value", "source_file", "notes"]


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def seed_sha256() -> str:
    return hashlib.sha256(SEED_MANUAL.read_bytes()).hexdigest()


def verified_distribution(df: pd.DataFrame) -> dict[str, int]:
    if "is_verified" not in df.columns:
        return {}
    counts: dict[str, int] = {}
    for raw, n in df["is_verified"].value_counts().items():
        key = str(raw).strip().lower()
        if key in {"true", "1", "yes"}:
            counts["true"] = counts.get("true", 0) + int(n)
        elif key in {"false", "0", "no"}:
            counts["false"] = counts.get("false", 0) + int(n)
        else:
            counts[key] = int(n)
    return counts


def read_csv_if_exists(path: Path) -> pd.DataFrame | None:
    if not path.is_file() or path.stat().st_size == 0:
        return None
    try:
        return pd.read_csv(path, dtype=str).fillna("")
    except pd.errors.EmptyDataError:
        return None


def metric_row(
    metric: str,
    value: Any,
    source_file: str = "",
    notes: str = "",
) -> dict[str, str]:
    return {
        "metric": metric,
        "value": str(value),
        "source_file": source_file,
        "notes": notes,
    }


def summary_metric(df: pd.DataFrame | None, metric_name: str) -> str | None:
    if df is None or "metric" not in df.columns:
        return None
    m = df.loc[df["metric"].astype(str) == metric_name, "value"]
    if len(m):
        return cell_str(m.iloc[0])
    return None


def count_csv_rows(path: Path) -> int:
    df = read_csv_if_exists(path)
    if df is None:
        return 0
    return len(df)


def count_id_code_only_in(left: pd.DataFrame, right: pd.DataFrame) -> int:
    left_ids = set(left["id_code"].astype(str).str.strip())
    right_ids = set(right["id_code"].astype(str).str.strip())
    return len(left_ids - right_ids)


def collect_metrics() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    manual_df = read_csv_if_exists(SEED_MANUAL)
    auto_df = read_csv_if_exists(SEED_AUTO)
    template_df = read_csv_if_exists(SEED_TEMPLATE)

    quality_df = read_csv_if_exists(INTERIM / "identity_dataset_quality_summary.csv")
    passive_summary_df = read_csv_if_exists(INTERIM / "identity_passives_audit_summary.csv")
    audit_report_df = read_csv_if_exists(INTERIM / "identity_effects_audit_report.csv")
    queue_high_df = read_csv_if_exists(INTERIM / "identity_review_queue_high.csv")
    tax_manual_df = read_csv_if_exists(INTERIM / "effect_tag_taxonomy.csv")
    tax_auto_df = read_csv_if_exists(INTERIM / "effect_tag_taxonomy_auto.csv")
    passive_proposals_df = read_csv_if_exists(INTERIM / "identity_passive_tag_proposals.csv")
    passive_unique_df = read_csv_if_exists(INTERIM / "identity_passive_unique_mechanics.csv")
    ego_seed_df = read_csv_if_exists(INTERIM / "ego_seed.csv")
    ego_template_df = read_csv_if_exists(INTERIM / "ego_seed_template.csv")

    identity_rows = len(manual_df) if manual_df is not None else 0
    identity_cols = (
        len(template_df.columns)
        if template_df is not None
        else (len(manual_df.columns) if manual_df is not None else 0)
    )

    verified = verified_distribution(manual_df) if manual_df is not None else {}
    verified_true = verified.get("true", 0)
    verified_false = verified.get("false", 0)

    dup_manual = 0
    if manual_df is not None and "id_code" in manual_df.columns:
        dup_manual = int(manual_df["id_code"].astype(str).str.strip().duplicated().sum())

    auto_rows = len(auto_df) if auto_df is not None else 0
    manual_only = auto_only = 0
    if manual_df is not None and auto_df is not None:
        manual_only = count_id_code_only_in(manual_df, auto_df)
        auto_only = count_id_code_only_in(auto_df, manual_df)

    # Prefer frozen quality summary when present (MVP 0.6.15).
    dup_count = summary_metric(quality_df, "duplicate_id_code_count_manual")
    if dup_count is None:
        dup_count = str(dup_manual)
    manual_only_q = summary_metric(quality_df, "manual_only_count")
    auto_only_q = summary_metric(quality_df, "auto_only_count")
    if manual_only_q is not None:
        manual_only = int(manual_only_q)
    if auto_only_q is not None:
        auto_only = int(auto_only_q)

    tax_manual_rows = len(tax_manual_df) if tax_manual_df is not None else 0
    tax_auto_rows = len(tax_auto_df) if tax_auto_df is not None else 0
    if quality_df is not None:
        tm = summary_metric(quality_df, "taxonomy_manual_rows")
        ta = summary_metric(quality_df, "taxonomy_auto_rows")
        if tm is not None:
            tax_manual_rows = int(tm)
        if ta is not None:
            tax_auto_rows = int(ta)

    audit_total = audit_high = audit_medium = audit_low = 0
    if audit_report_df is not None and "severity" in audit_report_df.columns:
        audit_total = len(audit_report_df)
        sev = audit_report_df["severity"].astype(str).str.lower()
        audit_high = int((sev == "high").sum())
        audit_medium = int((sev == "medium").sum())
        audit_low = int((sev == "low").sum())
    elif quality_df is not None:
        audit_total = int(summary_metric(quality_df, "total_audit_issues") or 0)
        audit_high = int(summary_metric(quality_df, "high_audit_issues") or 0)
        audit_medium = int(summary_metric(quality_df, "medium_audit_issues") or 0)
        audit_low = int(summary_metric(quality_df, "low_audit_issues") or 0)

    high_queue = len(queue_high_df) if queue_high_df is not None else 0
    if quality_df is not None:
        hq = summary_metric(quality_df, "high_review_queue_count")
        if hq is not None:
            high_queue = int(hq)

    passive_unknown = passive_extracted = 0
    passive_proposal_rows = 0
    prop_high = prop_medium = prop_low = 0
    passive_unique_count = 0

    if passive_summary_df is not None:
        passive_unknown = int(summary_metric(passive_summary_df, "passive_tags_unknown_count") or 0)
        passive_extracted = int(summary_metric(passive_summary_df, "passive_text_extracted_count") or 0)
        prop_high = int(summary_metric(passive_summary_df, "high_confidence_proposals") or 0)
        prop_medium = int(summary_metric(passive_summary_df, "medium_confidence_proposals") or 0)
        prop_low = int(summary_metric(passive_summary_df, "low_confidence_proposals") or 0)
        passive_unique_count = int(
            summary_metric(passive_summary_df, "unique_mechanics_detected_count") or 0
        )
    elif manual_df is not None and "passive_tags" in manual_df.columns:
        passive_unknown = int(
            manual_df["passive_tags"].astype(str).str.upper().eq("UNKNOWN_FROM_SOURCE").sum()
        )

    if passive_proposals_df is not None:
        passive_proposal_rows = len(passive_proposals_df)
        if "confidence" in passive_proposals_df.columns:
            conf = passive_proposals_df["confidence"].astype(str).str.lower()
            prop_high = int((conf == "high").sum())
            prop_medium = int((conf == "medium").sum())
            prop_low = int((conf == "low").sum())

    if passive_unique_df is not None:
        passive_unique_count = len(passive_unique_df)

    ego_rows = len(ego_seed_df) if ego_seed_df is not None else 0
    ego_cols = len(ego_template_df.columns) if ego_template_df is not None else 0

    def add(metric: str, value: Any, source: str, notes: str = "") -> None:
        rows.append(metric_row(metric, value, source, notes))

    add("identity_rows", identity_rows, "identities_seed.csv", "manual seed — джерело істини MVP")
    add("identity_columns", identity_cols, "identities_seed_template.csv", "еталон схеми CSV")
    add("identity_verified_true", verified_true, "identities_seed.csv", "is_verified=True")
    add("identity_verified_false", verified_false, "identities_seed.csv", "is_verified=False")
    add(
        "duplicate_id_code_count",
        dup_count,
        "identities_seed.csv",
        "дублікати id_code у manual seed",
    )
    add("identity_auto_rows", auto_rows, "identities_seed_auto.csv", "авто-кандидати bulk import")
    add(
        "identity_manual_only_count",
        manual_only,
        "identity_dataset_quality_summary.csv",
        "id_code лише в manual",
    )
    add(
        "identity_auto_only_count",
        auto_only,
        "identity_dataset_quality_summary.csv",
        "id_code лише в auto",
    )
    add("taxonomy_manual_rows", tax_manual_rows, "effect_tag_taxonomy.csv", "перевірена manual taxonomy")
    add("taxonomy_auto_rows", tax_auto_rows, "effect_tag_taxonomy_auto.csv", "авто taxonomy")
    add(
        "audit_total_issues",
        audit_total,
        "identity_effects_audit_report.csv",
        "рядки-порушення в детальному аудиті",
    )
    add("audit_high_issues", audit_high, "identity_effects_audit_report.csv", "severity=high")
    add("audit_medium_issues", audit_medium, "identity_effects_audit_report.csv", "severity=medium")
    add("audit_low_issues", audit_low, "identity_effects_audit_report.csv", "severity=low")
    add(
        "high_review_queue_count",
        high_queue,
        "identity_review_queue_high.csv",
        "ідентичності з high пріоритетом рев’ю",
    )
    add(
        "passive_tags_unknown_count",
        passive_unknown,
        "identity_passives_audit_summary.csv",
        "passive_tags=UNKNOWN_FROM_SOURCE",
    )
    add(
        "passive_text_extracted_count",
        passive_extracted,
        "identity_passives_audit_summary.csv",
        "ідентичності з витягнутим passive текстом",
    )
    add(
        "passive_proposal_rows",
        passive_proposal_rows,
        "identity_passive_tag_proposals.csv",
        "рядки пропозицій passive_tags",
    )
    add(
        "passive_proposals_high_confidence",
        prop_high,
        "identity_passive_tag_proposals.csv",
        "confidence=high",
    )
    add(
        "passive_proposals_medium_confidence",
        prop_medium,
        "identity_passive_tag_proposals.csv",
        "confidence=medium",
    )
    add(
        "passive_proposals_low_confidence",
        prop_low,
        "identity_passive_tag_proposals.csv",
        "confidence=low",
    )
    add(
        "passive_unique_mechanics_count",
        passive_unique_count,
        "identity_passive_unique_mechanics.csv",
        "рядки звіту унікальних механік",
    )
    add(
        "ego_seed_rows",
        ego_rows,
        "ego_seed.csv",
        "дані E.G.O (порожній шар — лише заголовок)",
    )
    add(
        "ego_template_columns",
        ego_cols,
        "ego_seed_template.csv",
        "колонки схеми E.G.O",
    )
    add(
        "current_identity_layer_status",
        CURRENT_IDENTITY_LAYER_STATUS,
        "coursework_dataset_metrics.csv",
        "заморозка identity шару для coursework MVP",
    )
    add(
        "current_ego_layer_status",
        CURRENT_EGO_LAYER_STATUS,
        "ego_seed_template.csv / ego_seed.csv",
        "шаблон створено; рядки даних не заповнені",
    )
    add(
        "current_recommender_status",
        CURRENT_RECOMMENDER_STATUS,
        "coursework_dataset_metrics.csv",
        "pipeline даних готовий до quality-aware scoring",
    )

    return rows


def print_ukrainian_report(
    metrics_df: pd.DataFrame,
    sha_before: str,
    sha_after: str,
    verified_before: dict[str, int],
    verified_after: dict[str, int],
    identity_rows: int,
) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    created = [
        OUT_PATH,
        PROJECT_ROOT / "docs" / "coursework_report_outline.md",
        PROJECT_ROOT / "docs" / "coursework_report_materials.md",
        PROJECT_ROOT / "docs" / "coursework_figures_plan.md",
        PROJECT_ROOT / "docs" / "coursework_tables_plan.md",
    ]

    print("=== MVP 0.8.0 — пакет підготовки курсового звіту ===\n")
    print("Створено/оновлено:")
    for p in created:
        rel = p.relative_to(PROJECT_ROOT) if p.is_relative_to(PROJECT_ROOT) else p
        print(f"  - {rel}")
    print("  - docs/project_status.md")
    print("  - docs/data_pipeline.md")
    print("  - CHANGELOG.md")

    print("\nЗібрані метрики (coursework_dataset_metrics.csv):")
    for _, r in metrics_df.iterrows():
        print(f"  {r['metric']}: {r['value']}")

    print("\nПідготовлено:")
    print("  - зміст звіту (coursework_report_outline.md)")
    print("  - матеріали для тексту (coursework_report_materials.md)")
    print("  - план рисунків (coursework_figures_plan.md)")
    print("  - план таблиць (coursework_tables_plan.md)")

    print("\n--- Цілісність identities_seed.csv ---")
    print(f"SHA256 до:    {sha_before}")
    print(f"SHA256 після: {sha_after}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ — ПОМИЛКА'}")
    print(f"Рядків: {identity_rows} (очікується 175)")
    print(f"is_verified: {verified_before} → {verified_after}")

    print("\nРекомендований наступний крок:")
    print(
        "  Писати текст курсової за docs/coursework_report_outline.md, "
        "вставляючи таблиці з coursework_dataset_metrics.csv та планів "
        "coursework_tables_plan.md / coursework_figures_plan.md; "
        "формулювання — з coursework_report_materials.md."
    )


def main() -> int:
    if not SEED_MANUAL.is_file():
        print(f"Відсутній файл: {SEED_MANUAL}", file=sys.stderr)
        return 1

    sha_before = seed_sha256()
    manual_df = read_csv_if_exists(SEED_MANUAL)
    verified_before = verified_distribution(manual_df) if manual_df is not None else {}
    identity_rows = len(manual_df) if manual_df is not None else 0

    metrics = collect_metrics()
    metrics_df = pd.DataFrame(metrics, columns=OUTPUT_COLUMNS)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    metrics_df.to_csv(OUT_PATH, index=False, encoding="utf-8")

    sha_after = seed_sha256()
    manual_after = read_csv_if_exists(SEED_MANUAL)
    verified_after = verified_distribution(manual_after) if manual_after is not None else {}

    print_ukrainian_report(
        metrics_df, sha_before, sha_after, verified_before, verified_after, identity_rows
    )

    ok = (
        sha_before == sha_after
        and identity_rows == 175
        and verified_before == verified_after
        and verified_before.get("true", 0) == 5
        and verified_before.get("false", 0) == 170
    )
    if not ok:
        print("\nПОПЕРЕДЖЕННЯ: перевірка цілісності seed не збіглась з очікуванням.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
