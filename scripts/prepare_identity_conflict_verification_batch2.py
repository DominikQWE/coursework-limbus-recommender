"""Step 592 — read-only packet for the unresolved Identity number conflicts.

Run from LimbusDiploma/main:
    python scripts/prepare_identity_conflict_verification_batch2.py

No network requests, CSV modification, status updates or seed merges.
Any URL printed is a locator, NOT independent confirmation of a value.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / "data" / "interim" / "identity_conflict_evidence"
PENDING = "pending_independent_review"


def main() -> int:
    print("=== STEP 592: IDENTITY INDEPENDENT-REVIEW BATCH 2 ===")
    print("MODE: READ ONLY; NETWORK: none; FILES CREATED/MODIFIED: none")
    files = sorted(
        REGISTRY_DIR.glob("identity_conflict_evidence_*.csv"),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
    )
    if not files:
        print("ERROR: evidence register not found")
        return 2
    source = files[-1]
    with source.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.DictReader(fh)
        required = {
            "source_slug", "source_url", "skill_slot", "field", "seed_value",
            "candidate_value", "independent_field_status", "source_skill_name",
            "prior_conflict_review_status", "target_level_65_verified",
            "full_identity_uptie_iv_verified",
        }
        if not reader.fieldnames or not required.issubset(reader.fieldnames):
            print("ERROR: evidence registry has unexpected columns")
            return 2
        rows = list(reader)
    keys = [(r["source_slug"], r["skill_slot"], r["field"]) for r in rows]
    if len(rows) != 22 or len(set(keys)) != len(rows):
        print("ERROR: conflict count or uniqueness check failed")
        return 2
    counts = Counter(r["independent_field_status"] for r in rows)
    pending = [r for r in rows if r["independent_field_status"] == PENDING]
    print("SOURCE:", source)
    print("TOTAL CONFLICTS:", len(rows))
    print("STATUSES:", dict(sorted(counts.items())))
    print("PENDING FIELDS:", len(pending))
    if len(pending) != 14:
        print("WARNING: pending count differs from expected 14; review registry version")
    groups = defaultdict(list)
    for row in pending:
        groups[row["source_slug"]].append(row)

    # Prioritize zero-valued coin counts and multi-field conflicts for source checks.
    def group_priority(item):
        slug, entries = item
        zero_count = sum(r["field"] == "coin_count" and r["seed_value"].strip() == "0" for r in entries)
        return (-zero_count, -len(entries), slug)

    for slug, entries in sorted(groups.items(), key=group_priority):
        print(f"\n=== {slug} ({len(entries)} conflict field(s)) ===")
        source_urls = sorted(set(r["source_url"].strip() for r in entries if r["source_url"].strip()))
        for url in source_urls:
            print("SOURCE PAGE (NOT INDEPENDENT PROOF):", url)
        for row in sorted(entries, key=lambda r: (int(r["skill_slot"]), r["field"])):
            notes = []
            if row["field"] == "coin_count" and row["seed_value"].strip() == "0":
                notes.append("ZERO_IN_OLD_SEED")
            if row["prior_conflict_review_status"]:
                notes.append("prior=" + row["prior_conflict_review_status"])
            print(
                f"  S{row['skill_slot']} {row['field']}: "
                f"seed={row['seed_value']} | candidate={row['candidate_value']} "
                f"| skill={row['source_skill_name']!r}"
                + (" | " + "; ".join(notes) if notes else "")
            )
    print("\n=== REVIEW GUARDRAILS ===")
    print("A coin-count or Coin Power match on a wiki is NOT level-65 verification.")
    print("Check Uptie IV skill table rather than earlier uptie changes or skill variants.")
    print("Record a source URL and precise skill/tier evidence before status updates.")
    print("No seed merge, no automatic winner, no target-standard certification.")
    print("PENDING IDENTITIES:", len(groups))
    print("PENDING CONFLICT FIELDS:", len(pending))
    print("ERRORS: 0")
    print("FINAL: REMAINING-CONFLICT REVIEW PACKET READY; EVIDENCE PENDING")
    return 0


if __name__ == "__main__":
    sys.exit(main())
