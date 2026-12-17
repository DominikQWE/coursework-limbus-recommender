"""
MVP 0.6.12.1 — apply high-confidence apply_safe patch proposals (next-5 batch only).

Run from project root:

    python scripts/apply_review_patch_mvp_0_6_12_1.py
"""

from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"
SEED_PATH = INTERIM / "identities_seed.csv"
TEMPLATE_PATH = INTERIM / "identities_seed_template.csv"
PROPOSAL_PATH = INTERIM / "identity_review_patch_proposal_next_5.csv"
BACKUPS_DIR = INTERIM / "backups"

TARGET_IDS = frozenset(
    {
        "t_corp_class_3_vdcu_staff_outis",
        "lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote",
        "r_corp_4th_pack_reindeer_hong_lu",
        "w_corp_l3_cleanup_captain_outis",
        "the_one_who_shall_grip_sinclair",
    }
)

TAG_FIELDS = frozenset(
    {
        "passive_tags",
        "status_tags",
        "ego_focus",
        "skill_1_effect_tags",
        "skill_2_effect_tags",
        "skill_3_effect_tags",
        "defense_skill_effect_tags",
    }
)

NOTE_FRAGMENT = (
    "review_patch_mvp_0_6_12_1: applied high-confidence apply_safe effect/passive tag proposals; "
    "is_verified unchanged."
)


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def norm_tag(t: str) -> str:
    return t.strip().lower().replace(" ", "_")


def merge_tags(existing: str, additions: list[str]) -> str:
    parts: list[str] = []
    seen: set[str] = set()
    for segment in re.split(r"[;,]", existing or ""):
        tn = norm_tag(segment)
        if not tn or tn == "unknown_from_source":
            continue
        if tn not in seen:
            seen.add(tn)
            parts.append(tn)
    for a in additions:
        tn = norm_tag(a)
        if tn and tn not in seen:
            seen.add(tn)
            parts.append(tn)
    return ";".join(parts)


def parse_additions(raw: object) -> list[str]:
    if raw is None or (isinstance(raw, float) and pd.isna(raw)):
        return []
    text = str(raw).strip()
    if not text:
        return []
    return [norm_tag(x) for x in text.split(";") if norm_tag(x)]


def append_note(existing: object, fragment: str) -> str:
    base = "" if existing is None or (isinstance(existing, float) and pd.isna(existing)) else str(existing).strip()
    if not base:
        return fragment
    if fragment in base:
        return base
    return f"{base} | {fragment}"


