
import csv
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "data/interim/identity_skill_mechanics_candidates"

UNKNOWN = {"", "UNKNOWN_FROM_SOURCE", "null", "None", "nan"}

FIELDS = [
    "skill_name",
    "skill_copies",
    "sin",
    "attack_type",
    "base_power",
    "coin_power",
    "coin_count",
    "shown_max",
    "tags_json",
    "effects_text",
]


def available(value):
    return str(value or "").strip() not in UNKNOWN


def main():
    files = sorted(INPUT_DIR.glob("identity_skills_candidate_*.csv"))
    if not files:
        raise FileNotFoundError("No candidate CSV found")

    path = files[-1]

    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))

    print("=== IDENTITY SKILL CANDIDATE COVERAGE ===")
    print("FILE:", path.name)
    print("TOTAL SKILL ROWS:", len(rows))

    print("\nFIELD COVERAGE:")
    for field in FIELDS:
        count = sum(available(row.get(field)) for row in rows)
        print(f"{field}: {count}/{len(rows)}")

    print("\nMAPPING STATUS:")
    for key, count in sorted(
        Counter(row.get("mapping_status") for row in rows).items()
    ):
        print(f"{key}: {count}")

    print("\nARITHMETIC CONSISTENCY:")
    for key, count in sorted(
        Counter(row.get("power_arithmetic_consistent") for row in rows).items()
    ):
        print(f"{key}: {count}")

    print("\nVERIFICATION:")
    for field in ("target_standard_verified", "mechanics_verified"):
        counts = Counter(row.get(field) for row in rows)
        print(field, dict(counts))

    print("\nINTEGRATION STATUS:")
    for key, count in sorted(
        Counter(row.get("integration_status") for row in rows).items()
    ):
        print(f"{key}: {count}")

    print("\nFINAL: READ-ONLY COVERAGE AUDIT COMPLETE")


if __name__ == "__main__":
    main()
