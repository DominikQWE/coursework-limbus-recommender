"""Step 568: read-only regression check on five live E.G.O pages.

Use from the project root:
    python scripts/check_limbusdeck_ego_live_sample_v2.py

Checks source structure, parsed content, and index cost consistency.
No project data are written or modified. This does not verify Threadspin IV.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_import.limbusdeck_ego_parser import parse_ego_html  # noqa: E402

CATALOG = ROOT / "data" / "interim" / "limbusdeck_ego_catalog_current.csv"
SAMPLE = (
    "bodysack-heathcliff",
    "aedd-gregor",
    "red-eyes-(open)-ryoshu",
    "blind-obsession-ishmael",
    "hollow-faust",
)


def catalog_cost(value: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for fragment in value.split(";"):
        if not fragment.strip():
            continue
        sin, quantity = fragment.split(":", 1)
        result[sin.strip().lower()] = int(quantity)
    return result


def main() -> int:
    print("=== STEP 568: REAL E.G.O PARSER RECHECK ===")
    if not CATALOG.is_file():
        print("STOP: E.G.O index missing:", CATALOG)
        return 2

    with CATALOG.open(encoding="utf-8-sig", newline="") as f:
        catalog = {record["source_slug"]: record for record in csv.DictReader(f)}

    missing = [slug for slug in SAMPLE if slug not in catalog]
    if missing:
        print("STOP: Missing index entries:", missing)
        return 2

    session = requests.Session()
    session.headers.update({"User-Agent": "Mozilla/5.0 (LimbusDiploma source verification)"})

    passed = 0
    failed: list[str] = []
    for slug in SAMPLE:
        entry = catalog[slug]
        problems: list[str] = []
        print("\n" + "=" * 65)
        print("SLUG:", slug)
        print("GRADE (INDEX):", entry["grade"])

        try:
            response = session.get(entry["source_url"], timeout=30)
            print("HTTP:", response.status_code)
            response.raise_for_status()
            soup = BeautifulSoup(response.content, "html.parser")
            source_has_corrosion = soup.select_one("section#corrosion") is not None
            data = parse_ego_html(response.content, source_url=entry["source_url"])
        except (requests.RequestException, ValueError, TypeError, KeyError) as exc:
            print("FETCH/PARSE ERROR:", type(exc).__name__, str(exc)[:250])
            failed.append(slug)
            continue

        awakening = data["awakening"]
        corrosion = data["corrosion"]
        print("NAME:", data["display_name"])
        print("AWAKENING:", awakening["name"])
        print("AWAKENING NUMERIC:", awakening["numeric"])
        print("CORROSION IN SOURCE:", source_has_corrosion)
        print("CORROSION:", corrosion["name"])
        print("CORROSION STATUS:", corrosion["extraction_status"])
        print("CORROSION NUMERIC:", corrosion["numeric"])
        print("PASSIVE:", data["passive"]["name"])
        print("COST:", data["resource_cost"])
        print("SANITY:", data["sanity_display"])
        print("RESISTANCE COUNT:", len(data["resistance_display"]))
        print("ALTERNATIVES:", [(x["name"], x["extraction_status"]) for x in data["alternative_skills"]])
        print("WARNINGS:", data["extraction_warnings"])

        if data["display_name"] != entry["display_name"]:
            problems.append("index_name_mismatch")
        if not awakening["name"] or awakening["numeric"] is None:
            problems.append("awakening_incomplete")
        elif awakening["numeric"]["power_formula_matches_display"] is not True:
            problems.append("awakening_power_inconsistent_or_missing_coins")

        if source_has_corrosion:
            if not corrosion["name"] or corrosion["numeric"] is None:
                problems.append("corrosion_incomplete")
            elif corrosion["numeric"]["power_formula_matches_display"] is not True:
                problems.append("corrosion_power_inconsistent_or_missing_coins")
        elif corrosion["name"] is not None or corrosion["numeric"] is not None:
            problems.append("invented_corrosion_on_missing_section")
        elif corrosion["extraction_status"] != "absent_in_source":
            problems.append("missing_corrosion_status_unmarked")

        if not data["passive"]["name"] or not data["passive"]["description_raw"]:
            problems.append("passive_incomplete")
        if data["resource_cost"] != catalog_cost(entry["sin_resource_cost_index"]):
            problems.append("resource_cost_index_mismatch")
        if data["sanity_display"] is None:
            problems.append("sanity_missing")
        if len(data["resistance_display"]) != 7:
            problems.append("resistances_incomplete")
        if slug == "bodysack-heathcliff":
            if source_has_corrosion:
                problems.append("unexpected_corrosion_section_for_bodysack")
            if data["sanity_display"] and data["sanity_display"]["second_value"] is not None:
                problems.append("bodysack_sanity_should_have_one_value")
        if slug == "hollow-faust" and not any(
            x["name"] == "Boucher un trou" and x["extraction_status"] == "pending_review"
            for x in data["alternative_skills"]
        ):
            problems.append("hollow_alternative_not_preserved")
        if data["source_standard"]["threadspin_iv_verified"] is not False:
            problems.append("unverified_threadspin_marked_verified")
        if problems:
            print("RESULT: REVIEW REQUIRED:", problems)
            failed.append(slug)
        else:
            print("RESULT: BASIC STRUCTURE PASS (not independent game verification)")
            passed += 1

    print("\n=== SUMMARY ===")
    print("PAGES CHECKED:", len(SAMPLE))
    print("BASIC STRUCTURE PASS:", passed)
    print("REVIEW/FAIL:", len(failed))
    print("FAILED SLUGS:", failed)
    print("DATASETS MODIFIED: no")
    print("THREADSPIN IV VERIFIED: no")
    print("BULK IMPORT: not started")
    if failed:
        print("OVERALL: REVIEW REQUIRED")
        return 1
    print("OVERALL: 5/5 BASIC STRUCTURE PASS; review warnings before bulk staging")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
