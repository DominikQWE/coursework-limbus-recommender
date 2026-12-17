"""
MVP 0.6.12.2 — remaining queue issues + passive tag proposals (reports only; seed read-only).

Run from project root:

    python scripts/report_mvp_0_6_12_2_remaining_passive.py
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"
SEED_PATH = INTERIM / "identities_seed.csv"
QUEUE_FIELDS = INTERIM / "identity_review_queue_fields.csv"
AUDIT_SUMMARY = INTERIM / "identity_effects_audit_summary.csv"
OUT_REMAINING = INTERIM / "identity_review_remaining_issues_next_5.csv"
OUT_PASSIVE = INTERIM / "identity_review_passive_proposal_next_5.csv"
OUT_PASSIVE_SUM = INTERIM / "identity_review_passive_proposal_summary_next_5.csv"

TARGET_IDS = [
    "t_corp_class_3_vdcu_staff_outis",
    "lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote",
    "r_corp_4th_pack_reindeer_hong_lu",
    "w_corp_l3_cleanup_captain_outis",
    "the_one_who_shall_grip_sinclair",
]

REMAINING_COLS = [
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


def merge_passive_tags(existing: str, additions: list[str]) -> str:
    parts: list[str] = []
    seen: set[str] = set()
    ex = str(existing).strip()
    if ex.upper() in {"UNKNOWN_FROM_SOURCE", ""}:
        ex = ""
    for segment in re.split(r"[;,]", ex):
        t = segment.strip().lower().replace(" ", "_")
        if t and t not in seen:
            seen.add(t)
            parts.append(t)
    for a in additions:
        t = str(a).strip().lower().replace(" ", "_")
        if t and t not in seen:
            seen.add(t)
            parts.append(t)
    return ";".join(parts)


def main() -> int:
    sha_a = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()
    seed = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    assert len(seed) == 175

    sha_b = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()
    if sha_a != sha_b:
        print("ERROR: seed SHA changed during read", file=sys.stderr)
        return 1

    q = pd.read_csv(QUEUE_FIELDS, dtype=str).fillna("")
    rem = q[q["id_code"].isin(TARGET_IDS)].copy()
    missing_cols = [c for c in REMAINING_COLS if c not in rem.columns]
    if missing_cols:
        print("ERROR: queue fields missing columns", missing_cols, file=sys.stderr)
        return 1
    rem[REMAINING_COLS].to_csv(OUT_REMAINING, index=False, encoding="utf-8")

    summ = pd.read_csv(AUDIT_SUMMARY, dtype=str).fillna("")
    summ_idx = summ.set_index("id_code")

    passive_specs: list[dict[str, str]] = [
        {
            "id_code": "t_corp_class_3_vdcu_staff_outis",
            "proposed_added_tags": "hp_heal;final_power;borrowed_time;damage_bonus",
            "passive_evidence_summary": (
                "Combat Passive Golden Time - Microcavity: Turn End heal 80% max HP when HP 10–20%, recover from Stagger; "
                "if Borrowed Time, Skills gain Final Power +1. Support Expeditious Execution: fastest ally +10% dmg vs Staggered."
            ),
            "confidence": "high",
            "apply_recommendation": "apply_after_manual_review",
            "notes": (
                "Wiki.gg passive blocks parsed cleanly; confirm stagger_recovery vocabulary vs hp_heal-only tagging."
            ),
        },
        {
            "id_code": "lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote",
            "proposed_added_tags": "",
            "passive_evidence_summary": (
                "Combat passive combines Love/Hate accumulation, Hysteria / SP-threshold identity swaps, Magical Arcana; "
                "support passive references Charge Count heals — too long for reliable passive_tags without importer rules."
            ),
            "confidence": "low",
            "apply_recommendation": "improve_importer_first",
            "notes": "Extend importer or manual multi-line passive capture before seed patch.",
        },
        {
            "id_code": "r_corp_4th_pack_reindeer_hong_lu",
            "proposed_added_tags": "charge;sinking;damage_bonus",
            "passive_evidence_summary": (
                "Brainwave Charge-focusing Antlers: Gain Charge on cumulative Charge Count consumed; at 2+ Charge extra "
                "Sinking on basics and percent damage. Support Charged Pulverization: ally with most Charge final Coin +15%."
            ),
            "confidence": "high",
            "apply_recommendation": "apply_after_manual_review",
            "notes": "Support passive ally clause; optional future tag for ally-final-coin damage.",
        },
        {
            "id_code": "w_corp_l3_cleanup_captain_outis",
            "proposed_added_tags": "charge;clash_power;damage_bonus",
            "passive_evidence_summary": (
                "Overcharge / Cleanup Order: Gain Charge when consuming cumulative Charge Count; Turn End Clash Power Up "
                "to W Corp allies by deployment. Support Refraction: ally with most Charge Count deals +10% if skill ate 7+ Charge."
            ),
            "confidence": "medium",
            "apply_recommendation": "apply_after_manual_review",
            "notes": "clash_power proxies Clash Power Up buff; Refraction is ally-conditional damage_bonus.",
        },
        {
            "id_code": "the_one_who_shall_grip_sinclair",
            "proposed_added_tags": "fanatic;damage_bonus",
            "passive_evidence_summary": (
                "Mad Flame: 50% reduced SP heal from clash win / kill; if ≥5 units incl. self are N Corp. Fanatics, +10% damage. "
                "Cornering support: least-SP ally +10% Blunt (extra if SP<0)."
            ),
            "confidence": "medium",
            "apply_recommendation": "apply_after_manual_review",
            "notes": (
                "SP heal penalty and ally blunt amp lack canonical tags in seed vocabulary; describe in source_note when patching."
            ),
        },
    ]

    passive_rows = []
    for spec in passive_specs:
        ic = spec["id_code"]
        srow = seed.loc[seed["id_code"] == ic].iloc[0]
        adds = [x for x in spec["proposed_added_tags"].split(";") if x.strip()]
        cur_pt = str(srow["passive_tags"])
        proposed_full = merge_passive_tags(cur_pt, adds) if adds else cur_pt

        passive_rows.append(
            {
                "id_code": ic,
                "display_name": srow["display_name"],
                "sinner": srow["sinner"],
                "archetype": srow["archetype"],
                "current_passive_tags": cur_pt,
                "proposed_passive_tags": proposed_full,
                "proposed_added_tags": spec["proposed_added_tags"],
                "passive_evidence_summary": spec["passive_evidence_summary"],
                "evidence_source_url": str(srow["source_url"]),
                "confidence": spec["confidence"],
                "apply_recommendation": spec["apply_recommendation"],
                "notes": spec["notes"],
            }
        )

    pdf = pd.DataFrame(passive_rows)
    passive_cols = [
        "id_code",
        "display_name",
        "sinner",
        "archetype",
        "current_passive_tags",
        "proposed_passive_tags",
        "proposed_added_tags",
        "passive_evidence_summary",
        "evidence_source_url",
        "confidence",
        "apply_recommendation",
        "notes",
    ]
    pdf[passive_cols].to_csv(OUT_PASSIVE, index=False, encoding="utf-8")

    summary_rows = []
    passive_issues = rem[rem["field"] == "passive_tags"]
    for spec in passive_specs:
        ic = spec["id_code"]
        srow = seed.loc[seed["id_code"] == ic].iloc[0]
        hi = int(float(summ_idx.loc[ic, "high_issues"])) if ic in summ_idx.index else -1
        pic = int((passive_issues["id_code"] == ic).sum())
        adds = spec["proposed_added_tags"]
        n_add = len([x for x in adds.split(";") if x.strip()]) if adds else 0
        if spec["apply_recommendation"] == "improve_importer_first":
            blocker = "passive_text_too_complex_for_tag_lexicon"
            next_act = "Extend importer + structured passive fields or manual tagging session."
        elif pic > 0 and n_add == 0:
            blocker = "no_safe_automatic_passive_tags"
            next_act = "Importer improvements before seed patch."
        else:
            blocker = "passive_tags_placeholder_UNKNOWN_FROM_SOURCE"
            next_act = "Human review proposed tags vs wiki; then optional MVP follow-up patch."

        summary_rows.append(
            {
                "id_code": ic,
                "display_name": srow["display_name"],
                "current_high_issues": hi,
                "passive_issue_count": pic,
                "proposed_added_tags_count": n_add,
                "confidence": spec["confidence"],
                "apply_recommendation": spec["apply_recommendation"],
                "main_blocker": blocker,
                "recommended_next_action": next_act,
            }
        )

    pd.DataFrame(summary_rows).to_csv(OUT_PASSIVE_SUM, index=False, encoding="utf-8")

    sha_end = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()

    # Ukrainian console report
    print("=== MVP 0.6.12.2 (звіти; seed не змінювався) ===")
    print(f"SHA256 identities_seed.csv (до/після): однаковий = {sha_a == sha_end}")
    print(f"Префікс SHA: {sha_a[:32]}...")
    print(f"Рядків у seed: {len(seed)}")
    print()
    print("Залишкові записи черги (поля) для 5 id_code:", len(rem))
    print(rem.groupby("severity").size().to_string())
    print("Пасивні рядки (field=passive_tags):", len(passive_issues))
    print()
    print("Файли:")
    print(" ", OUT_REMAINING)
    print(" ", OUT_PASSIVE)
    print(" ", OUT_PASSIVE_SUM)
    print()
    print("Пасивні пропозиції — confidence:")
    print(pdf["confidence"].value_counts().to_string())
    print("Пасивні пропозиції — apply_recommendation:")
    print(pdf["apply_recommendation"].value_counts().to_string())
    print()
    print("Пер-id коротко:")
    for _, r in pdf.iterrows():
        print(
            f"  {r['id_code']}: added_tags={r['proposed_added_tags']!r} | "
            f"{r['confidence']} | {r['apply_recommendation']}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
