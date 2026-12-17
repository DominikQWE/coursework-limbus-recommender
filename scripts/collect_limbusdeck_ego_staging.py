"""Collect LimbusDeck battle E.G.O detail pages into isolated staging.

No existing seed/catalog/parser/optimizer files are written. Each invocation
creates a NEW timestamped run directory, keeps source HTML bytes and parsed
JSON, and writes a per-record audit and summary. Warnings are not verification.

From project root:
    python scripts/collect_limbusdeck_ego_staging.py --limit 12
Later, after reviewing results:
    python scripts/collect_limbusdeck_ego_staging.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.data_import.limbusdeck_ego_parser import parse_ego_html  # noqa: E402

CATALOG = ROOT / "data" / "interim" / "limbusdeck_ego_catalog_current.csv"
OUTPUT_ROOT = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
EXPECTED_INDEX_SIZE = 117
REQUIRED = {"source_slug", "display_name", "source_url", "sin_resource_cost_index"}


def parse_index_cost(raw: str) -> dict[str, int]:
    result: dict[str, int] = {}
    for item in raw.split(";"):
        if not item.strip():
            continue
        key, separator, value = item.partition(":")
        if not separator or not key.strip():
            raise ValueError(f"Malformed index cost component: {item!r}")
        sin = key.strip().lower()
        if sin in result:
            raise ValueError(f"Repeated Sin resource: {sin}")
        result[sin] = int(value)
    return result


def audit_record(entry: dict[str, str], parsed: dict) -> tuple[str, list[str]]:
    """Classify source-structural completeness; never claim gameplay validity."""
    problems: list[str] = []
    if parsed.get("display_name") != entry["display_name"]:
        problems.append("index_name_mismatch")
    awakening = parsed.get("awakening") or {}
    if not awakening.get("name") or not awakening.get("description_raw"):
        problems.append("awakening_missing")
    awakening_num = awakening.get("numeric")
    if not awakening_num or awakening_num.get("power_formula_matches_display") is not True:
        problems.append("awakening_numeric_missing_or_inconsistent")

    corrosion = parsed.get("corrosion") or {}
    if corrosion.get("extraction_status") != "absent_in_source":
        if not corrosion.get("name") or not corrosion.get("description_raw"):
            problems.append("corrosion_missing")
        corrosion_num = corrosion.get("numeric")
        if not corrosion_num or corrosion_num.get("power_formula_matches_display") is not True:
            problems.append("corrosion_numeric_missing_or_inconsistent")

    passive = parsed.get("passive") or {}
    if not passive.get("name") or not passive.get("description_raw"):
        problems.append("passive_missing")
    if parsed.get("sanity_display") is None:
        problems.append("sanity_missing")
    if len(parsed.get("resistance_display") or {}) != 7:
        problems.append("resistances_incomplete")
    try:
        if parsed.get("resource_cost") != parse_index_cost(entry["sin_resource_cost_index"]):
            problems.append("resource_cost_index_mismatch")
    except (ValueError, TypeError) as exc:
        problems.append("index_resource_cost_invalid:" + type(exc).__name__)
    if parsed.get("source_standard", {}).get("threadspin_iv_verified") is not False:
        problems.append("threadspin_unexpectedly_marked_verified")
    return ("review_required" if problems else "basic_structure_pass", problems)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int, default=EXPECTED_INDEX_SIZE,
                        help="Number of sorted E.G.O pages to fetch (1..117)")
    parser.add_argument("--delay", type=float, default=0.35,
                        help="Seconds between requests; default 0.35")
    args = parser.parse_args()
    if not 1 <= args.limit <= EXPECTED_INDEX_SIZE:
        parser.error("--limit must be between 1 and 117")
    if not 0.2 <= args.delay <= 10:
        parser.error("--delay must be between 0.2 and 10")
    if not CATALOG.is_file():
        print("STOP: Missing E.G.O index:", CATALOG)
        return 2

    with CATALOG.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        missing_columns = REQUIRED - set(reader.fieldnames or [])
        if missing_columns:
            print("STOP: Missing index columns:", sorted(missing_columns))
            return 2
        rows = list(reader)
    slugs = [r["source_slug"] for r in rows]
    if len(rows) != EXPECTED_INDEX_SIZE or len(set(slugs)) != len(rows):
        print("STOP: Expected 117 unique catalog entries; got", len(rows),
              "with", len(set(slugs)), "distinct slugs")
        return 2
    rows.sort(key=lambda row: row["source_slug"])
    for entry in rows:
        parsed_url = urlparse(entry["source_url"])
        if (parsed_url.scheme != "https" or parsed_url.netloc != "limbusdeck.com"
                or not parsed_url.path.startswith("/en/database/egos/")
                or not entry["source_slug"] or "/" in entry["source_slug"]
                or "\\" in entry["source_slug"] or entry["source_slug"] in (".", "..")):
            print("STOP: Invalid catalog URL or slug:", entry["source_slug"])
            return 2

    selected = rows[:args.limit]
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    run_dir = OUTPUT_ROOT / ("run_" + stamp + "_n" + str(args.limit))
    # Never overwrite an existing result, including previous partial runs.
    run_dir.mkdir(parents=True, exist_ok=False)
    html_dir = run_dir / "html"
    json_dir = run_dir / "json"
    html_dir.mkdir()
    json_dir.mkdir()

    print("=== STEP 569: ISOLATED E.G.O STAGING COLLECTION ===", flush=True)
    print("INDEX RECORDS:", len(rows), flush=True)
    print("REQUESTED:", len(selected), flush=True)
    print("OUTPUT:", run_dir, flush=True)
    print("ORIGINAL DATASETS MODIFIED: no", flush=True)
    session = requests.Session()
    session.headers.update({"User-Agent": "LimbusDiploma academic source audit/1.0"})
    audit = []
    for number, entry in enumerate(selected, 1):
        slug = entry["source_slug"]
        row = {
            "source_slug": slug,
            "source_url": entry["source_url"],
            "http_status": "",
            "result": "",
            "issues": "",
            "warnings": "",
            "alternative_count": "",
            "source_html_sha256": "",
            "error": "",
        }
        try:
            response = session.get(entry["source_url"], timeout=(10, 30))
            row["http_status"] = str(response.status_code)
            response.raise_for_status()
            html = response.content
            parsed = parse_ego_html(html, source_url=entry["source_url"])
            result, issues = audit_record(entry, parsed)
            row["result"] = result
            row["issues"] = ";".join(issues)
            row["warnings"] = ";".join(parsed.get("extraction_warnings", []))
            row["alternative_count"] = str(len(parsed.get("alternative_skills", [])))
            row["source_html_sha256"] = parsed["source_html_sha256"]
            payload = {
                "source_slug": slug,
                "index_metadata": {
                    "display_name": entry["display_name"],
                    "sinner": entry.get("sinner"),
                    "grade": entry.get("grade"),
                    "catalog_origin": entry.get("catalog_origin"),
                },
                "collected_at_utc": datetime.now(timezone.utc).isoformat(),
                "collection_status": result,
                "collection_issues": issues,
                "parsed": parsed,
            }
            # Store the exact HTML bytes whose SHA appears in parsed provenance.
            (html_dir / (slug + ".html")).write_bytes(html)
            with (json_dir / (slug + ".json")).open("x", encoding="utf-8") as out:
                json.dump(payload, out, ensure_ascii=False, indent=2)
        except (requests.RequestException, OSError, ValueError, TypeError, KeyError) as exc:
            row["result"] = "fetch_or_parse_error"
            row["error"] = f"{type(exc).__name__}: {str(exc)[:280]}"
        audit.append(row)
        print(f"[{number:03}/{len(selected):03}] {slug}: {row['result']}"
              + (f" ({row['issues']})" if row["issues"] else ""), flush=True)
        if number < len(selected):
            time.sleep(args.delay)

    with (run_dir / "audit.csv").open("x", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(audit[0]))
        writer.writeheader()
        writer.writerows(audit)
    counts = Counter(row["result"] for row in audit)
    summary = {
        "catalog_count": len(rows),
        "requested": len(selected),
        "result_counts": dict(counts),
        "run_dir": str(run_dir),
        "target_threadspin": 4,
        "threadspin_iv_verified_by_collection": False,
        "in_game_verification_performed": False,
        "catalog_and_seed_modified": False,
        "critical_note": "HTML extraction and numeric consistency do not verify Threadspin IV",
    }
    with (run_dir / "summary.json").open("x", encoding="utf-8") as out:
        json.dump(summary, out, ensure_ascii=False, indent=2)
    print("\n=== SUMMARY ===")
    for key, value in counts.items():
        print(key.upper() + ":", value)
    print("AUDIT FILE:", run_dir / "audit.csv")
    print("SUMMARY FILE:", run_dir / "summary.json")
    print("THREADSPIN IV VERIFIED: no")
    print("FINAL STATUS: STAGED FOR REVIEW; no seed or catalog integration")
    return 0 if not counts.get("fetch_or_parse_error") else 1


if __name__ == "__main__":
    raise SystemExit(main())
