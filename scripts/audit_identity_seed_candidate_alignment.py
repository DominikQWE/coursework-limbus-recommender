"""Step 581 — read-only alignment of mapped Identity candidates with existing seed.

Does NOT merge, correct, normalize, download, or claim Level 65 / Uptie IV.
Usage: python scripts/audit_identity_seed_candidate_alignment.py
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
BATCH = INTERIM / "limbusdeck_batch"
SEED = INTERIM / "identities_seed.csv"
MAPPING = INTERIM / "limbusdeck_identity_mapping_registry.csv"
CONFLICTS = INTERIM / "limbusdeck_skill_conflicts_review.csv"
FIELDS = ("base_power", "coin_power", "coin_count")


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as h:
        return list(csv.DictReader(h))


def norm_num(value: object):
    if value is None or isinstance(value, bool):
        return None
    text = str(value).strip()
    if not text or text.upper() in {"UNKNOWN", "UNKNOWN_FROM_SOURCE", "NONE", "NULL", "N/A"}:
        return None
    try:
        val = float(text)
        return val if val.is_integer() else val
    except (TypeError, ValueError, OverflowError):
        return None


def main() -> int:
    print("=== STEP 581: IDENTITY MAPPED SEED/CANDIDATE ALIGNMENT ===")
    print("READ ONLY: yes; NETWORK: none; NO SEED/CSV/JSON FILES MODIFIED")
    missing = [str(p.relative_to(ROOT)) for p in (SEED, MAPPING, CONFLICTS, BATCH) if not p.exists()]
    if missing:
        print("MISSING INPUTS:", ", ".join(missing))
        return 2

    seeds = read_csv(SEED)
    mappings = read_csv(MAPPING)
    conflict_rows = read_csv(CONFLICTS)
    seed_by_id = {s.get("id_code", "").strip(): s for s in seeds}
    known_conflicts = {(r.get("local_id_code", "").strip(), str(r.get("skill_slot", "")).strip(), r.get("field", "").strip()) for r in conflict_rows}
    mapping_statuses = Counter(r.get("mapping_status", "").strip() for r in mappings)
    matched = [r for r in mappings if r.get("mapping_status", "").strip() == "mapped"]
    pending = [r for r in mappings if r.get("mapping_status", "").strip() != "mapped"]
    counts = Counter()
    missing_candidates: list[str] = []
    problems: list[str] = []
    unregistered: list[str] = []
    registered: list[str] = []
    missing_base_examples: list[str] = []
    matched_ids: set[str] = set()
    verified_standard = 0
    for mapping in matched:
        slug = mapping.get("source_slug", "").strip()
        local_id = mapping.get("local_id_code", "").strip()
        if not slug or not local_id:
            problems.append(f"MAPPED ROW MISSING KEY: {mapping!r}")
            continue
        if local_id in matched_ids:
            problems.append(f"DUPLICATE LOCAL ID IN MAPPED ROWS: {local_id}")
            continue
        matched_ids.add(local_id)
        seed = seed_by_id.get(local_id)
        if seed is None:
            problems.append(f"MAPPED SEED NOT FOUND: {local_id}")
            continue
        path = BATCH / f"{slug}.json"
        if not path.is_file():
            missing_candidates.append(slug)
            continue
        try:
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            skills = obj["skills"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems.append(f"CANDIDATE JSON ERROR {slug}: {exc}")
            continue
        if not isinstance(skills, list):
            problems.append(f"SKILLS NOT LIST: {slug}")
            continue
        counts["valid_mapped_pairs"] += 1
        if obj.get("target_standard_verified_by_page") is True:
            verified_standard += 1
        by_slot = {str(x.get("slot")): x for x in skills if isinstance(x, dict)}
        if set(by_slot) != {"1", "2", "3"}:
            problems.append(f"INVALID SKILL SLOTS: {slug}, {sorted(by_slot)}")
            continue
        for slot in (1, 2, 3):
            skill = by_slot[str(slot)]
            for field in FIELDS:
                seed_val = norm_num(seed.get(f"skill_{slot}_{field}"))
                source_val = norm_num(skill.get(field))
                counts["compared_slots_fields"] += 1
                counts[f"{field}_source_present"] += source_val is not None
                if seed_val is None:
                    counts[f"{field}_seed_missing"] += 1
                    if source_val is not None:
                        counts[f"{field}_source_candidate_for_gap"] += 1
                        if field == "base_power" and len(missing_base_examples) < 8:
                            missing_base_examples.append(f"{local_id} S{slot}: seed=UNKNOWN, source={source_val:g}")
                elif source_val is None:
                    counts[f"{field}_source_missing_when_seed_present"] += 1
                elif seed_val == source_val:
                    counts[f"{field}_equal"] += 1
                else:
                    counts[f"{field}_mismatch"] += 1
                    key = (local_id, str(slot), field)
                    detail = f"{local_id} S{slot} {field}: seed={seed_val:g} vs candidate={source_val:g}"
                    if key in known_conflicts:
                        counts["mismatch_registered"] += 1
                        if len(registered) < 10:
                            registered.append(detail)
                    else:
                        counts["mismatch_not_registered"] += 1
                        if len(unregistered) < 15:
                            unregistered.append(detail)

    print("\n=== INPUTS / MAPPING ===")
    print("SEED RECORDS:", len(seeds))
    print("CANDIDATE JSON FILES:", len(list(BATCH.glob("*.json"))))
    print("MAPPING ROWS:", len(mappings))
    print("MAPPING STATUSES:", dict(mapping_statuses))
    print("MAPPED JSON + SEED PAIRS VALID:", counts["valid_mapped_pairs"])
    print("UNMATCHED CANDIDATES:", len(pending))
    print("SEED ENTRIES WITHOUT MAPPED CANDIDATE:", len(set(seed_by_id) - matched_ids))
    print("CONFLICT REVIEW ROWS:", len(conflict_rows))
    print("TARGET STANDARD VERIFIED BY SOURCE (MAPPED ONLY):", verified_standard)
    print("\n=== NUMBER COMPARISON (MAPPED ONLY; 3 SKILLS EACH) ===")
    for field in FIELDS:
        print(f"{field}: seed_missing={counts[f'{field}_seed_missing']}; candidate_for_gap={counts[f'{field}_source_candidate_for_gap']}; equal={counts[f'{field}_equal']}; mismatches={counts[f'{field}_mismatch']}; source_missing={counts[f'{field}_source_missing_when_seed_present']}")
    print("REGISTERED MISMATCHES:", counts["mismatch_registered"])
    print("UNREGISTERED MISMATCHES:", counts["mismatch_not_registered"])
    print("\n=== EXAMPLE BASE POWER GAPS (NOT APPROVED FOR MERGE) ===")
    for x in missing_base_examples: print("-", x)
    print("\n=== REGISTERED MISMATCH EXAMPLES ===")
    for x in registered: print("-", x)
    print("\n=== UNREGISTERED MISMATCH EXAMPLES ===")
    for x in unregistered: print("-", x)
    print("\n=== MAPPING/FILE ERRORS ===")
    for x in (missing_candidates + problems)[:12]: print("-", x)
    print("ERROR COUNT:", len(missing_candidates) + len(problems))
    print("SEED MODIFIED: no; CANDIDATES MODIFIED: no; CONFLICTS MODIFIED: no")
    print("FINAL: ALIGNMENT AUDIT COMPLETE; NO MERGE OR TARGET-STANDARD APPROVAL")
    return 0 if not (missing_candidates or problems) else 1


if __name__ == "__main__":
    raise SystemExit(main())