def main() -> int:
    sha_before = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()
    audit_before = len(pd.read_csv(INTERIM / "identity_effects_audit_report.csv"))

    template_cols = list(pd.read_csv(TEMPLATE_PATH, nrows=0).columns)
    orig = pd.read_csv(SEED_PATH, dtype=object)
    if list(orig.columns) != template_cols:
        print("ERROR: seed columns != template", file=sys.stderr)
        return 1
    if len(orig) != 175:
        print(f"ERROR: row count {len(orig)}", file=sys.stderr)
        return 1
    if orig["id_code"].duplicated().any():
        print("ERROR: duplicate id_code in seed", file=sys.stderr)
        return 1

    proposals = pd.read_csv(PROPOSAL_PATH, dtype=object).fillna("")
    n_loaded = len(proposals)

    stats = defaultdict(int)
    stats["empty_proposed"] = 0
    stats["field_missing"] = 0
    stats["id_not_target"] = 0
    stats["applied"] = 0

    conf_l = proposals["confidence"].astype(str).str.strip().str.lower()
    rec_l = proposals["apply_recommendation"].astype(str).str.strip().str.lower()
    skipped_low_conf = int((conf_l != "high").sum())
    skipped_high_but_not_safe = int(((conf_l == "high") & (rec_l != "apply_safe")).sum())

    mask = (conf_l == "high") & (rec_l == "apply_safe")
    candidates = proposals.loc[mask].copy()
    candidates["_ord"] = range(len(candidates))
    candidates = candidates.sort_values("_ord")

    df = orig.copy()
    changed_fields: dict[str, list[str]] = defaultdict(list)

    for _, pr in candidates.iterrows():
        ic = str(pr["id_code"]).strip()
        field = str(pr["field"]).strip()
        pv = str(pr.get("proposed_value", "")).strip()
        pa = parse_additions(pr.get("proposed_added_tags", ""))

        if ic not in TARGET_IDS:
            stats["id_not_target"] += 1
            continue
        if field not in df.columns:
            stats["field_missing"] += 1
            continue
        if field in TAG_FIELDS:
            if not pa and not pv:
                stats["empty_proposed"] += 1
                continue
            adds = pa if pa else parse_additions(pv)
            if not adds:
                stats["empty_proposed"] += 1
                continue
            idx = df.index[df["id_code"].astype(str) == ic][0]
            cur = "" if df.at[idx, field] is None or str(df.at[idx, field]).strip() == "" else str(df.at[idx, field])
            new_val = merge_tags(cur, adds)
            df.at[idx, field] = new_val
            stats["applied"] += 1
            changed_fields[ic].append(field)
        else:
            if not pv:
                stats["empty_proposed"] += 1
                continue
            idx = df.index[df["id_code"].astype(str) == ic][0]
            df.at[idx, field] = pv
            stats["applied"] += 1
            changed_fields[ic].append(field)

    changed_fields = {k: list(dict.fromkeys(v)) for k, v in changed_fields.items()}
    patched_ids = list(changed_fields.keys())
    for ic in patched_ids:
        idx = df.index[df["id_code"].astype(str) == ic][0]
        df.at[idx, "source_note"] = append_note(df.at[idx, "source_note"], NOTE_FRAGMENT)

    # Validation
    if list(df.columns) != template_cols:
        print("ERROR: columns drift", file=sys.stderr)
        return 1
    if len(df) != 175:
        print("ERROR: row count after patch", file=sys.stderr)
        return 1
    if df["id_code"].duplicated().any():
        print("ERROR: duplicates after patch", file=sys.stderr)
        return 1

    for i in orig.index:
        ic = str(orig.loc[i, "id_code"])
        if str(orig.loc[i, "is_verified"]) != str(df.loc[i, "is_verified"]):
            print(f"ERROR: is_verified changed for {ic}", file=sys.stderr)
            return 1
        if ic not in TARGET_IDS and not orig.loc[i].equals(df.loc[i]):
            print(f"ERROR: non-target row changed {ic}", file=sys.stderr)
            return 1

    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = BACKUPS_DIR / f"identities_seed_before_review_patch_next_5_{utc_stamp()}.csv"
    shutil.copy2(SEED_PATH, backup_path)

    df.to_csv(SEED_PATH, index=False, encoding="utf-8")
    sha_after = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()
    if sha_before == sha_after:
        print("ERROR: seed hash unchanged after write", file=sys.stderr)
        return 1

    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "audit_identity_effects.py")],
        cwd=PROJECT_ROOT,
        check=True,
    )
    subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "scripts" / "build_identity_review_queue.py")],
        cwd=PROJECT_ROOT,
        check=True,
    )

    audit_after = len(pd.read_csv(INTERIM / "identity_effects_audit_report.csv"))

    high_q = pd.read_csv(INTERIM / "identity_review_queue_high.csv", dtype=str)
    still_high = high_q[high_q["id_code"].isin(TARGET_IDS)]["id_code"].tolist()

    print("=== MVP 0.6.12.1 PATCH REPORT (machine-readable) ===")
    print("backup_path", backup_path)
    print("sha_before_prefix", sha_before[:24])
    print("sha_after_prefix", sha_after[:24])
    print("proposals_loaded", n_loaded)
    print("proposals_applied", stats["applied"])
    print("skipped_confidence_not_high", skipped_low_conf)
    print("skipped_high_but_not_apply_safe", skipped_high_but_not_safe)
    print("skipped_empty_proposed", stats["empty_proposed"])
    print("skipped_field_missing", stats["field_missing"])
    print("skipped_id_not_target", stats["id_not_target"])
    print("patched_id_codes", ";".join(patched_ids))
    print("audit_rows_before", audit_before)
    print("audit_rows_after", audit_after)
    print("still_in_high_queue", ";".join(still_high))
    print("changed_fields_json_ready:")
    for ic in TARGET_IDS:
        print(ic, ",".join(dict.fromkeys(changed_fields.get(ic, []))))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
