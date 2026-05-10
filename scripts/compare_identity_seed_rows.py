"""
MVP 0.6.5 — Compare manually verified seed rows vs auto-imported candidates.

Run from project root:

    python scripts/compare_identity_seed_rows.py

Does not write identities_seed.csv (manual verified seed remains untouched).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
MANUAL_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_auto.csv"
TEMPLATE_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_template.csv"
SOURCES_PATH = PROJECT_ROOT / "data" / "interim" / "identity_import_sources.csv"
REPORT_PATH = PROJECT_ROOT / "data" / "interim" / "identity_seed_comparison_report.csv"
REVIEW_PATH = PROJECT_ROOT / "data" / "interim" / "identity_seed_review_candidates.csv"
CONFLICT_INSPECTION_PATH = PROJECT_ROOT / "data" / "interim" / "identity_seed_conflict_inspection.csv"

UNKNOWN_MARKERS = frozenset(
    {"UNKNOWN_FROM_SOURCE", "UNKNOWN_FROM_SCREENSHOT", "UNKNOWN_OR_NOT_APPLICABLE"}
)
UNKNOWN_STRONG = frozenset({"UNKNOWN_FROM_SOURCE", "UNKNOWN_FROM_SCREENSHOT"})
UNKNOWN_WEAK = frozenset({"UNKNOWN_OR_NOT_APPLICABLE"})

TAG_FIELDS = frozenset(
    {
        "faction",
        "status_tags",
        "passive_tags",
        "ego_focus",
        "skill_1_effect_tags",
        "skill_2_effect_tags",
        "skill_3_effect_tags",
        "defense_skill_effect_tags",
    }
)

NUMERIC_FIELDS = frozenset(
    {
        "hp",
        "atk",
        "def",
        "speed_min",
        "speed_max",
        "identity_level",
        "uptie_tier",
        "skill_1_base_power",
        "skill_1_coin_power",
        "skill_1_coin_count",
        "skill_1_offense_level",
        "skill_1_attack_weight",
        "skill_1_copies",
        "skill_1_unbreakable_coin_count",
        "skill_2_base_power",
        "skill_2_coin_power",
        "skill_2_coin_count",
        "skill_2_offense_level",
        "skill_2_attack_weight",
        "skill_2_copies",
        "skill_2_unbreakable_coin_count",
        "skill_3_base_power",
        "skill_3_coin_power",
        "skill_3_coin_count",
        "skill_3_offense_level",
        "skill_3_attack_weight",
        "skill_3_copies",
        "skill_3_unbreakable_coin_count",
        "defense_skill_base_power",
        "defense_skill_coin_power",
        "defense_skill_level",
        "defense_skill_attack_weight",
    }
)

HIGH_PRIORITY_FIELDS = frozenset(
    {
        "id_code",
        "display_name",
        "sinner",
        "faction",
        "archetype",
        "hp",
        "def",
        "speed_min",
        "speed_max",
        "identity_level",
        "uptie_tier",
        "skill_1_name",
        "skill_1_attack_type",
        "skill_1_sin",
        "skill_1_base_power",
        "skill_1_coin_power",
        "skill_1_coin_count",
        "skill_1_offense_level",
        "skill_1_attack_weight",
        "skill_1_copies",
        "skill_2_name",
        "skill_2_attack_type",
        "skill_2_sin",
        "skill_2_base_power",
        "skill_2_coin_power",
        "skill_2_coin_count",
        "skill_2_offense_level",
        "skill_2_attack_weight",
        "skill_2_copies",
        "skill_3_name",
        "skill_3_attack_type",
        "skill_3_sin",
        "skill_3_base_power",
        "skill_3_coin_power",
        "skill_3_coin_count",
        "skill_3_offense_level",
        "skill_3_attack_weight",
        "skill_3_copies",
        "defense_skill_name",
        "defense_skill_type",
        "defense_skill_base_power",
        "defense_skill_coin_power",
        "defense_skill_level",
        "defense_skill_attack_weight",
        "status_tags",
        "passive_tags",
        "ego_focus",
        "source_url",
        "is_verified",
    }
)

REAL_CONFLICT_STATUS = "conflict"

INSPECTION_STATUSES = frozenset({REAL_CONFLICT_STATUS, "tag_set_inclusion_diff"})

STATUS_TO_SEVERITY_BASE = {
    "same": "info",
    "both_empty": "info",
    "manual_empty_auto_filled": "low",
    "manual_filled_auto_empty": "medium",
    "auto_unknown": "low",
    "manual_unknown": "low",
    "both_unknown": "medium",
    "conflict": "high",
    "new_auto_candidate": "review",
    "expected_difference": "info",
    "auto_source_available": "low",
    "tag_set_same": "info",
    "text_similar": "info",
    "manual_verified_auto_unverified": "info",
    "tag_set_inclusion_diff": "low",
}

STATUS_TO_RECOMMENDATION = {
    "same": "keep manual",
    "both_empty": "no action",
    "manual_empty_auto_filled": "consider filling from auto after review",
    "manual_filled_auto_empty": "keep manual",
    "conflict": "manual verified seed is source of truth; review auto source manually",
    "auto_unknown": "keep manual; importer could be improved",
    "manual_unknown": "consider replacing manually after checking auto source",
    "both_unknown": "requires external/manual verification",
    "new_auto_candidate": "review before adding to verified seed",
    "expected_difference": "expected metadata or formatting divergence",
    "auto_source_available": "consider copying source_url from auto after review",
    "tag_set_same": "keep manual formatting",
    "text_similar": "keep manual text; values match after light normalization",
    "manual_verified_auto_unverified": "keep manual verified status; auto rows must remain unverified",
    "tag_set_inclusion_diff": "tag sets differ by inclusion; compare manual_only_tags vs auto_only_tags",
}

TEST_IDS = (
    "the_ring_pointillist_student_yi_sang",
    "the_one_who_grips_faust",
    "the_manager_of_la_manchaland_don_quixote",
)


def cell_str(val: object) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val)


def is_empty(val: object) -> bool:
    if val is None:
        return True
    if isinstance(val, float) and pd.isna(val):
        return True
    return cell_str(val).strip() == ""


def is_unknown(val: object) -> bool:
    if is_empty(val):
        return False
    return cell_str(val).strip() in UNKNOWN_MARKERS


def unknown_marker(val: object) -> str | None:
    if is_empty(val):
        return None
    s = cell_str(val).strip()
    return s if s in UNKNOWN_MARKERS else None


def is_http_url(val: object) -> bool:
    s = cell_str(val).strip().lower()
    return s.startswith("http://") or s.startswith("https://")


def normalized_tag_set(raw: object) -> frozenset[str]:
    if is_empty(raw) or is_unknown(raw):
        return frozenset()
    out: set[str] = set()
    for p in cell_str(raw).split(";"):
        t = p.strip().lower().replace(" ", "_")
        if t:
            out.add(t)
    return frozenset(out)


def normalize_simple_text(val: object) -> str:
    s = cell_str(val).strip().lower()
    for curly in ("\u2019", "\u2018", "\u02bc"):
        s = s.replace(curly, "'")
    for dash in ("\u2013", "\u2014", "\u2212", "\u2010"):
        s = s.replace(dash, "-")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def parse_boolish(val: object) -> bool | None:
    s = cell_str(val).strip().lower()
    if s in ("true", "1", "yes"):
        return True
    if s in ("false", "0", "no"):
        return False
    return None


def parse_numeric_scalar(val: object) -> float | int | None:
    if is_empty(val) or is_unknown(val):
        return None
    s = cell_str(val).strip().replace(",", "")
    try:
        f = float(s)
        if abs(f - round(f)) < 1e-9:
            return int(round(f))
        return f
    except ValueError:
        return None


def severity_base(status: str) -> str:
    return STATUS_TO_SEVERITY_BASE.get(status, "info")


def severity_for(field: str, status: str, manual_raw: object, auto_raw: object) -> str:
    base = severity_base(status)

    if status == "both_unknown":
        mu = unknown_marker(manual_raw)
        au = unknown_marker(auto_raw)
        if mu in UNKNOWN_WEAK and au in UNKNOWN_WEAK:
            return "info"
        if mu in UNKNOWN_WEAK or au in UNKNOWN_WEAK:
            return "low"

    if status == "auto_unknown":
        return "low"

    hp = field in HIGH_PRIORITY_FIELDS
    if hp and status == REAL_CONFLICT_STATUS:
        return "high"
    if hp and status == "manual_empty_auto_filled":
        return "medium"
    if hp and status == "tag_set_inclusion_diff":
        return "medium"
    return base


def recommendation_for(status: str, addon: str) -> str:
    base = STATUS_TO_RECOMMENDATION.get(status, "")
    if addon:
        return f"{base}. {addon}" if base else addon
    return base


def compare_is_verified(manual_raw: object, auto_raw: object) -> tuple[str, str]:
    mb = parse_boolish(manual_raw)
    ab = parse_boolish(auto_raw)
    if mb is True and ab is False:
        return "manual_verified_auto_unverified", ""
    if mb is False and ab is True:
        return "expected_difference", "unexpected verified flag on auto candidate vs manual"
    if mb == ab and mb is not None:
        return "same", ""
    me = is_empty(manual_raw)
    ae = is_empty(auto_raw)
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)
    if me and ae:
        return "both_empty", ""
    if mu and au:
        return "both_unknown", ""
    if mu:
        return "manual_unknown", ""
    if au:
        return "auto_unknown", ""
    if me and not ae:
        return "manual_empty_auto_filled", ""
    if ae and not me:
        return "manual_filled_auto_empty", ""
    if cell_str(manual_raw).strip() == cell_str(auto_raw).strip():
        return "same", ""
    return "conflict", ""


def compare_source_url(manual_raw: object, auto_raw: object) -> tuple[str, str]:
    mh = is_http_url(manual_raw)
    ah = is_http_url(auto_raw)
    me = is_empty(manual_raw)
    ae = is_empty(auto_raw)
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)

    if mu and au:
        return "both_unknown", ""
    if mu and ah:
        return "auto_source_available", ""
    if mu:
        return "manual_unknown", ""

    if au:
        if mh:
            return "auto_unknown", ""
        if me:
            return "both_empty", ""
        return "auto_unknown", ""

    if me and ae:
        return "both_empty", ""
    if me and ah:
        return "auto_source_available", ""

    if mh and ah:
        if cell_str(manual_raw).strip() == cell_str(auto_raw).strip():
            return "same", ""
        return "expected_difference", "review source preference if needed"

    if mh and ae:
        return "manual_filled_auto_empty", ""

    if ah and not mh:
        return "manual_empty_auto_filled", ""

    if cell_str(manual_raw).strip() == cell_str(auto_raw).strip():
        return "same", ""
    return "expected_difference", ""


def compare_source_note(manual_raw: object, auto_raw: object) -> tuple[str, str]:
    me = is_empty(manual_raw)
    ae = is_empty(auto_raw)
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)

    if me and ae:
        return "both_empty", ""
    if mu and au:
        return "both_unknown", ""
    if mu:
        return "manual_unknown", ""
    if au:
        return "auto_unknown", ""
    if me and not ae:
        return "manual_empty_auto_filled", ""
    if ae and not me:
        return "manual_filled_auto_empty", ""

    ms = cell_str(manual_raw).strip()
    a_s = cell_str(auto_raw).strip()
    if ms == a_s:
        return "same", ""

    return (
        "expected_difference",
        "keep manual source_note; auto note is importer metadata",
    )


def compare_tags_normalized(field: str, manual_raw: object, auto_raw: object) -> tuple[str, str]:
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)

    if mu and au:
        return "both_unknown", ""
    if mu:
        return "manual_unknown", ""
    if au:
        return "auto_unknown", ""

    nm = normalized_tag_set(manual_raw)
    na = normalized_tag_set(auto_raw)

    if not nm and not na:
        return "both_empty", ""
    if not nm and na:
        return "manual_empty_auto_filled", ""
    if nm and not na:
        return "manual_filled_auto_empty", ""
    if nm == na:
        return "tag_set_same", ""

    only_m = nm - na
    only_a = na - nm
    if not only_m or not only_a:
        addon = (
            f"manual_only_tags: {sorted(only_m)}; auto_only_tags: {sorted(only_a)}"
        )
        return "tag_set_inclusion_diff", addon

    addon = (
        f"manual_only_tags: {sorted(only_m)}; auto_only_tags: {sorted(only_a)}"
    )
    return REAL_CONFLICT_STATUS, addon


def compare_numeric_field(manual_raw: object, auto_raw: object) -> tuple[str, str]:
    me = is_empty(manual_raw)
    ae = is_empty(auto_raw)
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)

    if me and ae:
        return "both_empty", ""
    if mu and au:
        return "both_unknown", ""
    if mu:
        return "manual_unknown", ""
    if au:
        return "auto_unknown", ""

    pm = parse_numeric_scalar(manual_raw)
    pa = parse_numeric_scalar(auto_raw)

    if pm is not None and pa is not None:
        if pm == pa:
            return "same", ""
        return REAL_CONFLICT_STATUS, ""

    if me and not ae:
        return "manual_empty_auto_filled", ""
    if ae and not me:
        return "manual_filled_auto_empty", ""

    if cell_str(manual_raw).strip() == cell_str(auto_raw).strip():
        return "same", ""
    return REAL_CONFLICT_STATUS, ""


def compare_text_field(manual_raw: object, auto_raw: object) -> tuple[str, str]:
    me = is_empty(manual_raw)
    ae = is_empty(auto_raw)
    mu = is_unknown(manual_raw)
    au = is_unknown(auto_raw)

    if me and ae:
        return "both_empty", ""
    if mu and au:
        return "both_unknown", ""
    if mu:
        return "manual_unknown", ""
    if au:
        return "auto_unknown", ""
    if me and not ae:
        return "manual_empty_auto_filled", ""
    if ae and not me:
        return "manual_filled_auto_empty", ""

    if cell_str(manual_raw).strip() == cell_str(auto_raw).strip():
        return "same", ""

    if normalize_simple_text(manual_raw) == normalize_simple_text(auto_raw):
        return "text_similar", ""

    return REAL_CONFLICT_STATUS, ""


def compare_field(
    field: str,
    manual_raw: object,
    auto_raw: object,
) -> tuple[str, str]:
    if field == "is_verified":
        return compare_is_verified(manual_raw, auto_raw)
    if field == "source_url":
        return compare_source_url(manual_raw, auto_raw)
    if field == "source_note":
        return compare_source_note(manual_raw, auto_raw)
    if field in TAG_FIELDS:
        return compare_tags_normalized(field, manual_raw, auto_raw)
    if field in NUMERIC_FIELDS:
        return compare_numeric_field(manual_raw, auto_raw)
    return compare_text_field(manual_raw, auto_raw)


def field_group(field: str) -> str:
    # faction appears under core_identity per schema; tag-like semantics handled in likely_reason.
    if field in {"id_code", "display_name", "sinner", "faction", "archetype"}:
        return "core_identity"
    if field in {"hp", "atk", "def", "speed_min", "speed_max", "identity_level", "uptie_tier"}:
        return "stats"
    if field.startswith("skill_1_"):
        return "skill_1"
    if field.startswith("skill_2_"):
        return "skill_2"
    if field.startswith("skill_3_"):
        return "skill_3"
    if field.startswith("defense_skill_"):
        return "defense"
    if field in {"status_tags", "passive_tags", "ego_focus"}:
        return "tags"
    if field in {"source_url", "source_note", "is_verified"}:
        return "source"
    return "other"


def likely_reason_inspection(field: str) -> str:
    if "effect_text_short" in field:
        return "source wording / effect summarization differs"
    if "effect_tags" in field:
        return "tag extraction differs"
    if field in ("faction", "status_tags", "passive_tags", "ego_focus"):
        return "tag normalization or source coverage differs"
    if "base_power" in field:
        return "base power parsing differs or source does not expose value cleanly"
    if "coin_count" in field:
        return "coin parsing conflict; check coin icons and Coin I/II/III sections"
    if "copies" in field:
        return "skill copy parsing conflict; check Amt. xN / x3 x2 x1 rule"
    if field == "defense_skill_type":
        return "defense type interpretation differs; check Guard/Counter/Evade icon and explicit text"
    if field in ("hp", "def", "speed_min", "speed_max", "identity_level", "uptie_tier"):
        return "stat mismatch; check identity level and uptie"
    return "manual and auto values differ"


def recommended_source_inspection(field: str, manual_val: object, auto_val: object) -> str:
    mv_st = cell_str(manual_val).strip()
    av_st = cell_str(auto_val).strip()

    if field == "is_verified":
        return "manual"
    if field == "source_url":
        return "auto_after_review"
    if field == "source_note":
        return "manual"
    if "effect_text_short" in field:
        return "manual_verified_seed"

    if field in {"hp", "def", "speed_min", "speed_max", "identity_level", "uptie_tier"}:
        mv_weak = is_empty(manual_val) or unknown_marker(manual_val) is not None
        if mv_weak:
            if field == "identity_level" and av_st == "60":
                return "auto_after_review_if_uptie_confirms_IV"
            if field == "uptie_tier" and av_st.upper().replace(" ", "") in {"4", "IV"}:
                return "auto_after_review_if_level_confirms_60"
        return "manual_verified_seed"

    if "base_power" in field:
        return "manual_verified_seed"

    if "coin_count" in field or "copies" in field:
        if "UNKNOWN_FROM_SCREENSHOT" in mv_st:
            return "manual_verified_seed"
        if "UNKNOWN_FROM_SOURCE" in av_st or av_st == "":
            return "needs_manual_review"
        return "manual_verified_seed"

    if field in ("faction", "status_tags", "passive_tags", "ego_focus") or "effect_tags" in field:
        return "manual_verified_seed; consider adding missing auto tags after review"

    return "manual_verified_seed"


def recommended_action_inspection(
    field: str,
    comparison_status: str,
    manual_val: object,
    auto_val: object,
) -> str:
    av_st = cell_str(auto_val).strip()

    if field == "is_verified":
        return "keep_manual"

    if "effect_text_short" in field:
        return "review_manual_vs_auto"

    if comparison_status == "tag_set_inclusion_diff" or field in (
        "faction",
        "status_tags",
        "passive_tags",
        "ego_focus",
    ) or "effect_tags" in field:
        return "consider_adding_auto_tags"

    if "base_power" in field:
        if "UNKNOWN_FROM_SOURCE" in av_st:
            return "improve_importer_parser"
        return "review_manual_vs_auto"

    if "coin_count" in field or "copies" in field:
        return "check_source_page_manually"

    if field in ("hp", "def", "speed_min", "speed_max", "identity_level", "uptie_tier"):
        return "review_manual_vs_auto"

    if field in ("source_url", "source_note"):
        return "no_merge"

    return "review_manual_vs_auto"


def build_conflict_inspection(report_df: pd.DataFrame) -> pd.DataFrame:
    mask = report_df["comparison_status"].isin(INSPECTION_STATUSES)
    sub = report_df.loc[mask]
    out_rows: list[dict[str, Any]] = []
    for _, r in sub.iterrows():
        f = str(r["field"])
        cs = str(r["comparison_status"])
        mv = r["manual_value"]
        av = r["auto_value"]
        out_rows.append(
            {
                "id_code": r["id_code"],
                "display_name_manual": r["display_name_manual"],
                "display_name_auto": r["display_name_auto"],
                "field": f,
                "field_group": field_group(f),
                "manual_value": cell_str(mv),
                "auto_value": cell_str(av),
                "comparison_status": cs,
                "severity": r["severity"],
                "likely_reason": likely_reason_inspection(f),
                "recommended_source": recommended_source_inspection(f, mv, av),
                "recommended_action": recommended_action_inspection(f, cs, mv, av),
                "source_url_auto": r["source_url_auto"],
            }
        )
    return pd.DataFrame(out_rows)


def meaningful_unknown_rows(sub: pd.DataFrame) -> int:
    mask_au_strong = (sub["comparison_status"] == "auto_unknown") & sub["auto_value"].apply(
        lambda x: unknown_marker(x) in UNKNOWN_STRONG
    )
    mask_mu = sub["comparison_status"] == "manual_unknown"
    mask_bu = sub["comparison_status"] == "both_unknown"

    def both_weak_pair(row: pd.Series) -> bool:
        if row["comparison_status"] != "both_unknown":
            return False
        return unknown_marker(row["manual_value"]) in UNKNOWN_WEAK and unknown_marker(
            row["auto_value"]
        ) in UNKNOWN_WEAK

    weak_both = sub.apply(both_weak_pair, axis=1)
    bu_meaningful = mask_bu & ~weak_both
    return int(mask_au_strong.sum() + mask_mu.sum() + bu_meaningful.sum())


def validate_frames(
    manual_df: pd.DataFrame,
    auto_df: pd.DataFrame,
    template_cols: list[str],
) -> None:
    if "id_code" not in manual_df.columns:
        print("ERROR: manual_df must contain id_code.", file=sys.stderr)
        sys.exit(1)
    if "id_code" not in auto_df.columns:
        print("ERROR: auto_df must contain id_code.", file=sys.stderr)
        sys.exit(1)
    m_cols = list(manual_df.columns)
    a_cols = list(auto_df.columns)
    if m_cols != template_cols:
        print("ERROR: manual_df columns do not match template.", file=sys.stderr)
        print(f"  expected ({len(template_cols)}): {template_cols}", file=sys.stderr)
        print(f"  got manual ({len(m_cols)}): {m_cols}", file=sys.stderr)
        sys.exit(1)
    if a_cols != template_cols:
        print("ERROR: auto_df columns do not match template.", file=sys.stderr)
        print(f"  expected ({len(template_cols)}): {template_cols}", file=sys.stderr)
        print(f"  got auto ({len(a_cols)}): {a_cols}", file=sys.stderr)
        sys.exit(1)


def load_template_columns() -> list[str]:
    tdf = pd.read_csv(TEMPLATE_PATH, nrows=0)
    return list(tdf.columns)


def main() -> None:
    template_cols = load_template_columns()

    manual_df = pd.read_csv(MANUAL_PATH, dtype=object)
    auto_df = pd.read_csv(AUTO_PATH, dtype=object)

    source_df: pd.DataFrame | None = None
    if SOURCES_PATH.is_file():
        source_df = pd.read_csv(SOURCES_PATH, dtype=object)

    validate_frames(manual_df, auto_df, template_cols)

    if source_df is not None:
        print(f"(Loaded identity_import_sources.csv: {len(source_df)} rows — optional metadata.)")

    manual_by_id = manual_df.set_index("id_code", drop=False)
    auto_by_id = auto_df.set_index("id_code", drop=False)

    manual_ids = set(manual_by_id.index.astype(str))
    auto_ids = set(auto_by_id.index.astype(str))
    matching_ids = manual_ids & auto_ids
    new_auto_only = auto_ids - manual_ids

    report_rows: list[dict[str, Any]] = []
    compare_cols = list(template_cols)

    for aid in sorted(auto_ids):
        auto_row = auto_by_id.loc[aid]
        if isinstance(auto_row, pd.DataFrame):
            auto_row = auto_row.iloc[0]

        source_url_auto = cell_str(auto_row.get("source_url", ""))
        display_auto = cell_str(auto_row.get("display_name", ""))

        if aid not in manual_ids:
            display_manual = ""
            for field in compare_cols:
                av = auto_row.get(field, "")
                report_rows.append(
                    {
                        "id_code": aid,
                        "display_name_manual": display_manual,
                        "display_name_auto": display_auto,
                        "field": field,
                        "manual_value": "",
                        "auto_value": cell_str(av),
                        "comparison_status": "new_auto_candidate",
                        "severity": severity_for(field, "new_auto_candidate", "", ""),
                        "recommendation": recommendation_for("new_auto_candidate", ""),
                        "source_url_auto": source_url_auto,
                    }
                )
            continue

        manual_row = manual_by_id.loc[aid]
        if isinstance(manual_row, pd.DataFrame):
            manual_row = manual_row.iloc[0]

        display_manual = cell_str(manual_row.get("display_name", ""))

        for field in compare_cols:
            mv = manual_row.get(field, "")
            av = auto_row.get(field, "")
            status, addon = compare_field(field, mv, av)
            sev = severity_for(field, status, mv, av)
            rec = recommendation_for(status, addon)

            report_rows.append(
                {
                    "id_code": aid,
                    "display_name_manual": display_manual,
                    "display_name_auto": display_auto,
                    "field": field,
                    "manual_value": cell_str(mv),
                    "auto_value": cell_str(av),
                    "comparison_status": status,
                    "severity": sev,
                    "recommendation": rec,
                    "source_url_auto": source_url_auto,
                }
            )

    report_df = pd.DataFrame(report_rows)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(REPORT_PATH, index=False, encoding="utf-8")

    matched_report = report_df[report_df["comparison_status"] != "new_auto_candidate"]
    raw_conflict_rows = int((matched_report["comparison_status"] == REAL_CONFLICT_STATUS).sum())
    expected_diff_rows = int((matched_report["comparison_status"] == "expected_difference").sum())
    auto_src_rows = int((matched_report["comparison_status"] == "auto_source_available").sum())
    auto_unknown_rows = int((matched_report["comparison_status"] == "auto_unknown").sum())

    review_rows: list[dict[str, Any]] = []

    for aid in sorted(auto_ids):
        sub = report_df[report_df["id_code"] == aid]
        exists_manual = aid in matching_ids

        def cnt(status: str) -> int:
            return int((sub["comparison_status"] == status).sum())

        same_count = cnt("same")
        conflict_count = cnt(REAL_CONFLICT_STATUS)
        me_af = cnt("manual_empty_auto_filled")
        mf_ae = cnt("manual_filled_auto_empty")
        au_cnt = cnt("auto_unknown")
        mu_cnt = cnt("manual_unknown")
        bu_cnt = cnt("both_unknown")

        unknown_count = au_cnt + mu_cnt + bu_cnt
        meaningful_unknown_count = meaningful_unknown_rows(sub)

        expected_difference_count = cnt("expected_difference")
        auto_source_available_count = cnt("auto_source_available")
        tag_set_same_count = cnt("tag_set_same")
        text_similar_count = cnt("text_similar")

        high_severity_count = int((sub["severity"] == "high").sum())
        total_fields = len(sub)

        if not exists_manual:
            review_priority = "new"
        elif conflict_count > 0:
            review_priority = "high"
        elif me_af > 0 or meaningful_unknown_count > 0:
            review_priority = "medium"
        else:
            review_priority = "low"

        actions: list[str] = []
        if not exists_manual:
            actions.append("new_identity_candidate")
        elif conflict_count > 0:
            actions.append("review_conflicts")
        else:
            if me_af > 0:
                actions.append("consider_auto_fill_missing_fields")
            if au_cnt > 0:
                actions.append("improve_importer_parser")
            if not actions:
                actions.append("keep_manual")

        recommended_action = "; ".join(dict.fromkeys(actions))

        auto_row = auto_by_id.loc[aid]
        if isinstance(auto_row, pd.DataFrame):
            auto_row = auto_row.iloc[0]

        if exists_manual:
            mr = manual_by_id.loc[aid]
            if isinstance(mr, pd.DataFrame):
                mr = mr.iloc[0]
            display_name = cell_str(mr.get("display_name", ""))
        else:
            display_name = cell_str(auto_row.get("display_name", ""))

        review_rows.append(
            {
                "id_code": aid,
                "display_name": display_name,
                "exists_in_manual": exists_manual,
                "total_fields_compared": total_fields,
                "same_count": same_count,
                "conflict_count": conflict_count,
                "manual_empty_auto_filled_count": me_af,
                "manual_filled_auto_empty_count": mf_ae,
                "auto_unknown_count": au_cnt,
                "manual_unknown_count": mu_cnt,
                "both_unknown_count": bu_cnt,
                "unknown_count": unknown_count,
                "meaningful_unknown_count": meaningful_unknown_count,
                "expected_difference_count": expected_difference_count,
                "auto_source_available_count": auto_source_available_count,
                "tag_set_same_count": tag_set_same_count,
                "text_similar_count": text_similar_count,
                "high_severity_count": high_severity_count,
                "review_priority": review_priority,
                "recommended_action": recommended_action,
                "source_url_auto": cell_str(auto_row.get("source_url", "")),
            }
        )

    review_df = pd.DataFrame(review_rows)
    review_df.to_csv(REVIEW_PATH, index=False, encoding="utf-8")

    inspection_df = build_conflict_inspection(report_df)
    inspection_df.to_csv(CONFLICT_INSPECTION_PATH, index=False, encoding="utf-8")

    priority_rank = {"new": 4, "high": 3, "medium": 2, "low": 1}
    review_sorted = review_df.copy()
    review_sorted["_pr"] = review_sorted["review_priority"].map(priority_rank)
    review_sorted = review_sorted.sort_values(
        by=["_pr", "conflict_count", "high_severity_count"],
        ascending=[False, False, False],
    ).drop(columns=["_pr"])

    print("=== MVP 0.6.5 seed comparison (noise-aware) ===")
    print(f"Total comparison rows: {len(report_df)}")
    print(
        f"Real conflict rows (status={REAL_CONFLICT_STATUS!r}, matched identities only): {raw_conflict_rows}"
    )
    print(f"Expected difference rows: {expected_diff_rows}")
    print(f"Auto source available rows: {auto_src_rows}")
    print(f"Auto-unknown rows: {auto_unknown_rows}")
    print()
    print(f"1. Manual rows: {len(manual_df)}")
    print(f"2. Auto rows: {len(auto_df)}")
    print(f"3. Matching id_codes: {len(matching_ids)}")
    print(f"4. New auto-only candidates: {len(new_auto_only)}")
    hp_candidates = int((review_df["review_priority"] == "high").sum())
    print(f"5. High-priority review candidates (review_priority=high): {hp_candidates}")
    print("6. Top identities needing review (priority desc, conflicts desc, high_severity desc):")
    for _, rr in review_sorted.head(15).iterrows():
        print(
            f"   - {rr['id_code']}: priority={rr['review_priority']}, "
            f"real_conflicts={rr['conflict_count']}, high_severity={rr['high_severity_count']}, "
            f"action={rr['recommended_action']}"
        )

    print("7. Compact summary (test identities):")
    for tid in TEST_IDS:
        hit = review_df[review_df["id_code"] == tid]
        if hit.empty:
            print(f"   [{tid}] not present in auto_df")
            continue
        r0 = hit.iloc[0]
        print(
            f"   [{tid}] conflict_count={r0['conflict_count']}, "
            f"manual_empty_auto_filled_count={r0['manual_empty_auto_filled_count']}, "
            f"unknown_count={r0['unknown_count']}, meaningful_unknown_count={r0['meaningful_unknown_count']}, "
            f"high_severity_count={r0['high_severity_count']}, "
            f"expected_difference_count={r0['expected_difference_count']}, "
            f"tag_set_same_count={r0['tag_set_same_count']}, text_similar_count={r0['text_similar_count']}, "
            f"recommended_action={r0['recommended_action']}"
        )

    print("\n=== MVP 0.6.5.2 conflict inspection ===")
    print(f"1. Conflict inspection rows (conflict + tag_set_inclusion_diff): {len(inspection_df)}")
    print("2. Conflict rows by id_code:")
    if inspection_df.empty:
        print("   (none)")
    else:
        for icode, n in inspection_df.groupby("id_code").size().sort_values(ascending=False).items():
            print(f"   - {icode}: {int(n)}")
    print("3. Conflict rows by field_group:")
    if inspection_df.empty:
        print("   (none)")
    else:
        for grp, n in inspection_df.groupby("field_group").size().sort_values(ascending=False).items():
            print(f"   - {grp}: {int(n)}")
    print("4. Top 10 conflict fields:")
    if inspection_df.empty:
        print("   (none)")
    else:
        for fname, n in inspection_df["field"].value_counts().head(10).items():
            print(f"   - {fname}: {int(n)}")
    print("5. Compact conflict inspection (test identities):")
    for tid in TEST_IDS:
        sub_i = inspection_df[inspection_df["id_code"] == tid]
        if sub_i.empty:
            print(f"   [{tid}] no inspection rows")
            continue
        by_g = sub_i.groupby("field_group").size().to_dict()
        print(
            f"   [{tid}] rows={len(sub_i)}, "
            f"by_group={{{', '.join(f'{k}:{by_g[k]}' for k in sorted(by_g, key=lambda x: (-by_g[x], x)))}}}"
        )

    print(f"\nWrote {REPORT_PATH} ({len(report_df)} rows)")
    print(f"Wrote {REVIEW_PATH} ({len(review_df)} rows)")
    print(f"Wrote {CONFLICT_INSPECTION_PATH} ({len(inspection_df)} rows)")


if __name__ == "__main__":
    main()
