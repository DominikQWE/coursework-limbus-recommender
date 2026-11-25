"""STEP 583: read-only audit of latest Identity numeric review staging.

Run from project root:
    python scripts/audit_identity_numeric_review_staging.py

No network, file writes, merges, or target-standard approvals.
"""
from __future__ import annotations

import csv
import math
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGING_DIR = ROOT / "data" / "interim" / "limbusdeck_identity_numeric_staging"
REQUIRED = {
    "source_slug", "local_id_code", "mapping_status", "skill_slot", "field",
    "seed_value", "candidate_value", "comparison_status", "registered_conflict",
    "target_level", "target_uptie", "target_standard_verified_by_page",
    "source_url", "source_html_sha256", "review_status",
}
FIELDS = {"base_power", "coin_power", "coin_count", "shown_max"}
STATUSES = {
    "candidate_for_seed_gap", "same_as_seed", "registered_mismatch",
    "UNREGISTERED_MISMATCH", "unmatched_candidate",
    "derived_candidate_reference_only", "candidate_missing_or_invalid",
}


def number(raw: str) -> float | None:
    try:
        value = float(raw)
        return value if math.isfinite(value) else None
    except (TypeError, ValueError, OverflowError):
        return None


def main() -> int:
    print("=== STEP 583: IDENTITY NUMERIC REVIEW STAGING AUDIT ===")
    print("READ ONLY: yes; NETWORK: none; FILES CREATED OR MODIFIED: none")
    if not STAGING_DIR.is_dir():
        print("ERROR: staging directory missing:", STAGING_DIR)
        return 2
    paths = sorted(STAGING_DIR.glob("identity_numeric_review_*.csv"), key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not paths:
        print("ERROR: no staging CSV found in:", STAGING_DIR)
        return 2
    path = paths[-1]
    print("SOURCE:", path)
    problems: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or ())
        missing = sorted(REQUIRED - columns)
        if missing:
            print("ERROR: missing columns:", ", ".join(missing))
            return 2
        rows = list(reader)
    print("TOTAL ROWS:", len(rows))
    statuses = Counter()
    field_status = defaultdict(Counter)
    mapping = Counter()
    keys = set()
    slugs = defaultdict(set)
    mapped_ids = defaultdict(set)
    target_flags = Counter()
    suspicious: list[str] = []
    for i, row in enumerate(rows, start=2):
        slug = (row.get("source_slug") or "").strip()
        local_id = (row.get("local_id_code") or "").strip()
        slot = (row.get("skill_slot") or "").strip()
        field = (row.get("field") or "").strip()
        status = (row.get("comparison_status") or "").strip()
        m = (row.get("mapping_status") or "").strip()
        key = (slug, slot, field)
        if key in keys:
            problems.append(f"row {i}: duplicate (slug, skill_slot, field) {key}")
        keys.add(key)
        if not slug or slot not in {"1", "2", "3"} or field not in FIELDS:
            problems.append(f"row {i}: missing slug or invalid slot/field")
        if status not in STATUSES:
            problems.append(f"row {i}: invalid comparison_status {status!r}")
        if m not in {"mapped", "unmatched_review"}:
            problems.append(f"row {i}: invalid mapping_status {m!r}")
        if m == "mapped" and not local_id:
            problems.append(f"row {i}: mapped row without local ID")
        if m == "unmatched_review" and local_id:
            suspicious.append(f"row {i}: unmatched candidate with local_id={local_id}")
        if status == "registered_mismatch" and (row.get("registered_conflict") or "").lower() != "true":
            problems.append(f"row {i}: registered mismatch without conflict registration")
        if status == "UNREGISTERED_MISMATCH":
            problems.append(f"row {i}: UNREGISTERED_MISMATCH")
        if status == "candidate_for_seed_gap" and ((row.get("seed_value") or "").strip() or number(row.get("candidate_value", "")) is None):
            problems.append(f"row {i}: candidate gap does not have empty seed and numeric candidate")
        if status == "same_as_seed":
            a, b = number(row.get("seed_value", "")), number(row.get("candidate_value", ""))
            if a is None or b is None or a != b:
                problems.append(f"row {i}: same_as_seed values differ")
        if status == "registered_mismatch":
            a, b = number(row.get("seed_value", "")), number(row.get("candidate_value", ""))
            if a is None or b is None or a == b:
                problems.append(f"row {i}: registered_mismatch values not contradictory")
        if not (row.get("source_url") or "").strip() or not (row.get("source_html_sha256") or "").strip():
            problems.append(f"row {i}: provenance URL or snapshot hash missing")
        flags = (row.get("target_standard_verified_by_page") or "").strip().lower()
        target_flags[flags] += 1
        if flags == "true":
            suspicious.append(f"row {i}: target standard true; verify evidence before accepting")
        statuses[status] += 1
        field_status[field][status] += 1
        mapping[m] += 1
        slugs[slug].add((slot, field))
        if local_id:
            mapped_ids[local_id].add(slug)

    for slug, pairs in slugs.items():
        if len(pairs) != 12:
            problems.append(f"{slug}: {len(pairs)}/12 skill-field records")
    for local_id, slug_set in mapped_ids.items():
        if len(slug_set) > 1:
            problems.append(f"local ID {local_id} linked to multiple slugs: {sorted(slug_set)}")
    if len(rows) != len(slugs) * 12:
        problems.append("total rows differ from 12 * distinct slugs")

    print("\n=== COVERAGE ===")
    print("DISTINCT CANDIDATES:", len(slugs))
    print("FIELD-SLOT PAIRS PER CANDIDATE: expected 12")
    print("MAPPING ROW DISTRIBUTION:", dict(sorted(mapping.items())))
    print("STANDARD VERIFIED FLAGS:", dict(sorted(target_flags.items())))
    print("\n=== COMPARISON STATUSES ===")
    for status in sorted(STATUSES):
        print(f"{status}: {statuses[status]}")
    print("\n=== FIELD × STATUS ===")
    for field in ("base_power", "coin_power", "coin_count", "shown_max"):
        c = field_status[field]
        print(f"{field}: total={sum(c.values())}; gaps={c['candidate_for_seed_gap']}; equal={c['same_as_seed']}; registered_conflicts={c['registered_mismatch']}; unmatched={c['unmatched_candidate']}; reference_only={c['derived_candidate_reference_only']}")
    print("\n=== REGISTERED CONFLICT SAMPLES (UP TO 12) ===")
    shown = 0
    for row in rows:
        if row["comparison_status"] == "registered_mismatch":
            print(f"- {row['local_id_code']} S{row['skill_slot']} {row['field']}: seed={row['seed_value']} / candidate={row['candidate_value']}; review={row.get('conflict_review_status','')}")
            shown += 1
            if shown == 12:
                break
    print("\n=== INTEGRITY ISSUES ===")
    print("PROBLEM COUNT:", len(problems))
    for p in problems[:15]:
        print("PROBLEM:", p)
    print("OTHER REVIEW FLAGS:", len(suspicious))
    for s in suspicious[:5]:
        print("REVIEW:", s)
    print("ORIGINAL SEED MODIFIED: no")
    print("TARGET 65 / UPTIE IV VERIFIED BY THIS AUDIT: no")
    print("FINAL:", "STAGING INTEGRITY PASS; SEMANTIC REVIEW PENDING" if not problems else "STAGING INTEGRITY REVIEW REQUIRED")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
