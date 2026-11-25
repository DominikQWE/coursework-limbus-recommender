"""Step 596: add five field-level cross-source observations to a NEW registry.

This is a provenance-preserving review step, not a full Uptie IV or level-65
verification. No network, seed editing, or previous-registry overwriting.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "data" / "interim" / "identity_conflict_evidence"

# key=(LimbusDeck slug, skill slot, field); item=(candidate number, independent URL, evidence)
EVIDENCE = {
    ("the-lord-of-hongyuan-hong-lu", "2", "coin_count"): (
        "4", "https://limbus-archive.com/db/id/10613",
        "Tarnished Blood's Absolute Cleaver of Ambitions: displayed 3 + 3 x 4 coins; two normal and two unbreakable."
    ),
    ("the-lord-of-hongyuan-hong-lu", "3", "coin_count"): (
        "1", "https://limbus-archive.com/db/id/10613",
        "Answer Me, Heishou Packs: displayed 10 + 12 x 1 coins; skill has variant/conditional interactions."
    ),
    ("the-middle-big-brother-heathcliff", "3", "coin_count"): (
        "1", "https://limbuscompany.wiki.gg/wiki/The_Middle_Big_Brother_Heathcliff",
        "MY HAIR COUPOOOOOOOOOOONS!!!!: one unbreakable coin in the visible skill block; not the alternate S3-2."
    ),
    ("lobotomy-ego-in-the-name-of-love-and-hate-don-quixote", "3", "coin_count"): (
        "3", "https://limbus-archive.com/db/id/10312",
        "Arcana Beats!! / Minor Arcana Slave!!!: three coin effects in displayed main S3; separate reversed S3 variant exists."
    ),
    ("the-prince-of-la-manchaland-meursault", "3", "coin_count"): (
        "4", "https://limbuscompany.wiki.gg/wiki/The_Prince_of_La_Manchaland_Meursault",
        "Let us wear the coagulated mantle of blood.: three normal and one unbreakable coin in the visible skill block."
    ),
}

REQUIRED_COLUMNS = {
    "source_slug", "skill_slot", "field", "candidate_value", "seed_value",
    "independent_field_status", "independent_source_url", "evidence_location",
    "evidence_summary", "evidence_checked_date", "target_level_65_verified",
    "full_identity_uptie_iv_verified", "manual_action",
}


def main() -> int:
    print("=== STEP 596: IDENTITY CONFLICT EVIDENCE BATCH 3 ===")
    print("NETWORK: none; SEED/STAGING/PRIOR REGISTRIES MODIFIED: no")
    candidates = sorted(
        REGISTRY_DIR.glob("identity_conflict_evidence_*.csv"),
        key=lambda path: (path.stat().st_mtime_ns, path.name),
    )
    if not candidates:
        print("ERROR: no existing evidence registry")
        return 2
    source = candidates[-1]
    try:
        with source.open("r", encoding="utf-8-sig", newline="") as fh:
            reader = csv.DictReader(fh)
            fields = reader.fieldnames or []
            rows = list(reader)
    except (OSError, csv.Error) as exc:
        print("ERROR: unable to read registry:", exc)
        return 2

    errors: list[str] = []
    if len(rows) != 22 or not REQUIRED_COLUMNS.issubset(fields):
        errors.append("Expected exactly 22 rows and all required columns")
    seen: set[tuple[str, str, str]] = set()
    updated: set[tuple[str, str, str]] = set()
    for row in rows:
        key = (row.get("source_slug", ""), str(row.get("skill_slot", "")), row.get("field", ""))
        if key in seen:
            errors.append(f"Duplicate key: {key}")
        seen.add(key)
        if key not in EVIDENCE:
            continue
        value, url, detail = EVIDENCE[key]
        if row.get("candidate_value") != value:
            errors.append(f"Candidate mismatch {key}: {row.get('candidate_value')} vs {value}")
            continue
        if row.get("independent_field_status") != "pending_independent_review":
            errors.append(f"Already reviewed/non-pending {key}: {row.get('independent_field_status')}")
            continue
        updated.add(key)
        row["independent_field_status"] = "cross_source_numeric_consistent_standard_unverified"
        row["independent_source_url"] = url
        row["evidence_location"] = detail
        row["evidence_summary"] = (
            "A field-level value from an external public reference matches the LimbusDeck candidate. "
            "Observation recorded from public source snippets/skill listings; independently recheck exact "
            "game version, Uptie IV skill variant and source wording before final certification."
        )
        row["evidence_checked_date"] = "2026-11-21"
        row["target_level_65_verified"] = "false"
        row["full_identity_uptie_iv_verified"] = "false"
        row["manual_action"] = "verify_exact_uptie_iv_variant_and_primary_source_before_seed_merge"

    if updated != set(EVIDENCE):
        errors.append(f"Missing targets: {sorted(set(EVIDENCE) - updated)}")
    if any(row.get("target_level_65_verified") == "true" for row in rows):
        errors.append("Unexpected level 65 certification flag")
    if any(row.get("full_identity_uptie_iv_verified") == "true" for row in rows):
        errors.append("Unexpected full Uptie IV certification flag")
    print("INPUT:", source)
    print("TOTAL CONFLICTS:", len(rows))
    print("BATCH FIELDS UPDATED:", len(updated))
    print("VALIDATION ERRORS:", len(errors))
    for error in errors[:20]:
        print("ERROR:", error)
    if errors:
        print("FINAL: VALIDATION FAILED; NOTHING WRITTEN")
        return 2

    target = REGISTRY_DIR / (
        "identity_conflict_evidence_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".csv"
    )
    try:
        with target.open("x", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
    except OSError as exc:
        print("ERROR: writing new evidence registry failed:", exc)
        return 2
    print("OUTPUT:", target)
    print("=== STATUS COUNTS ===")
    for status, count in sorted(Counter(row["independent_field_status"] for row in rows).items()):
        print(f"{status}: {count}")
    print("TARGET LEVEL 65 VERIFIED:", 0)
    print("FULL UPTIE IV IDENTITIES VERIFIED:", 0)
    print("FINAL: NEW EVIDENCE REGISTRY CREATED; FIELD-LEVEL OBSERVATIONS ONLY; NO SEED MERGE")
    return 0


if __name__ == "__main__":
    sys.exit(main())
