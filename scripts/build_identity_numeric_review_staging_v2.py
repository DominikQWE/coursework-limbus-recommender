"""STEP 584: Correct snapshot provenance in the Identity numeric staging CSV.

Reads existing seed, LimbusDeck candidate JSON, mapping registry and conflicts.
Does NOT approve Level 65/Uptie IV, merge values or modify source files.
Usage: python scripts/build_identity_numeric_review_staging_v2.py
"""
from __future__ import annotations

import csv
import json
import math
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / "data" / "interim"
SEED = INTERIM / "identities_seed.csv"
BATCH = INTERIM / "limbusdeck_batch"
MAPPING = INTERIM / "limbusdeck_identity_mapping_registry.csv"
CONFLICTS = INTERIM / "limbusdeck_skill_conflicts_review.csv"
OUTPUT_DIR = INTERIM / "limbusdeck_identity_numeric_staging"
FIELDS = ("base_power", "coin_power", "coin_count", "shown_max")
COLUMNS = (
    "source_slug", "source_url", "source_html_sha256", "local_id_code", "mapping_status",
    "mapping_basis", "skill_slot", "source_skill_name", "seed_skill_name", "field",
    "seed_value", "candidate_value", "comparison_status", "registered_conflict",
    "conflict_review_status", "target_level", "target_uptie", "target_standard_verified_by_page",
    "review_status", "note",
)


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def normalized(value: object) -> str | None:
    if value is None or isinstance(value, bool):
        return None
    s = str(value).strip()
    if not s or s.upper() in {"UNKNOWN", "UNKNOWN_FROM_SOURCE", "NONE", "NULL", "N/A"}:
        return None
    try:
        n = float(s)
        if not math.isfinite(n):
            return None
        return str(int(n)) if n.is_integer() else str(n)
    except (TypeError, ValueError, OverflowError):
        return None


def source_sha(obj: dict) -> str:
    snapshot = obj.get("source_snapshot", {})
    if not isinstance(snapshot, dict):
        return ""
    # Actual LimbusDeck Identity snapshot schema stores the HTML digest as `sha256`.
    # Keep html_sha256 as a fallback for other exported snapshot schemas.
    digest = str(snapshot.get("sha256") or snapshot.get("html_sha256") or "").strip()
    if len(digest) != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest):
        return ""
    return digest.lower()


