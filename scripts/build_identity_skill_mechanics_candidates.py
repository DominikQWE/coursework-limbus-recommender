"""Step 597: construct a NON-VERIFIED skill-level input table for mechanics modeling.

Read-only inputs: 195 LimbusDeck candidate JSONs, mapping registry, latest
conflict-evidence registry. Output: new timestamped interim CSV. No seed merge,
no automatic level 65 / Uptie IV certification, no computed synergy score.
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / "data/interim/limbusdeck_batch"
MAPPING = ROOT / "data/interim/limbusdeck_identity_mapping_registry.csv"
EVIDENCE_DIR = ROOT / "data/interim/identity_conflict_evidence"
OUTPUT_DIR = ROOT / "data/interim/identity_skill_mechanics_candidates"

COLUMNS = [
    "source_slug", "source_url", "identity_name", "local_id_code", "mapping_status",
    "skill_slot", "skill_name", "skill_copies", "sin", "attack_type",
    "base_power", "coin_power", "coin_count", "shown_max",
    "power_arithmetic_consistent", "tags_json", "effects_text",
    "snapshot_sha256", "snapshot_retrieved_at_utc", "source_html_file",
    "skill_conflict_fields_json", "field_evidence_statuses_json",
    "source_level", "source_uptie", "target_level", "target_uptie",
    "target_standard_verified", "mechanics_verified", "integration_status",
]


def csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def is_number(value: object) -> bool:
    return type(value) in (int, float)


def main() -> int:
    print("=== STEP 597: IDENTITY SKILL MECHANICS CANDIDATES ===")
    print("NETWORK: none; SEED/OPTIMIZER/SUPPORT PASSIVE MODIFIED: no")
    for path in (BATCH, MAPPING, EVIDENCE_DIR):
        if not path.exists():
            print("ERROR: required input missing:", path)
            return 2
    evidence_files = sorted(EVIDENCE_DIR.glob("identity_conflict_evidence_*.csv"),
                            key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not evidence_files:
        print("ERROR: evidence registry not found")
        return 2
    evidence_file = evidence_files[-1]
    try:
        mappings = csv_rows(MAPPING)
        evidence = csv_rows(evidence_file)
    except (OSError, csv.Error) as exc:
        print("ERROR: input CSV read failed:", exc)
        return 2
    mapping_by_slug = {row["source_slug"]: row for row in mappings}
    conflicts: dict[tuple[str, int], list[dict[str, str]]] = {}
    errors: list[str] = []
    for row in evidence:
        try:
            key = (row["source_slug"], int(row["skill_slot"]))
        except (KeyError, ValueError) as exc:
            errors.append(f"Invalid conflict registry key: {exc}")
            continue
        conflicts.setdefault(key, []).append(row)
    files = sorted(BATCH.glob("*.json"))
    if len(files) != 195 or len(mappings) != 195 or len(evidence) != 22:
        errors.append(f"Expected 195 JSON, 195 mappings, 22 evidence; got {len(files)}, {len(mappings)}, {len(evidence)}")
    if len(mapping_by_slug) != len(mappings):
        errors.append("Duplicate source slugs in mapping CSV")
    result: list[dict[str, object]] = []
    mapped_count = Counter()
    conflict_keys_used: set[tuple[str, int, str]] = set()
    slots_per_identity = Counter()
    for file in files:
        slug = file.stem
        try:
            source = json.loads(file.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as exc:
            errors.append(f"{slug}: failed to read JSON: {exc}")
            continue
        mapping = mapping_by_slug.get(slug)
        if not mapping:
            errors.append(f"{slug}: mapping missing")
            continue
        status = mapping.get("mapping_status", "")
        if status not in ("mapped", "unmatched_review"):
            errors.append(f"{slug}: unrecognized mapping status {status!r}")
        if status == "mapped" and not mapping.get("local_id_code", "").strip():
            errors.append(f"{slug}: mapped but local ID absent")
        mapped_count[status] += 1
        snapshot = source.get("source_snapshot") or {}
        sha = str(snapshot.get("sha256") or "")
        if len(sha) != 64:
            errors.append(f"{slug}: invalid snapshot SHA-256")
        skills = source.get("skills")
        if not isinstance(skills, list) or len(skills) != 3:
            errors.append(f"{slug}: expected three skills")
            continue
        seen_slots = set()
        for skill in skills:
            try:
                slot = int(skill["slot"])
            except (KeyError, TypeError, ValueError):
                errors.append(f"{slug}: invalid skill slot")
                continue
            if slot not in (1, 2, 3) or slot in seen_slots:
                errors.append(f"{slug}: duplicate/invalid skill slot {slot}")
            seen_slots.add(slot)
            slots_per_identity[slug] += 1
            numeric_keys = ("base_power", "coin_power", "coin_count", "shown_max")
            if not all(is_number(skill.get(k)) for k in numeric_keys):
                errors.append(f"{slug} S{slot}: missing/non-numeric power")
                continue
            arithmetic_ok = (
                skill["base_power"] + skill["coin_power"] * skill["coin_count"]
                == skill["shown_max"]
            )
            if not arithmetic_ok:
                errors.append(f"{slug} S{slot}: arithmetic mismatch")
            notes = conflicts.get((slug, slot), [])
            note_fields = []
            note_statuses = {}
            for note in notes:
                field = note.get("field", "")
                if field not in ("coin_count", "coin_power", "base_power"):
                    errors.append(f"{slug} S{slot}: unknown conflict field {field!r}")
                    continue
                if str(skill[field]) != str(note.get("candidate_value", "")):
                    errors.append(f"{slug} S{slot}: conflict evidence candidate value mismatch on {field}")
                ck = (slug, slot, field)
                if ck in conflict_keys_used:
                    errors.append(f"Duplicate conflict key {ck}")
                conflict_keys_used.add(ck)
                note_fields.append(field)
                note_statuses[field] = note.get("independent_field_status", "")
            # Source does not explicitly identify a displayed level/tier. Do not infer it
            # from the target_standard declaration or clash_calculator_alv.
            result.append({
                "source_slug": slug,
                "source_url": source.get("source_url") or "",
                "identity_name": source.get("identity_name") or "",
                "local_id_code": mapping.get("local_id_code", "") if status == "mapped" else "",
                "mapping_status": status,
                "skill_slot": slot,
                "skill_name": skill.get("name") or "",
                "skill_copies": skill.get("copies") if skill.get("copies") is not None else "",
                "sin": skill.get("sin") or "",
                "attack_type": skill.get("attack_type") or "",
                "base_power": skill["base_power"],
                "coin_power": skill["coin_power"],
                "coin_count": skill["coin_count"],
                "shown_max": skill["shown_max"],
                "power_arithmetic_consistent": str(arithmetic_ok).lower(),
                "tags_json": json.dumps(skill.get("tags") or [], ensure_ascii=False),
                "effects_text": skill.get("effects_text") or "",
                "snapshot_sha256": sha,
                "snapshot_retrieved_at_utc": snapshot.get("retrieved_at_utc") or "",
                "source_html_file": snapshot.get("html_file") or "",
                "skill_conflict_fields_json": json.dumps(sorted(note_fields)),
                "field_evidence_statuses_json": json.dumps(note_statuses, ensure_ascii=False),
                "source_level": "UNKNOWN_FROM_SOURCE",
                "source_uptie": "UNKNOWN_FROM_SOURCE",
                "target_level": 65,
                "target_uptie": 4,
                "target_standard_verified": "false",
                "mechanics_verified": "false",
                "integration_status": "candidate_unverified_not_for_production",
            })
    if len(conflict_keys_used) != len(evidence):
        errors.append(f"Evidence rows not matched: {len(evidence) - len(conflict_keys_used)}")
    if len(result) != 585 or len(slots_per_identity) != 195:
        errors.append(f"Expected 585 skills and 195 identities, got {len(result)}, {len(slots_per_identity)}")
    if any(v != 3 for v in slots_per_identity.values()):
        errors.append("Not all identities have exactly three skill rows")
    print("CANDIDATE JSON:", len(files))
    print("CANDIDATE SKILL ROWS:", len(result))
    print("MAPPING:", dict(mapped_count))
    print("CONFLICT EVIDENCE ROWS JOINED:", len(conflict_keys_used))
    print("EVIDENCE REGISTRY:", evidence_file)
    print("LEVEL 65/UPTIE IV FULLY VERIFIED: 0 (not assessed by source)")
    print("VALIDATION ERRORS:", len(errors))
    for error in errors[:15]:
        print("ERROR:", error)
    if errors:
        print("FINAL: VALIDATION FAILED; NOTHING WRITTEN")
        return 2
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output = OUTPUT_DIR / ("identity_skills_candidate_" +
                           datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".csv")
    try:
        with output.open("x", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(result)
    except OSError as exc:
        print("ERROR: unable to write new candidate CSV:", exc)
        return 2
    print("OUTPUT:", output)
    print("FINAL: SKILL CANDIDATE TABLE CREATED; NO SEED MERGE; TARGET STANDARD UNVERIFIED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
