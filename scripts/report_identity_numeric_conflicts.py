"""STEP 586: read-only, provenance-aware report of registered Identity numeric conflicts.

Usage (from project root):
    python scripts/report_identity_numeric_conflicts.py

Optional for isolated test environments:
    python scripts/report_identity_numeric_conflicts.py --project-root PATH

No network, file writes, seed changes, or automatic conflict resolution.
"""
from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

FIELDS = {"base_power", "coin_power", "coin_count", "shown_max"}
REQUIRED = {
    "source_slug", "source_url", "source_html_sha256", "local_id_code",
    "mapping_status", "skill_slot", "source_skill_name", "seed_skill_name",
    "field", "seed_value", "candidate_value", "comparison_status",
    "registered_conflict", "conflict_review_status", "target_standard_verified_by_page",
}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    root = args.project_root.resolve()
    staging = root / "data" / "interim" / "limbusdeck_identity_numeric_staging"
    print("=== STEP 586: IDENTITY NUMERIC CONFLICT TRIAGE (READ ONLY) ===")
    print("PROJECT ROOT:", root)
    print("NETWORK: none; FILES CREATED/MODIFIED: none; SEED MERGE: no")
    if not staging.is_dir():
        print("ERROR: missing staging directory:", staging)
        return 2
    candidates = sorted(staging.glob("identity_numeric_review_*.csv"),
                        key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not candidates:
        print("ERROR: no numeric staging CSV found")
        return 2
    path = candidates[-1]
    print("SOURCE:", path)
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            missing = REQUIRED - set(reader.fieldnames or ())
            if missing:
                print("ERROR: required columns missing:", ", ".join(sorted(missing)))
                return 2
            all_rows = list(reader)
    except (OSError, UnicodeError, csv.Error) as exc:
        print("ERROR: could not read CSV:", exc)
        return 2

    conflicts = [r for r in all_rows if r["comparison_status"] == "registered_mismatch"]
    status_counts = Counter((r.get("conflict_review_status") or "UNSPECIFIED").strip()
                            for r in conflicts)
    by_identity = defaultdict(list)
    problems = []
    keys = set()
    for r in conflicts:
        slug = r["source_slug"].strip()
        local_id = r["local_id_code"].strip()
        slot = r["skill_slot"].strip()
        field = r["field"].strip()
        key = (local_id, slot, field)
        if key in keys:
            problems.append(f"duplicate conflict key: {key}")
        keys.add(key)
        if (not slug or not local_id or slot not in {"1", "2", "3"}
                or field not in FIELDS or r["mapping_status"] != "mapped"):
            problems.append(f"invalid conflict identity/slot/field: {key}")
        if r["registered_conflict"].strip().lower() != "true":
            problems.append(f"conflict not linked to registry: {key}")
        if not r["seed_value"].strip() or not r["candidate_value"].strip():
            problems.append(f"missing comparison number: {key}")
        if (not r["source_url"].startswith("https://")
                or len(r["source_html_sha256"].strip()) != 64):
            problems.append(f"missing provenance: {key}")
        if r["target_standard_verified_by_page"].strip().lower() == "true":
            problems.append(f"unexpected verified-standard flag, inspect evidence: {key}")
        by_identity[(local_id, slug)].append(r)

    print("\n=== OVERVIEW ===")
    print("STAGING FIELD ROWS:", len(all_rows))
    print("REGISTERED CONFLICTS:", len(conflicts))
    print("IDENTITIES WITH CONFLICTS:", len(by_identity))
    print("UNREGISTERED MISMATCHES:", sum(r["comparison_status"] == "UNREGISTERED_MISMATCH" for r in all_rows))
    print("\n=== REVIEW STATUSES (ARE NOT VERIFICATION) ===")
    for status, count in sorted(status_counts.items()):
        print(f"{status}: {count}")
    print("\n=== ALL REGISTERED CONFLICTS GROUPED BY IDENTITY ===")
    for (local_id, slug), rows in sorted(by_identity.items()):
        print(f"\nIDENTITY: {local_id} | {slug}")
        print("SOURCE:", rows[0]["source_url"])
        for r in sorted(rows, key=lambda x: (int(x["skill_slot"]), x["field"])):
            skill_name = r["source_skill_name"].strip() or "UNKNOWN"
            seed_name = r["seed_skill_name"].strip() or "UNKNOWN"
            name_note = "NAME-DIFFERS" if (skill_name != "UNKNOWN" and seed_name != "UNKNOWN"
                                               and skill_name.casefold() != seed_name.casefold()) else ""
            print(f"  S{r['skill_slot']} {r['field']}: seed={r['seed_value']} | "
                  f"LimbusDeck={r['candidate_value']} | review={r['conflict_review_status'] or 'UNSPECIFIED'}"
                  f"{(' | ' + name_note) if name_note else ''}")
            if name_note:
                print(f"    skill names: seed={seed_name!r}; source={skill_name!r}")
    print("\n=== TRIAGE NOTES ===")
    print("'source_corroborated_pending_in_game' is not in-game confirmation.")
    print("'pending_primary_source_review' requires manual evidence for affected values.")
    print("A mismatch may reflect versions, conditional skills, mapping, or parsing; no winner is chosen.")
    print("TARGET 65 / UPTIE IV VERIFIED BY THIS REPORT: no")
    print("INTEGRITY ISSUES:", len(problems))
    for item in problems[:12]:
        print("ISSUE:", item)
    print("FINAL:", "CONFLICT TRIAGE REPORT COMPLETE; MANUAL REVIEW PENDING" if not problems
          else "CONFLICT REPORT DATA REVIEW REQUIRED")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