def main() -> int:
    print("=== STEP 584: IDENTITY NUMERIC REVIEW STAGING (PROVENANCE FIX) ===")
    print("NETWORK: none; ORIGINAL SEED/CANDIDATES/MAPPING/CONFLICTS MODIFIED: no")
    required = (SEED, BATCH, MAPPING, CONFLICTS)
    missing = [str(path.relative_to(ROOT)) for path in required if not path.exists()]
    if missing:
        print("MISSING INPUTS:", missing)
        return 2

    seeds = csv_rows(SEED)
    mappings = csv_rows(MAPPING)
    conflicts = csv_rows(CONFLICTS)
    seed_by_id = {r.get("id_code", "").strip(): r for r in seeds}
    conflict_by_key = {
        (r.get("local_id_code", "").strip(), r.get("skill_slot", "").strip(), r.get("field", "").strip()): r
        for r in conflicts
    }
    errors: list[str] = []
    records: list[dict[str, str]] = []
    counts = Counter()
    slugs_seen: set[str] = set()
    local_seen: set[str] = set()

    for mapping in mappings:
        slug = mapping.get("source_slug", "").strip()
        local_id = mapping.get("local_id_code", "").strip()
        mapping_status = mapping.get("mapping_status", "").strip()
        if not slug or slug in slugs_seen:
            errors.append(f"missing/duplicate source slug: {slug!r}")
            continue
        slugs_seen.add(slug)
        if mapping_status == "mapped":
            if not local_id or local_id in local_seen or local_id not in seed_by_id:
                errors.append(f"invalid mapped local ID for {slug}: {local_id!r}")
                continue
            local_seen.add(local_id)
        elif mapping_status != "unmatched_review":
            errors.append(f"unexpected mapping status for {slug}: {mapping_status!r}")
            continue
        path = BATCH / f"{slug}.json"
        if not path.is_file():
            errors.append(f"missing JSON: {slug}")
            continue
        try:
            obj = json.loads(path.read_text(encoding="utf-8-sig"))
            skills = obj["skills"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"invalid JSON {slug}: {exc}")
            continue
        if not isinstance(skills, list) or len(skills) != 3 or any(not isinstance(s, dict) for s in skills):
            errors.append(f"unexpected skill list: {slug}")
            continue
        by_slot = {str(s.get("slot")): s for s in skills}
        if set(by_slot) != {"1", "2", "3"}:
            errors.append(f"unexpected skill slots: {slug}")
            continue
        # Provenance must be present before staging is written; never silently emit blank hashes.
        source_link = str(obj.get("source_url") or mapping.get("source_url") or "").strip()
        if not source_link.startswith(("https://", "http://")) or not source_sha(obj):
            errors.append(f"missing source URL or valid 64-char snapshot SHA256: {slug}")
        counts["candidate_identities"] += 1
        counts[f"mapping_{mapping_status}"] += 1
        seed = seed_by_id.get(local_id) if mapping_status == "mapped" else None
        target = obj.get("target_standard", {})
        if not isinstance(target, dict):
            target = {}
        verified = obj.get("target_standard_verified_by_page") is True
        for slot in (1, 2, 3):
            skill = by_slot[str(slot)]
            for field in FIELDS:
                candidate = normalized(skill.get(field))
                seed_raw = seed.get(f"skill_{slot}_{field}", "") if seed and field != "shown_max" else ""
                seed_val = normalized(seed_raw)
                conflict = conflict_by_key.get((local_id, str(slot), field)) if seed else None
                if candidate is None:
                    status = "candidate_missing_or_invalid"
                elif seed is None:
                    status = "unmatched_candidate"
                elif field == "shown_max":
                    status = "derived_candidate_reference_only"
                elif seed_val is None:
                    status = "candidate_for_seed_gap"
                elif seed_val == candidate:
                    status = "same_as_seed"
                else:
                    status = "registered_mismatch" if conflict else "UNREGISTERED_MISMATCH"
                counts[status] += 1
                if status == "UNREGISTERED_MISMATCH":
                    errors.append(f"unregistered mismatch: {local_id} skill {slot} {field}")
                records.append({
                    "source_slug": slug,
                    "source_url": source_link,
                    "source_html_sha256": source_sha(obj),
                    "local_id_code": local_id,
                    "mapping_status": mapping_status,
                    "mapping_basis": mapping.get("mapping_basis", ""),
                    "skill_slot": str(slot),
                    "source_skill_name": str(skill.get("name", "")),
                    "seed_skill_name": seed.get(f"skill_{slot}_name", "") if seed else "",
                    "field": field,
                    "seed_value": "" if seed_val is None else seed_val,
                    "candidate_value": "" if candidate is None else candidate,
                    "comparison_status": status,
                    "registered_conflict": "true" if conflict else "false",
                    "conflict_review_status": conflict.get("review_status", "") if conflict else "",
                    "target_level": str(target.get("identity_level", target.get("level", ""))),
                    "target_uptie": str(target.get("uptie_tier", target.get("uptie", ""))),
                    "target_standard_verified_by_page": "true" if verified else "false",
                    "review_status": "pending_primary_source_review" if status in {"registered_mismatch", "UNREGISTERED_MISMATCH"} else "pending_target_standard_verification",
                    "note": "staging candidate; do not merge or treat as verified",
                })
    json_slugs = {path.stem for path in BATCH.glob("*.json")}
    for slug in sorted(json_slugs - slugs_seen):
        errors.append(f"candidate without mapping: {slug}")
    for slug in sorted(slugs_seen - json_slugs):
        errors.append(f"mapping without candidate: {slug}")

    print("\n=== PRE-WRITE VALIDATION ===")
    print("IDENTITY SEED ROWS:", len(seeds))
    print("CANDIDATE JSON FILES:", len(json_slugs))
    print("MAPPING ROWS:", len(mappings))
    print("VALID CANDIDATES:", counts["candidate_identities"])
    print("STAGING FIELD ROWS:", len(records))
    print("MAPPED:", counts["mapping_mapped"], "UNMATCHED:", counts["mapping_unmatched_review"])
    print("CANDIDATE_FOR_SEED_GAP:", counts["candidate_for_seed_gap"])
    print("SAME_AS_SEED:", counts["same_as_seed"])
    print("REGISTERED_MISMATCH:", counts["registered_mismatch"])
    print("UNREGISTERED_MISMATCH:", counts["UNREGISTERED_MISMATCH"])
    print("UNMATCHED_CANDIDATE FIELD ROWS:", counts["unmatched_candidate"])
    print("DERIVED MAX POWER REFERENCE ROWS:", counts["derived_candidate_reference_only"])
    print("ERRORS:", len(errors))
    for error in errors[:10]:
        print("ERROR:", error)
    if errors or len(records) != 12 * len(mappings):
        print("FINAL: FAILED VALIDATION; NOTHING WRITTEN")
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # Exclusive create prevents accidental overwrite; separate from historical files.
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    output = OUTPUT_DIR / f"identity_numeric_review_{stamp}.csv"
    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(records)
    print("\nOUTPUT:", output)
    print("ORIGINAL DATASETS MODIFIED: no")
    print("TARGET 65 / UPTIE IV VERIFIED: no")
    print("FINAL: REVIEW STAGING CREATED; NO MERGE")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
