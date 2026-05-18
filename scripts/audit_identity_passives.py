"""
MVP 0.6.16 — Passive tag proposals, unique mechanics report, and audit summary.

Run from project root (after extraction):

    python scripts/extract_identity_passives_from_sources.py
    python scripts/audit_identity_passives.py

Reads (does not modify seed):
    data/interim/identities_seed.csv
    data/interim/identity_passives_extracted.csv
    data/interim/effect_tag_taxonomy.csv
    data/interim/effect_tag_taxonomy_auto.csv

Writes:
    data/interim/identity_passive_tag_proposals.csv
    data/interim/identity_passive_unique_mechanics.csv
    data/interim/identity_passives_audit_summary.csv
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
EXTRACTED_PATH = PROJECT_ROOT / "data" / "interim" / "identity_passives_extracted.csv"
PROPOSALS_PATH = PROJECT_ROOT / "data" / "interim" / "identity_passive_tag_proposals.csv"
UNIQUE_PATH = PROJECT_ROOT / "data" / "interim" / "identity_passive_unique_mechanics.csv"
SUMMARY_PATH = PROJECT_ROOT / "data" / "interim" / "identity_passives_audit_summary.csv"

UNKNOWN_MARKERS = frozenset(
    {
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)

SCOPE_TAGS = frozenset({"active_combat_only", "support_slot_only"})

PROPOSAL_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "current_passive_tags",
    "proposed_passive_tags",
    "proposed_added_tags",
    "combat_passive_summary",
    "support_passive_summary",
    "detected_unique_mechanics",
    "detected_team_synergy_tags",
    "confidence",
    "apply_recommendation",
    "reason",
    "source_url",
]

UNIQUE_COLUMNS = [
    "mechanic_tag",
    "display_name_or_alias",
    "id_code",
    "identity_name",
    "sinner",
    "passive_or_support",
    "evidence_text",
    "source_url",
    "taxonomy_category",
    "taxonomy_scope",
    "confidence",
    "notes",
]

_EXTRACT_MOD: Any = None
_AUDIT_MOD: Any = None


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_extract_mod() -> Any:
    global _EXTRACT_MOD
    if _EXTRACT_MOD is None:
        _EXTRACT_MOD = _load_module(
            "_lc_passive_extract",
            PROJECT_ROOT / "scripts" / "extract_identity_passives_from_sources.py",
        )
    return _EXTRACT_MOD


def get_audit_mod() -> Any:
    global _AUDIT_MOD
    if _AUDIT_MOD is None:
        _AUDIT_MOD = _load_module(
            "_lc_passive_audit_fx",
            PROJECT_ROOT / "scripts" / "audit_identity_effects.py",
        )
    return _AUDIT_MOD


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def parse_tag_list(tag_str: str) -> list[str]:
    out: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[;,]", str(tag_str)):
        t = part.strip().lower().replace(" ", "_")
        if not t or t.upper() in UNKNOWN_MARKERS:
            continue
        if t not in seen:
            seen.add(t)
            out.append(t)
    return out


def merge_passive_tags(current: str, additions: list[str]) -> tuple[str, list[str]]:
    """Return (proposed_full, added_only). Never removes existing tags."""
    cur_parts = parse_tag_list(current)
    cur_set = set(cur_parts)
    is_unknown = not cur_parts or cell_str(current).upper() in UNKNOWN_MARKERS

    added: list[str] = []
    for a in additions:
        t = cell_str(a).lower().replace(" ", "_")
        if not t or t in cur_set or t in added:
            continue
        added.append(t)

    if is_unknown:
        proposed_parts = added.copy()
    else:
        proposed_parts = cur_parts + added
    return ";".join(proposed_parts), added


def passive_corpus(row: pd.Series) -> str:
    parts = [
        cell_str(row.get("combat_passive_effect_text")),
        cell_str(row.get("support_passive_effect_text")),
        cell_str(row.get("combat_passive_names")),
        cell_str(row.get("support_passive_name")),
    ]
    return "\n".join(p for p in parts if p)


def love_hate_context(text: str) -> bool:
    tl = text.lower()
    return any(
        m in tl
        for m in (
            "love/hate",
            "love-hate",
            "love and hate",
            "hysteria",
            "magical arcana",
        )
    )


def detect_passive_tags_from_text(
    text: str,
    scopes: tuple[str, str],
    team_synergy: list[str],
    taxonomy_df: pd.DataFrame,
) -> list[str]:
    audit = get_audit_mod()
    extract = get_extract_mod()
    audit.bootstrap_taxonomy_audit_state(taxonomy_df)

    tags = audit.collect_expected_tags_from_text(text or "")
    tags = audit.filter_expected_tags_for_unique_mechanic_charge_false_positives(text or "", tags)

    if love_hate_context(text):
        tags.discard("charge")
        tags.discard("charge_count")

    for tag in team_synergy:
        tags.add(tag)

    combat_scope, support_scope = scopes
    if combat_scope == "active_combat_only":
        tags.add("active_combat_only")
    if support_scope == "support_slot_only":
        tags.add("support_slot_only")

    # Drop skill-only modifiers that are weak as passive_tags unless strongly present
    weak_passive_mods = frozenset(
        {"coin_power", "clash_power", "base_power", "final_power", "attack_weight", "speed"}
    )
    if text:
        tl = text.lower()
        drop_weak = {
            t
            for t in weak_passive_mods
            if t in tags and t.replace("_", " ") not in tl and t not in tl
        }
        tags -= drop_weak

    return sorted(tags, key=str.casefold)


def passive_tags_weak_or_incomplete(current: str, detected: list[str]) -> bool:
    cur = parse_tag_list(current)
    if not cur or cell_str(current).upper() in UNKNOWN_MARKERS:
        return True
    det_set = set(detected)
    if not det_set:
        return False
    cur_set = set(cur)
    if det_set - cur_set:
        return True
    if len(cur_set) <= 1 and len(det_set) >= 2:
        return True
    if "active_combat_only" in det_set and "active_combat_only" not in cur_set:
        return True
    if "support_slot_only" in det_set and "support_slot_only" not in cur_set:
        return True
    return False


def choose_confidence(ex_row: pd.Series, added: list[str], text: str) -> str:
    ext_conf = cell_str(ex_row.get("extraction_confidence")).lower()
    if not text.strip() or not added:
        return "low"
    if love_hate_context(text) or len(text) > 1200:
        return "medium" if ext_conf == "high" else "low"
    if ext_conf == "high" and len(added) >= 1:
        return "high"
    if ext_conf in {"high", "medium"}:
        return "medium"
    return "low"


def choose_apply_recommendation(
    confidence: str,
    added: list[str],
    text: str,
    ext_conf: str,
) -> str:
    if not added:
        return "do_not_apply_yet"
    if not text.strip():
        return "improve_passive_parser_first"
    if love_hate_context(text) and len(added) > 3:
        return "improve_passive_parser_first"
    if confidence == "low" or ext_conf == "low":
        return "improve_passive_parser_first"
    if confidence == "high" and len(added) <= 4 and not love_hate_context(text):
        safe_tags = all(
            t in SCOPE_TAGS
            or not t.endswith("_conditional")
            for t in added
        )
        if safe_tags:
            return "apply_safe"
    if confidence in {"high", "medium"}:
        return "apply_after_manual_review"
    return "do_not_apply_yet"


def build_combat_summary(row: pd.Series) -> str:
    names = cell_str(row.get("combat_passive_names"))
    effects = cell_str(row.get("combat_passive_effect_text"))
    req = cell_str(row.get("combat_passive_requirements"))
    bits = []
    if names:
        bits.append(names)
    if req:
        bits.append(f"req: {req}")
    if effects:
        bits.append(effects[:400])
    return " | ".join(bits)[:500]


def build_support_summary(row: pd.Series) -> str:
    name = cell_str(row.get("support_passive_name"))
    req = cell_str(row.get("support_passive_requirement"))
    effects = cell_str(row.get("support_passive_effect_text"))
    bits = []
    if name:
        bits.append(name)
    if req:
        bits.append(f"req: {req}")
    if effects:
        bits.append(effects[:400])
    return " | ".join(bits)[:500]


def taxonomy_meta(taxonomy_df: pd.DataFrame, tag: str) -> tuple[str, str, str]:
    m = taxonomy_df[taxonomy_df["tag"].astype(str).str.strip().str.lower() == tag]
    if len(m) == 0:
        return tag, "unknown", "combat"
    r = m.iloc[0]
    dn = cell_str(r.get("display_name")) or tag
    return dn, cell_str(r.get("category")) or "unknown", cell_str(r.get("scope")) or "combat"


def build_unique_mechanics_rows(
    extracted_df: pd.DataFrame,
    seed_df: pd.DataFrame,
    taxonomy_df: pd.DataFrame,
) -> pd.DataFrame:
    audit = get_audit_mod()
    ums = audit.build_unique_mechanic_set(taxonomy_df)
    rows: list[dict[str, str]] = []

    seed_by_id = seed_df.set_index("id_code", drop=False)

    for _, ex in extracted_df.iterrows():
        id_code = cell_str(ex.get("id_code"))
        identity_name = cell_str(ex.get("display_name"))
        sinner = cell_str(ex.get("sinner"))
        source_url = cell_str(ex.get("source_url"))
        ext_conf = cell_str(ex.get("extraction_confidence"))

        segments: list[tuple[str, str, str]] = []
        combat_txt = cell_str(ex.get("combat_passive_effect_text"))
        support_txt = cell_str(ex.get("support_passive_effect_text"))
        if combat_txt:
            segments.append(("combat", combat_txt, cell_str(ex.get("combat_passive_names"))))
        if support_txt:
            segments.append(("support", support_txt, cell_str(ex.get("support_passive_name"))))

        mech_csv = cell_str(ex.get("extracted_unique_mechanics"))
        mechanics = parse_tag_list(mech_csv) if mech_csv else []

        for mechanic_tag in mechanics:
            if mechanic_tag not in ums and mechanic_tag not in {
                t for _, t in get_extract_mod()._UNIQUE_MECHANIC_EXTRA_PHRASES
            }:
                continue
            dn, cat, scope = taxonomy_meta(taxonomy_df, mechanic_tag)
            for passive_or_support, evidence, _label in segments:
                if mechanic_tag not in detect_passive_tags_from_text(
                    evidence,
                    (
                        cell_str(ex.get("passive_scope_detected")),
                        cell_str(ex.get("support_scope_detected")),
                    ),
                    [],
                    taxonomy_df,
                ):
                    continue
                rows.append(
                    {
                        "mechanic_tag": mechanic_tag,
                        "display_name_or_alias": dn,
                        "id_code": id_code,
                        "identity_name": identity_name,
                        "sinner": sinner,
                        "passive_or_support": passive_or_support,
                        "evidence_text": evidence[:600],
                        "source_url": source_url,
                        "taxonomy_category": cat,
                        "taxonomy_scope": scope,
                        "confidence": ext_conf or "low",
                        "notes": "",
                    }
                )
                break
            else:
                rows.append(
                    {
                        "mechanic_tag": mechanic_tag,
                        "display_name_or_alias": dn,
                        "id_code": id_code,
                        "identity_name": identity_name,
                        "sinner": sinner,
                        "passive_or_support": "combat_or_support",
                        "evidence_text": passive_corpus(ex)[:600],
                        "source_url": source_url,
                        "taxonomy_category": cat,
                        "taxonomy_scope": scope,
                        "confidence": ext_conf or "low",
                        "notes": "mechanic_from_combined_corpus",
                    }
                )

    if not rows:
        return pd.DataFrame(columns=UNIQUE_COLUMNS)
    return pd.DataFrame(rows, columns=UNIQUE_COLUMNS)


def build_proposals(
    seed_df: pd.DataFrame,
    extracted_df: pd.DataFrame,
    taxonomy_df: pd.DataFrame,
) -> pd.DataFrame:
    ex_by_id = extracted_df.set_index("id_code", drop=False)
    proposal_rows: list[dict[str, str]] = []

    for _, srow in seed_df.iterrows():
        id_code = cell_str(srow.get("id_code"))
        if id_code not in ex_by_id.index:
            continue
        ex = ex_by_id.loc[id_code]
        if isinstance(ex, pd.DataFrame):
            ex = ex.iloc[0]

        current = cell_str(srow.get("passive_tags"))
        text = passive_corpus(ex)
        team_tags = parse_tag_list(cell_str(ex.get("extracted_team_synergy_tags")))
        scopes = (
            cell_str(ex.get("passive_scope_detected")),
            cell_str(ex.get("support_scope_detected")),
        )
        detected = detect_passive_tags_from_text(text, scopes, team_tags, taxonomy_df)

        if not passive_tags_weak_or_incomplete(current, detected):
            continue

        proposed_full, added = merge_passive_tags(current, detected)
        if not added and cell_str(current).upper() not in UNKNOWN_MARKERS:
            continue

        confidence = choose_confidence(ex, added, text)
        apply_rec = choose_apply_recommendation(
            confidence,
            added,
            text,
            cell_str(ex.get("extraction_confidence")).lower(),
        )

        if cell_str(current).upper() in UNKNOWN_MARKERS and proposed_full:
            reason = "passive_tags placeholder UNKNOWN_FROM_SOURCE; replacement proposed from extracted passive text"
        elif added:
            reason = f"append {len(added)} passive tag(s) from taxonomy-aware passive parser"
        else:
            reason = "passive tags incomplete vs extracted passive text"

        proposal_rows.append(
            {
                "id_code": id_code,
                "display_name": cell_str(srow.get("display_name")),
                "sinner": cell_str(srow.get("sinner")),
                "archetype": cell_str(srow.get("archetype")),
                "is_verified": cell_str(srow.get("is_verified")),
                "current_passive_tags": current,
                "proposed_passive_tags": proposed_full,
                "proposed_added_tags": ";".join(added),
                "combat_passive_summary": build_combat_summary(ex),
                "support_passive_summary": build_support_summary(ex),
                "detected_unique_mechanics": cell_str(ex.get("extracted_unique_mechanics")),
                "detected_team_synergy_tags": ";".join(team_tags),
                "confidence": confidence,
                "apply_recommendation": apply_rec,
                "reason": reason,
                "source_url": cell_str(srow.get("source_url")),
            }
        )

    if not proposal_rows:
        return pd.DataFrame(columns=PROPOSAL_COLUMNS)
    return pd.DataFrame(proposal_rows, columns=PROPOSAL_COLUMNS)


def build_summary_metrics(
    seed_df: pd.DataFrame,
    extracted_df: pd.DataFrame,
    proposals_df: pd.DataFrame,
    unique_df: pd.DataFrame,
) -> pd.DataFrame:
    unknown_count = int(seed_df["passive_tags"].astype(str).str.upper().eq("UNKNOWN_FROM_SOURCE").sum())
    combat_nonempty = extracted_df["combat_passive_effect_text"].astype(str).str.strip() != ""
    support_nonempty = extracted_df["support_passive_effect_text"].astype(str).str.strip() != ""
    extracted_text = int((combat_nonempty | support_nonempty).sum())
    support_extracted = int(support_nonempty.sum())

    conf_counts = proposals_df["confidence"].value_counts().to_dict() if len(proposals_df) else {}
    apply_counts = (
        proposals_df["apply_recommendation"].value_counts().to_dict() if len(proposals_df) else {}
    )

    mech_counter: Counter[str] = Counter()
    if len(unique_df):
        mech_counter = Counter(unique_df["mechanic_tag"].astype(str).tolist())

    sinner_unk: Counter[str] = Counter()
    unk_mask = seed_df["passive_tags"].astype(str).str.upper().eq("UNKNOWN_FROM_SOURCE")
    for sinner, n in seed_df.loc[unk_mask, "sinner"].value_counts().items():
        sinner_unk[str(sinner)] = int(n)

    top_mech = ", ".join(f"{t}({c})" for t, c in mech_counter.most_common(12))
    top_sinner = ", ".join(f"{s}({c})" for s, c in sinner_unk.most_common(10))

    rows = [
        ("total_identities", str(len(seed_df))),
        ("passive_tags_unknown_count", str(unknown_count)),
        ("passive_text_extracted_count", str(extracted_text)),
        ("support_passive_extracted_count", str(support_extracted)),
        ("high_confidence_proposals", str(conf_counts.get("high", 0))),
        ("medium_confidence_proposals", str(conf_counts.get("medium", 0))),
        ("low_confidence_proposals", str(conf_counts.get("low", 0))),
        ("apply_safe_count", str(apply_counts.get("apply_safe", 0))),
        ("apply_after_manual_review_count", str(apply_counts.get("apply_after_manual_review", 0))),
        ("improve_passive_parser_first_count", str(apply_counts.get("improve_passive_parser_first", 0))),
        ("do_not_apply_yet_count", str(apply_counts.get("do_not_apply_yet", 0))),
        ("unique_mechanics_detected_count", str(len(unique_df))),
        ("top_unique_mechanics", top_mech or "none"),
        ("top_sinners_with_unknown_passives", top_sinner or "none"),
    ]
    return pd.DataFrame(rows, columns=["metric", "value"])


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def verified_distribution(df: pd.DataFrame) -> dict[str, int]:
    return {str(k): int(v) for k, v in df["is_verified"].value_counts().items()}


def print_ukrainian_report(
    proposals_df: pd.DataFrame,
    unique_df: pd.DataFrame,
    summary_df: pd.DataFrame,
    sha_before: str,
    sha_after: str,
    seed_df: pd.DataFrame,
) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    print("=== MVP 0.6.16 — аудит пасивних тегів ===")
    print("Створено/оновлено:")
    print(f"  - {PROPOSALS_PATH}")
    print(f"  - {UNIQUE_PATH}")
    print(f"  - {SUMMARY_PATH}")
    print(f"SHA256 identities_seed.csv без змін: {'так' if sha_before == sha_after else 'НІ'}")
    print(f"  до:   {sha_before}")
    print(f"  після: {sha_after}")

    def metric(name: str) -> str:
        m = summary_df.loc[summary_df["metric"] == name, "value"]
        return str(m.iloc[0]) if len(m) else "0"

    print(f"passive_tags UNKNOWN_FROM_SOURCE: {metric('passive_tags_unknown_count')}")
    print(f"Ідентичностей з витягнутим текстом пасива: {metric('passive_text_extracted_count')}")
    print(f"Рядків пропозицій passive_tags: {len(proposals_df)}")

    print("\nПропозиції за confidence:")
    for level in ("high", "medium", "low"):
        print(f"  {level}: {metric(f'{level}_confidence_proposals')}")

    print("\nПропозиції за apply_recommendation:")
    for key in (
        "apply_safe",
        "apply_after_manual_review",
        "improve_passive_parser_first",
        "do_not_apply_yet",
    ):
        print(f"  {key}: {metric(f'{key}_count')}")

    print(f"\nУнікальних механік (рядків звіту): {metric('unique_mechanics_detected_count')}")
    print(f"Топ унікальних механік: {metric('top_unique_mechanics')}")

    print("\nТоп-20 ідентичностей для passive review:")
    if len(proposals_df):
        review = proposals_df.copy()
        rank_map = {"high": 0, "medium": 1, "low": 2}
        review["_rank"] = review["confidence"].map(rank_map).fillna(3)
        review["_added_n"] = review["proposed_added_tags"].apply(
            lambda x: len(parse_tag_list(str(x)))
        )
        review = review.sort_values(["_rank", "_added_n"], ascending=[True, False])
        for _, r in review.head(20).iterrows():
            print(
                f"  - {r['id_code']}: +{r['proposed_added_tags'][:60]} "
                f"({r['confidence']}, {r['apply_recommendation']})"
            )
    else:
        print("  (немає рядків пропозицій)")

    print("\nРекомендований наступний крок:")
    safe_n = int(metric("apply_safe_count"))
    review_n = int(metric("apply_after_manual_review_count"))
    improve_n = int(metric("improve_passive_parser_first_count"))
    if safe_n > 0:
        print(
            f"  1) Ручний перегляд {safe_n} пропозицій з apply_safe; "
            f"2) потім apply_after_manual_review ({review_n} рядків); "
            f"3) покращити парсер для {improve_n} складних ідентичностей."
        )
    elif review_n > 0:
        print(
            f"  Переглянути {review_n} пропозицій (apply_after_manual_review) проти wiki/source_note; "
            f"не патчити seed автоматично."
        )
    else:
        print(
            "  Покращити extract_identity_passives_from_sources (wiki заголовки / source_note) "
            "перед будь-яким патчем passive_tags у seed."
        )


def main() -> int:
    if not SEED_PATH.is_file():
        print(f"Missing {SEED_PATH}", file=sys.stderr)
        return 1
    if not EXTRACTED_PATH.is_file():
        print(
            f"Missing {EXTRACTED_PATH} — run: python scripts/extract_identity_passives_from_sources.py",
            file=sys.stderr,
        )
        return 1

    sha_before = seed_sha256()
    seed_df = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    verified_before = verified_distribution(seed_df)

    if len(seed_df) != 175:
        print(f"WARNING: expected 175 rows, got {len(seed_df)}", file=sys.stderr)

    extracted_df = pd.read_csv(EXTRACTED_PATH, dtype=str).fillna("")
    taxonomy_df = get_audit_mod().load_effect_tag_taxonomy()

    proposals_df = build_proposals(seed_df, extracted_df, taxonomy_df)
    unique_df = build_unique_mechanics_rows(extracted_df, seed_df, taxonomy_df)
    summary_df = build_summary_metrics(seed_df, extracted_df, proposals_df, unique_df)

    PROPOSALS_PATH.parent.mkdir(parents=True, exist_ok=True)
    proposals_df.to_csv(PROPOSALS_PATH, index=False, encoding="utf-8")
    unique_df.to_csv(UNIQUE_PATH, index=False, encoding="utf-8")
    summary_df.to_csv(SUMMARY_PATH, index=False, encoding="utf-8")

    sha_after = seed_sha256()
    verified_after = verified_distribution(seed_df)

    print_ukrainian_report(proposals_df, unique_df, summary_df, sha_before, sha_after, seed_df)

    ok = sha_before == sha_after and verified_before == verified_after
    if not ok:
        print("ERROR: seed integrity check failed", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
