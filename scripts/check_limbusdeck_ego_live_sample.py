"""Read-only live sample check for the LimbusDeck battle E.G.O parser.

Run from project root:
    python scripts/check_limbusdeck_ego_live_sample.py

No project files are created or modified.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_import.limbusdeck_ego_parser import parse_ego_html  # noqa: E402

CATALOG = ROOT / "data/interim/limbusdeck_ego_catalog_current.csv"
SAMPLE_SLUGS = (
    "bodysack-heathcliff",              # ZAYIN
    "aedd-gregor",                      # TETH
    "red-eyes-(open)-ryoshu",           # HE
    "blind-obsession-ishmael",          # WAW
    "hollow-faust",                     # recent WAW with alternative skill
)


def main() -> int:
    print("=== STEP 564: LIVE E.G.O PARSER SAMPLE ===")
    if not CATALOG.is_file():
        print(f"STOP: catalog missing: {CATALOG}")
        return 2

    with CATALOG.open("r", encoding="utf-8-sig", newline="") as f:
        catalog = {row["source_slug"]: row for row in csv.DictReader(f)}

    missing = [slug for slug in SAMPLE_SLUGS if slug not in catalog]
    if missing:
        print("STOP: sample entries missing:", ", ".join(missing))
        return 2

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (Diploma research; manual verification)"})

    ok = 0
    failures = []
    for slug in SAMPLE_SLUGS:
        row = catalog[slug]
        print("\n" + "=" * 64)
        print("SLUG:", slug)
        print("CATALOG GRADE:", row["grade"])
        try:
            response = session.get(row["source_url"], timeout=30)
            print("HTTP STATUS:", response.status_code)
            response.raise_for_status()
            result = parse_ego_html(response.content, source_url=row["source_url"])
        except (requests.RequestException, ValueError, TypeError) as exc:
            print("ERROR:", type(exc).__name__, str(exc)[:250])
            failures.append(slug)
            continue

        awakening = result["awakening"]
        corrosion = result["corrosion"]
        print("PAGE NAME:", result["display_name"])
        print("AWAKENING:", awakening["name"])
        print("AWAKENING NUMERIC:", awakening["numeric"])
        print("CORROSION:", corrosion["name"])
        print("CORROSION NUMERIC:", corrosion["numeric"])
        print("PASSIVE:", result["passive"]["name"])
        print("RESOURCE COST:", result["resource_cost"])
        print("SANITY:", result["sanity_display"])
        print("RESISTANCE COUNT:", len(result["resistance_display"]))
        print("ALTERNATIVES:", [(s["name"], s["extraction_status"]) for s in result["alternative_skills"]])
        print("WARNINGS:", result["extraction_warnings"])

        serious = []
        if result["display_name"] != row["display_name"]:
            serious.append("catalog_detail_name_mismatch")
        if not result["awakening"]["name"]:
            serious.append("awakening_name_missing")
        if not result["corrosion"]["name"]:
            serious.append("corrosion_name_missing")
        if not result["passive"]["name"]:
            serious.append("passive_name_missing")
        if not result["resource_cost"]:
            serious.append("resource_cost_missing")
        if serious:
            print("REVIEW REQUIRED:", serious)
            failures.append(slug)
        else:
            ok += 1
            print("BASIC STRUCTURE: PASS (not semantic verification)")

    print("\n=== SUMMARY ===")
    print("SAMPLE SIZE:", len(SAMPLE_SLUGS))
    print("BASIC STRUCTURE PASS:", ok)
    print("REVIEW/FAILED:", len(failures))
    print("FAILED SLUGS:", failures)
    print("DATASETS MODIFIED: no")
    print("THREADSPIN IV VERIFIED: no")
    if failures:
        print("RESULT: REVIEW REQUIRED; do not start bulk import")
        return 1
    print("RESULT: SAMPLE BASIC STRUCTURE PASS; inspect warnings before bulk import")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
