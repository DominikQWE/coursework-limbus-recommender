"""
MVP 0.6.15 — Identity dataset freeze: validation + final quality CSV reports + console summary.

Does NOT modify identities_seed.csv or identities_seed_auto.csv.

Run from project root:

    python scripts/finalize_identity_dataset_report.py
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"

SEED_MANUAL = INTERIM / "identities_seed.csv"
SEED_AUTO = INTERIM / "identities_seed_auto.csv"
SEED_TEMPLATE = INTERIM / "identities_seed_template.csv"
TAX_MANUAL = INTERIM / "effect_tag_taxonomy.csv"
TAX_AUTO = INTERIM / "effect_tag_taxonomy_auto.csv"
AUDIT_REPORT = INTERIM / "identity_effects_audit_report.csv"
AUDIT_SUMMARY = INTERIM / "identity_effects_audit_summary.csv"
QUEUE_HIGH = INTERIM / "identity_review_queue_high.csv"

OUT_FINAL = INTERIM / "identity_dataset_final_report.csv"
OUT_SUMMARY = INTERIM / "identity_dataset_quality_summary.csv"
OUT_UNRESOLVED = INTERIM / "identity_dataset_unresolved_issues.csv"

AUDIT_SCRIPT = PROJECT_ROOT / "scripts" / "audit_identity_effects.py"
QUEUE_SCRIPT = PROJECT_ROOT / "scripts" / "build_identity_review_queue.py"

TAG_FIELDS_FOR_MINING = [
    "status_tags",
    "passive_tags",
    "ego_focus",
    "skill_1_effect_tags",
    "skill_2_effect_tags",
    "skill_3_effect_tags",
    "defense_skill_effect_tags",
]

UNKNOWN_MARKERS = frozenset(
    {
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)

TAXONOMY_REQUIRED_COLUMNS = [
    "tag",
    "display_name",
    "category",
    "scope",
    "description",
    "is_core_status",
    "is_unique_mechanic",
    "is_buff",
    "is_debuff",
    "is_resource",
    "related_tags",
    "aliases",
    "source_url",
    "source_note",
    "is_verified",
    "audit_strength",
    "audit_expected_when",
    "audit_notes",
]


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def parse_bool_verified(val: Any) -> bool:
    return cell_str(val).lower() in {"true", "1", "yes"}


def extract_seed_tags(df: pd.DataFrame) -> set[str]:
    acc: set[str] = set()
    for col in TAG_FIELDS_FOR_MINING:
        if col not in df.columns:
            continue
        for val in df[col].tolist():
            if val is None or (isinstance(val, float) and pd.isna(val)):
                continue
            s = str(val).strip()
            if not s or s.upper() in UNKNOWN_MARKERS:
                continue
            for part in re.split(r"[;,]", s):
                t = part.strip().lower().replace(" ", "_")
                if t and t.upper() not in UNKNOWN_MARKERS:
                    acc.add(t)
    return acc


def taxonomy_tag_set(path: Path) -> set[str]:
    if not path.is_file() or path.stat().st_size == 0:
        return set()
    df = pd.read_csv(path, dtype=str)
    if "tag" not in df.columns:
        return set()
    return {str(x).strip().lower() for x in df["tag"].tolist() if str(x).strip()}


def dup_tag_count(path: Path) -> int:
    if not path.is_file() or path.stat().st_size == 0:
        return 0
    df = pd.read_csv(path, dtype=str)
    if "tag" not in df.columns:
        return 0
    vc = df["tag"].astype(str).str.strip().str.lower().value_counts()
    return int((vc > 1).sum())


def quality_tier(
    verified: bool, high: int, medium: int
) -> str:
    if verified:
        if high > 0:
            return "verified_needs_review"
        if medium > 0:
            return "verified_needs_minor_cleanup"
        # high==0 and medium==0
        return "verified_clean"
    if high > 0:
        return "unverified_high_risk"
    if medium > 0:
        return "unverified_medium_risk"
    return "unverified_low_risk"


def recommend_future_action(
    *,
    tier: str,
    passive_val: str,
    missing_tags: int,
    missing_expected: int,
    tag_no_support: int,
    optional_um: int,
    source_url_issues: int,
) -> str:
    pv = passive_val.upper()
    if "UNKNOWN_FROM_SOURCE" in pv or (not cell_str(passive_val)):
        if tier.startswith("unverified") or tier == "verified_needs_review":
            return "passive_manual_review"
    if optional_um > 0 and tier != "verified_clean":
        return "unique_mechanic_parser_review"
    if source_url_issues > 0:
        return "source_page_manual_verification"
    if missing_expected > 3 or tag_no_support > 3:
        return "optional_effect_tag_cleanup"
    if missing_tags > 0:
        return "optional_effect_tag_cleanup"
    if tier == "verified_clean":
        return "no_action_for_mvp"
    if tier in ("verified_needs_minor_cleanup", "unverified_low_risk"):
        return "optional_effect_tag_cleanup"
    if tier == "unverified_medium_risk":
        return "keep_unverified_until_reviewed"
    if tier == "unverified_high_risk":
        return "source_page_manual_verification"
    if tier == "verified_needs_review":
        return "source_page_manual_verification"
    return "keep_unverified_until_reviewed"


def main_issue_types_for_id(report_df: pd.DataFrame, id_code: str) -> str:
    sub = report_df[report_df["id_code"].astype(str) == id_code]
    if len(sub) == 0:
        return ""
    counts = sub["issue_type"].value_counts().head(8)
    return ";".join(f"{k}:{int(v)}" for k, v in counts.items())


def per_id_issue_counts(report_df: pd.DataFrame, id_code: str, issue_type: str) -> int:
    sub = report_df[
        (report_df["id_code"].astype(str) == id_code)
        & (report_df["issue_type"].astype(str) == issue_type)
    ]
    return len(sub)


def run_audit_pipeline() -> None:
    r1 = subprocess.run(
        [sys.executable, str(AUDIT_SCRIPT)],
        cwd=str(PROJECT_ROOT),
        capture_output=False,
    )
    if r1.returncode != 0:
        print("ERROR: audit_identity_effects.py failed", file=sys.stderr)
        sys.exit(r1.returncode)
    r2 = subprocess.run(
        [sys.executable, str(QUEUE_SCRIPT)],
        cwd=str(PROJECT_ROOT),
        capture_output=False,
    )
    if r2.returncode != 0:
        print("ERROR: build_identity_review_queue.py failed", file=sys.stderr)
        sys.exit(r2.returncode)


def validate_seeds() -> dict[str, Any]:
    ok: dict[str, Any] = {}
    for label, p in (
        ("manual", SEED_MANUAL),
        ("auto", SEED_AUTO),
        ("template", SEED_TEMPLATE),
    ):
        ok[f"{label}_exists"] = p.is_file()

    man = pd.read_csv(SEED_MANUAL, dtype=object) if ok["manual_exists"] else pd.DataFrame()
    auto = pd.read_csv(SEED_AUTO, dtype=object) if ok["auto_exists"] else pd.DataFrame()
    tmpl_cols = list(pd.read_csv(SEED_TEMPLATE, nrows=0).columns) if ok["template_exists"] else []

    ok["manual_rows"] = len(man)
    ok["auto_rows"] = len(auto)
    ok["template_column_count"] = len(tmpl_cols)
    ok["manual_cols_match_template"] = list(man.columns) == tmpl_cols if len(man) else False
    ok["auto_cols_match_template"] = list(auto.columns) == tmpl_cols if len(auto) else False

    mid = set(man["id_code"].astype(str).str.strip()) if "id_code" in man.columns else set()
    aid = set(auto["id_code"].astype(str).str.strip()) if "id_code" in auto.columns else set()
    ok["manual_unique_id_code"] = len(mid)
    ok["duplicate_id_code_manual"] = int(man["id_code"].duplicated().sum()) if "id_code" in man.columns else -1
    ok["duplicate_id_code_auto"] = int(auto["id_code"].duplicated().sum()) if "id_code" in auto.columns else -1
    ok["auto_only_count"] = len(aid - mid)
    ok["manual_only_count"] = len(mid - aid)
    ok["manual_only_id_codes"] = sorted(mid - aid) if "id_code" in man.columns else []
    ok["auto_only_id_codes"] = sorted(aid - mid) if "id_code" in auto.columns else []

    if "is_verified" in man.columns:
        vb = man["is_verified"].map(parse_bool_verified)
        ok["verified_true_count"] = int(vb.sum())
        ok["verified_false_count"] = int((~vb).sum())
    else:
        ok["verified_true_count"] = -1
        ok["verified_false_count"] = -1

    return ok


def validate_taxonomy() -> dict[str, Any]:
    out: dict[str, Any] = {}
    out["manual_exists"] = TAX_MANUAL.is_file()
    out["auto_exists"] = TAX_AUTO.is_file()
    out["taxonomy_manual_rows"] = 0
    out["taxonomy_auto_rows"] = 0
    for key, path in (("manual", TAX_MANUAL), ("auto", TAX_AUTO)):
        attr = "taxonomy_manual_rows" if key == "manual" else "taxonomy_auto_rows"
        if path.is_file() and path.stat().st_size > 0:
            df = pd.read_csv(path, dtype=str)
            out[attr] = len(df)
            missing = [c for c in TAXONOMY_REQUIRED_COLUMNS if c not in df.columns]
            out[f"{key}_missing_cols"] = missing
        else:
            out[attr] = 0
            out[f"{key}_missing_cols"] = list(TAXONOMY_REQUIRED_COLUMNS)

    out["dup_tag_manual"] = dup_tag_count(TAX_MANUAL)
    out["dup_tag_auto"] = dup_tag_count(TAX_AUTO)
    tu = taxonomy_tag_set(TAX_MANUAL) | taxonomy_tag_set(TAX_AUTO)
    out["love_hate_present"] = "love_hate" in tu
    out["charge_present"] = "charge" in tu
    out["lh_alias_safe"] = True
    if TAX_MANUAL.is_file():
        mdf = pd.read_csv(TAX_MANUAL, dtype=str).fillna("")
        if "tag" in mdf.columns:
            lh = mdf[mdf["tag"].astype(str).str.lower() == "love_hate"]
            if len(lh):
                raw_aliases = str(lh.iloc[0].get("aliases", ""))
                for part in re.split(r"[;,]", raw_aliases.lower()):
                    tok = part.strip().replace(" ", "_")
                    if tok == "charge":
                        out["lh_alias_safe"] = False
                        break
    return out


def main() -> int:
    print("=== MVP 0.6.15 — фіналізація identity dataset ===\n")

    digest_before = hashlib.sha256(SEED_MANUAL.read_bytes()).hexdigest() if SEED_MANUAL.is_file() else ""

    seed_ok = validate_seeds()
    tax_ok = validate_taxonomy()

    if not (seed_ok["manual_exists"] and seed_ok["auto_exists"] and seed_ok["template_exists"]):
        print("ERROR: бракує identities_seed.csv, identities_seed_auto.csv або шаблону.", file=sys.stderr)
        return 1
    if not (tax_ok["manual_exists"] and tax_ok["auto_exists"]):
        print("ERROR: бракує effect_tag_taxonomy.csv або effect_tag_taxonomy_auto.csv.", file=sys.stderr)
        return 1

    print("Перевірка seed:")
    print(
        f"  файли: identities_seed={'ОК' if seed_ok['manual_exists'] else 'немає'}, "
        f"identities_seed_auto={'ОК' if seed_ok['auto_exists'] else 'немає'}, "
        f"template={'ОК' if seed_ok['template_exists'] else 'немає'}"
    )
    print("  завантаження pandas для manual/auto seed: успішно")
    print(f"  manual_rows={seed_ok['manual_rows']} auto_rows={seed_ok['auto_rows']}")
    print(f"  duplicate_id_code_manual={seed_ok['duplicate_id_code_manual']} auto={seed_ok['duplicate_id_code_auto']}")
    print(f"  auto_only={seed_ok['auto_only_count']} manual_only={seed_ok['manual_only_count']}")
    print(f"  verified True/False: {seed_ok['verified_true_count']}/{seed_ok['verified_false_count']}")
    print(f"  колонки як у шаблоні: manual={seed_ok['manual_cols_match_template']} auto={seed_ok['auto_cols_match_template']}")

    print("\nПеревірка taxonomy:")
    print(
        f"  рядки manual/auto: {tax_ok['taxonomy_manual_rows']}/{tax_ok['taxonomy_auto_rows']}"
    )
    print(f"  dup_tag manual/auto: {tax_ok['dup_tag_manual']}/{tax_ok['dup_tag_auto']}")
    print(f"  Love/Hate + Charge окремо: love_hate={tax_ok['love_hate_present']} charge={tax_ok['charge_present']} alias_safe={tax_ok['lh_alias_safe']}")
    for side in ("manual", "auto"):
        mc = tax_ok[f"{side}_missing_cols"]
        if mc:
            print(f"  УВАГА: taxonomy {side} бракує колонок: {mc}")

    man_df = pd.read_csv(SEED_MANUAL, dtype=object)

    verified_snapshot_before = (
        man_df[["id_code", "is_verified"]]
        .astype(str)
        .sort_values("id_code")
        .reset_index(drop=True)
    )

    run_audit_pipeline()

    digest_after = hashlib.sha256(SEED_MANUAL.read_bytes()).hexdigest() if SEED_MANUAL.is_file() else ""
    man_after = pd.read_csv(SEED_MANUAL, dtype=object)
    verified_snapshot_after = (
        man_after[["id_code", "is_verified"]]
        .astype(str)
        .sort_values("id_code")
        .reset_index(drop=True)
    )
    is_verified_unchanged = verified_snapshot_before.equals(verified_snapshot_after)

    print(f"\nБезпека seed:")
    print(f"  SHA256 identities_seed.csv до/після аудиту: збіг={digest_before == digest_after}")
    print(f"  Колонка is_verified не змінена (порівняння по id_code): {is_verified_unchanged}")
    print("  Merge/patch seed цим скриптом не виконується.")

    man_df = man_after
    summary_df = pd.read_csv(AUDIT_SUMMARY, dtype=object) if AUDIT_SUMMARY.is_file() else pd.DataFrame()
    report_df = pd.read_csv(AUDIT_REPORT, dtype=object) if AUDIT_REPORT.is_file() else pd.DataFrame()
    queue_high_df = pd.read_csv(QUEUE_HIGH, dtype=object) if QUEUE_HIGH.is_file() else pd.DataFrame()

    tax_union = taxonomy_tag_set(TAX_MANUAL) | taxonomy_tag_set(TAX_AUTO)
    seed_tags = extract_seed_tags(man_df)
    missing_tax_tags = sorted(seed_tags - tax_union)

    # --- identity_dataset_final_report.csv ---
    rows_final: list[dict[str, Any]] = []
    sum_by_id = {str(r["id_code"]): r for _, r in summary_df.iterrows()} if len(summary_df) else {}

    for _, grow in man_df.iterrows():
        ic = cell_str(grow.get("id_code"))
        srow = sum_by_id.get(ic)
        if srow is None:
            total = high = medium = low = 0
            ap = "ok"
            miss_tags = miss_exp = 0
            pass_cov = sup_cov = src_iss = 0
        else:
            total = int(srow.get("total_issues") or 0)
            high = int(srow.get("high_issues") or 0)
            medium = int(srow.get("medium_issues") or 0)
            low = int(srow.get("low_issues") or 0)
            ap = cell_str(srow.get("audit_priority"))
            miss_tags = int(srow.get("missing_effect_tags_count") or 0)
            miss_exp = int(srow.get("missing_expected_tag_count") or 0)
            pass_cov = int(srow.get("passive_coverage_issues") or 0)
            sup_cov = int(srow.get("support_passive_coverage_issues") or 0)
            src_iss = int(srow.get("source_url_issues") or 0)

        verified = parse_bool_verified(grow.get("is_verified"))
        tier = quality_tier(verified, high, medium)
        passive_val = cell_str(grow.get("passive_tags"))
        tns = per_id_issue_counts(report_df, ic, "tag_without_text_support")
        oum = per_id_issue_counts(report_df, ic, "optional_unique_mechanic_tag_missing")

        rfa = recommend_future_action(
            tier=tier,
            passive_val=passive_val,
            missing_tags=miss_tags,
            missing_expected=miss_exp,
            tag_no_support=tns,
            optional_um=oum,
            source_url_issues=src_iss,
        )

        mit = main_issue_types_for_id(report_df, ic) if len(report_df) else ""

        rows_final.append(
            {
                "id_code": ic,
                "display_name": cell_str(grow.get("display_name")),
                "sinner": cell_str(grow.get("sinner")),
                "archetype": cell_str(grow.get("archetype")),
                "is_verified": verified,
                "source_url": cell_str(grow.get("source_url")),
                "total_audit_issues": total,
                "high_issues": high,
                "medium_issues": medium,
                "low_issues": low,
                "audit_priority": ap,
                "main_issue_types": mit,
                "quality_tier": tier,
                "recommended_future_action": rfa,
            }
        )

    final_df = pd.DataFrame(rows_final)
    INTERIM.mkdir(parents=True, exist_ok=True)
    final_df.to_csv(OUT_FINAL, index=False, encoding="utf-8")

    tier_counts = final_df["quality_tier"].value_counts().to_dict()
    total_issues = int(report_df.shape[0]) if len(report_df) else 0
    sev_counts = report_df["severity"].value_counts().to_dict() if len(report_df) and "severity" in report_df.columns else {}
    issue_type_vc = (
        report_df["issue_type"].value_counts().to_dict()
        if len(report_df) and "issue_type" in report_df.columns
        else {}
    )
    ap_vc = (
        summary_df["audit_priority"].astype(str).value_counts().to_dict()
        if len(summary_df) and "audit_priority" in summary_df.columns
        else {}
    )

    high_q = len(queue_high_df) if len(queue_high_df) else 0

    summary_metrics: list[tuple[str, str]] = [
        ("manual_seed_rows", str(seed_ok["manual_rows"])),
        ("auto_seed_rows", str(seed_ok["auto_rows"])),
        ("template_column_count", str(seed_ok["template_column_count"])),
        ("duplicate_id_code_count", str(seed_ok["duplicate_id_code_manual"])),
        ("duplicate_id_code_count_manual", str(seed_ok["duplicate_id_code_manual"])),
        ("duplicate_id_code_count_auto", str(seed_ok["duplicate_id_code_auto"])),
        ("auto_only_count", str(seed_ok["auto_only_count"])),
        ("manual_only_count", str(seed_ok["manual_only_count"])),
        ("manual_only_id_codes", json.dumps(seed_ok["manual_only_id_codes"], ensure_ascii=False)),
        ("auto_only_id_codes", json.dumps(seed_ok["auto_only_id_codes"], ensure_ascii=False)),
        ("verified_true_count", str(seed_ok["verified_true_count"])),
        ("verified_false_count", str(seed_ok["verified_false_count"])),
        ("taxonomy_manual_rows", str(tax_ok["taxonomy_manual_rows"])),
        ("taxonomy_auto_rows", str(tax_ok["taxonomy_auto_rows"])),
        ("taxonomy_missing_seed_tags", str(len(missing_tax_tags))),
        ("total_audit_issues", str(total_issues)),
        ("high_audit_issues", str(int(sev_counts.get("high", 0)))),
        ("medium_audit_issues", str(int(sev_counts.get("medium", 0)))),
        ("low_audit_issues", str(int(sev_counts.get("low", 0)))),
        ("audit_priority_distribution", json.dumps(ap_vc, ensure_ascii=False)),
        ("issue_type_counts", json.dumps(issue_type_vc, ensure_ascii=False)),
        ("high_review_queue_count", str(high_q)),
        ("quality_tier_counts", json.dumps(tier_counts, ensure_ascii=False)),
        ("current_identity_layer_status", "identity_dataset_frozen_for_mvp_with_known_limitations"),
    ]
    pd.DataFrame(summary_metrics, columns=["metric", "value"]).to_csv(
        OUT_SUMMARY, index=False, encoding="utf-8"
    )

    # unresolved aggregated
    passive_unknown = int(
        man_df["passive_tags"]
        .astype(str)
        .str.upper()
        .str.contains("UNKNOWN_FROM_SOURCE", na=False)
        .sum()
    )
    mec = int((report_df["issue_type"] == "missing_expected_tag").sum()) if len(report_df) else 0
    tws = int((report_df["issue_type"] == "tag_without_text_support").sum()) if len(report_df) else 0
    oum_total = int((report_df["issue_type"] == "optional_unique_mechanic_tag_missing").sum()) if len(report_df) else 0

    unresolved_rows = [
        {
            "issue_area": "passive_tags quality",
            "issue_summary": "Пасивні теги UNKNOWN_FROM_SOURCE або неповний опис у source_note",
            "affected_count": passive_unknown,
            "severity": "mixed",
            "suggested_future_milestone": "MVP E.G.O layer або окремий passive parser batch",
            "notes": "Частина high audit_priority через passive_tags; не блокує структурну повноту 175 id_code.",
        },
        {
            "issue_area": "missing_expected_tag audit noise",
            "issue_summary": "Розбіжність між стислим текстом ефекту та наборами тегів (taxonomy-aware audit)",
            "affected_count": mec,
            "severity": "low_to_medium",
            "suggested_future_milestone": "Точкове узгодження імпортера / audit_strength у taxonomy",
            "notes": "Агрегована кількість рядків audit report, не унікальні ідентичності.",
        },
        {
            "issue_area": "tag_without_text_support audit noise",
            "issue_summary": "Тег у полі є, підтримка в короткому тексті/корпусі не знайдена автоматично",
            "affected_count": tws,
            "severity": "low",
            "suggested_future_milestone": "Розширення waiver patterns / corpus (як у MVP 0.6.14.2+)",
            "notes": "",
        },
        {
            "issue_area": "unique mechanics requiring parser support",
            "issue_summary": "optional_unique_mechanic_tag_missing та складні wiki-механіки",
            "affected_count": oum_total,
            "severity": "low",
            "suggested_future_milestone": "unique_mechanic_parser_review",
            "notes": "",
        },
        {
            "issue_area": "unverified auto-imported rows",
            "issue_summary": "is_verified=False після bulk/auto шляху; потребують людського рев’ю за бажанням",
            "affected_count": seed_ok["verified_false_count"],
            "severity": "informational",
            "suggested_future_milestone": "merge_reviewed_identities за явним id_code",
            "notes": "Очікувано для coursework MVP з прапорцями якості.",
        },
        {
            "issue_area": "E.G.O dataset layer",
            "issue_summary": "Окремий шар даних E.G.O не входить у цей freeze; рекомендер має враховувати обмеження identity-полів",
            "affected_count": "",
            "severity": "planned",
            "suggested_future_milestone": "Наступний етап після identity freeze",
            "notes": "Не є дефектом identity seed.",
        },
        {
            "issue_area": "manual vs auto id_code alignment",
            "issue_summary": "Розбіжність одного id_code між identities_seed.csv та identities_seed_auto.csv (placeholder unknown_from_source vs конкретний slug)",
            "affected_count": max(seed_ok["manual_only_count"], seed_ok["auto_only_count"]),
            "severity": "informational",
            "suggested_future_milestone": "Окремий реімпорт/auto refresh без зміни manual seed у межах MVP",
            "notes": f"manual_only={seed_ok['manual_only_id_codes']}; auto_only={seed_ok['auto_only_id_codes']}; merge не виконувався у цьому майлстоуні.",
        },
    ]
    pd.DataFrame(unresolved_rows).to_csv(OUT_UNRESOLVED, index=False, encoding="utf-8")

    top20 = (
        queue_high_df.head(20)["id_code"].astype(str).tolist()
        if len(queue_high_df) and "id_code" in queue_high_df.columns
        else []
    )

    regen_rel = [
        AUDIT_REPORT.relative_to(PROJECT_ROOT),
        AUDIT_SUMMARY.relative_to(PROJECT_ROOT),
        INTERIM.relative_to(PROJECT_ROOT) / "identity_review_queue_high.csv",
        INTERIM.relative_to(PROJECT_ROOT) / "identity_review_queue_fields.csv",
        INTERIM.relative_to(PROJECT_ROOT) / "identity_review_queue_summary.csv",
    ]

    print("\n--- Створені / оновлені файли ---")
    for p in regen_rel:
        print(f"  {p}")
    print(f"  {OUT_FINAL.relative_to(PROJECT_ROOT)}")
    print(f"  {OUT_SUMMARY.relative_to(PROJECT_ROOT)}")
    print(f"  {OUT_UNRESOLVED.relative_to(PROJECT_ROOT)}")

    print("\n--- Консольний звіт (українською) ---")
    print(f"  Рядків identity (manual seed): {len(man_df)}")
    print(f"  Перевірені / неперевірені (is_verified True/False): {seed_ok['verified_true_count']} / {seed_ok['verified_false_count']}")
    print(f"  Таксономія effect tags — рядки manual/auto: {tax_ok['taxonomy_manual_rows']} / {tax_ok['taxonomy_auto_rows']}")
    print(
        f"  Аудит — усього записів у звіті: {total_issues}; за severity high/medium/low: "
        f"{int(sev_counts.get('high', 0))} / {int(sev_counts.get('medium', 0))} / {int(sev_counts.get('low', 0))}"
    )
    print(f"  Розподіл audit_priority у summary: {ap_vc}")
    top_it = sorted(issue_type_vc.items(), key=lambda kv: kv[1], reverse=True)[:12]
    print(f"  Топ типів issue_type: {top_it}")
    print(f"  Якісні рівні (quality_tier): {tier_counts}")
    print(f"  High review queue — кількість рядків: {high_q}")
    print(f"  Топ-20 id_code з high-черги: {', '.join(top20)}")
    print(f"  SHA256 identities_seed.csv (не змінено): {digest_before == digest_after} ({digest_before[:16]}…)")

    exp_checks = [
        ("manual_rows", seed_ok["manual_rows"], 175),
        ("auto_rows", seed_ok["auto_rows"], 175),
        ("duplicate_id_code_manual", seed_ok["duplicate_id_code_manual"], 0),
        ("duplicate_id_code_auto", seed_ok["duplicate_id_code_auto"], 0),
        ("auto_only_count", seed_ok["auto_only_count"], 0),
        ("manual_only_count", seed_ok["manual_only_count"], 0),
        ("verified_true_count", seed_ok["verified_true_count"], 5),
        ("verified_false_count", seed_ok["verified_false_count"], 170),
    ]
    for name, got, want in exp_checks:
        if got != want:
            print(f"  УВАГА: очікування {name}={want}, фактично {got}")
    if seed_ok["manual_only_count"] or seed_ok["auto_only_count"]:
        print(f"  Деталь id_code лише в manual: {seed_ok['manual_only_id_codes']}")
        print(f"  Деталь id_code лише в auto: {seed_ok['auto_only_id_codes']}")

    print("\n  Відомі обмеження (агрегати для блокерів):")
    print(f"    passive_tags із UNKNOWN_FROM_SOURCE: {passive_unknown}")
    print(f"    рядки missing_expected_tag: {mec}")
    print(f"    рядки tag_without_text_support: {tws}")
    print(f"    рядки optional_unique_mechanic_tag_missing: {oum_total}")

    print("\n=== ВИСНОВОК ===")
    print(
        "Набір ідентичностей структурно повний і заморожений для MVP (175 рядків у manual seed); інфраструктура таксономії та аудиту на місці. "
        "Якщо manual та auto розходяться рівно одним id_code — це задокументовано у звітах, merge не виконується. "
        "Не стверджуємо повну ручну верифікацію всіх skill/passive ефектів; обмеження якості відстежуються у звітах аудиту та identity_dataset_unresolved_issues.csv. "
        "Рекомендер має враховувати is_verified та audit_priority при скорингу."
    )

    if digest_before != digest_after:
        print("ERROR: identities_seed.csv SHA256 changed!", file=sys.stderr)
        return 1
    if not is_verified_unchanged:
        print("ERROR: колонка is_verified у identities_seed.csv змінилась під час прогону!", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
