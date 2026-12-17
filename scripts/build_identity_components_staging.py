
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]

INPUT_DIR = ROOT / "data" / "interim" / "limbusdeck_batch"
OUTPUT_ROOT = ROOT / "data" / "interim" / "identity_components_staging"

GROUPS = {
    "skills": "main_skill",
    "defense_skills": "defense_or_alternative_skill",
    "passives": "passive",
}


def save_json(path, data):
    with path.open("x", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def main():
    source_files = sorted(INPUT_DIR.glob("*.json"))

    if not source_files:
        raise RuntimeError("No Identity JSON files found")

    records = []
    issues = []
    counts = Counter()
    processed = 0

    for path in source_files:
        try:
            with path.open(encoding="utf-8-sig") as file:
                identity = json.load(file)
        except (OSError, ValueError) as exc:
            issues.append({
                "file": path.name,
                "problem": "json_read_error",
                "details": str(exc),
            })
            continue

        if not isinstance(identity, dict):
            issues.append({
                "file": path.name,
                "problem": "invalid_root_structure",
            })
            continue

        processed += 1

        source_slug = path.stem
        source_url = identity.get("source_url")
        identity_name = identity.get("identity_name")

        for group_name, entity_type in GROUPS.items():
            group = identity.get(group_name)

            if not isinstance(group, list):
                issues.append({
                    "file": path.name,
                    "problem": "missing_or_invalid_group",
                    "group": group_name,
                })
                continue

            for index, item in enumerate(group):
                if not isinstance(item, dict):
                    issues.append({
                        "file": path.name,
                        "problem": "invalid_component",
                        "group": group_name,
                        "index": index,
                    })
                    continue

                record = {
                    "entity_key": (
                        f"{source_slug}:{group_name}:{index}"
                    ),
                    "source_slug": source_slug,
                    "source_file": str(path.relative_to(ROOT)),
                    "source_url": source_url,
                    "identity_name": identity_name,
                    "entity_type": entity_type,
                    "source_group": group_name,
                    "source_index": index,
                    "name": item.get("name"),
                    "original_data": item,
                    "source_snapshot": identity.get("source_snapshot"),
                    "target_standard": identity.get("target_standard"),
                    "target_standard_verified_by_page": identity.get(
                        "target_standard_verified_by_page"
                    ),
                    "mechanics_verified": False,
                    "integration_status": "candidate_unverified",
                }

                records.append(record)
                counts[entity_type] += 1

    run_id = (
        datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "_"
        + uuid4().hex[:8]
    )

    output_dir = OUTPUT_ROOT / f"run_{run_id}"
    output_dir.mkdir(parents=True, exist_ok=False)

    output_file = output_dir / "identity_components.jsonl"

    with output_file.open("x", encoding="utf-8") as file:
        for record in records:
            file.write(
                json.dumps(record, ensure_ascii=False) + "\n"
            )

    audit = {
        "input_files": len(source_files),
        "processed_identity_files": processed,
        "total_components": len(records),
        "component_counts": dict(counts),
        "issue_count": len(issues),
        "issues": issues,
        "target_standard_verified_by_this_script": False,
        "seed_modified": False,
    }

    save_json(output_dir / "audit.json", audit)

    print("=== STEP 606: IDENTITY COMPONENTS STAGING ===")
    print("INPUT JSON FILES:", len(source_files))
    print("PROCESSED IDENTITY FILES:", processed)
    print("TOTAL COMPONENTS:", len(records))

    for entity_type in GROUPS.values():
        print(f"{entity_type}: {counts[entity_type]}")

    print("ISSUES:", len(issues))

    for issue in issues[:15]:
        print("REVIEW:", issue)

    print("OUTPUT:", output_file)
    print("AUDIT:", output_dir / "audit.json")
    print("SEED MODIFIED: no")
    print("TARGET STANDARD VERIFIED: no")

    if issues:
        print("FINAL: STAGING CREATED; REVIEW REQUIRED")
    else:
        print("FINAL: STAGING CREATED; STRUCTURE PASS")


if __name__ == "__main__":
    main()
