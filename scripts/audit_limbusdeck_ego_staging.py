"""Read-only audit of a completed LimbusDeck E.G.O staging collection.

Run from the project root:
    python scripts/audit_limbusdeck_ego_staging.py

This inspects the latest run_*_n117 directory. It does NOT fetch pages,
write files, integrate records into the seed, or verify Threadspin IV.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "interim" / "limbusdeck_ego_catalog_current.csv"
RUNS = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
EXPECTED = 117


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def main() -> int:
    print("=== STEP 571: READ-ONLY E.G.O STAGING AUDIT ===")
    if not CATALOG.is_file() or not RUNS.is_dir():
        print("STOP: Missing E.G.O catalog or staging directory")
        return 2

    candidates = sorted(
        (p for p in RUNS.glob("run_*_n117") if p.is_dir()),
        key=lambda p: p.name,
    )
    if not candidates:
        print("STOP: No completed run_*_n117 folder found")
        return 2
    run = candidates[-1]
    print("RUN:", run)
    print("READ ONLY: yes")

    audit_path, summary_path = run / "audit.csv", run / "summary.json"
    if not audit_path.is_file() or not summary_path.is_file():
        print("STOP: Missing audit.csv or summary.json")
        return 2
    catalog = read_csv(CATALOG)
    audit = read_csv(audit_path)
    with summary_path.open(encoding="utf-8") as stream:
        summary = json.load(stream)

    problems: list[tuple[str, str]] = []
    warning_types: Counter[str] = Counter()
    statuses: Counter[str] = Counter()
    field_counts: Counter[str] = Counter()
    alternative_names: list[str] = []
    consistency = Counter()
    catalog_map = {r["source_slug"]: r for r in catalog}
    audit_map = {r["source_slug"]: r for r in audit}

    if len(catalog) != EXPECTED or len(catalog_map) != EXPECTED:
        problems.append(("CATALOG", "Catalog does not contain 117 unique slugs"))
    if len(audit) != EXPECTED or len(audit_map) != EXPECTED:
        problems.append(("AUDIT", "Audit does not contain 117 unique slugs"))
    if set(catalog_map) != set(audit_map):
        problems.append(("AUDIT", "Audit slugs differ from catalog slugs"))
    if summary.get("requested") != EXPECTED:
        problems.append(("SUMMARY", "Summary requested count is not 117"))

    html_files = list((run / "html").glob("*.html"))
    json_files = list((run / "json").glob("*.json"))
    print("CATALOG:", len(catalog))
    print("AUDIT ROWS:", len(audit))
    print("HTML FILES:", len(html_files))
    print("JSON FILES:", len(json_files))
    if len(html_files) != EXPECTED or len(json_files) != EXPECTED:
        problems.append(("FILES", "Expected exactly 117 HTML and 117 JSON files"))

    for slug in sorted(set(catalog_map) & set(audit_map)):
        row = audit_map[slug]
        statuses[row.get("result", "<missing>")] += 1
        if row.get("result") != "basic_structure_pass":
            problems.append((slug, "Collection status: " + str(row.get("result"))))
        html_path = run / "html" / (slug + ".html")
        json_path = run / "json" / (slug + ".json")
        if not html_path.is_file() or not json_path.is_file():
            problems.append((slug, "HTML or JSON missing"))
            continue
        try:
            with json_path.open(encoding="utf-8") as stream:
                item = json.load(stream)
        except (OSError, UnicodeError, ValueError) as exc:
            problems.append((slug, "Invalid JSON: " + type(exc).__name__))
            continue
        parsed = item.get("parsed") or {}
        actual_sha = hashlib.sha256(html_path.read_bytes()).hexdigest()
        if actual_sha != parsed.get("source_html_sha256") or actual_sha != row.get("source_html_sha256"):
            problems.append((slug, "Source HTML SHA-256 mismatch"))
        if item.get("source_slug") != slug:
            problems.append((slug, "Stored slug does not match filename"))
        if parsed.get("source_url") != catalog_map[slug].get("source_url"):
            problems.append((slug, "Stored source URL mismatch"))
        if parsed.get("display_name") != catalog_map[slug].get("display_name"):
            problems.append((slug, "Stored display name mismatch"))

        awakening = parsed.get("awakening") or {}
        corrosion = parsed.get("corrosion") or {}
        passive = parsed.get("passive") or {}
        alternatives = parsed.get("alternative_skills") or []
        if awakening.get("name") and awakening.get("description_raw"):
            field_counts["awakening_text"] += 1
        if passive.get("name") and passive.get("description_raw"):
            field_counts["passive_text"] += 1
        if corrosion.get("extraction_status") == "absent_in_source":
            field_counts["corrosion_absent_in_html"] += 1
        elif corrosion.get("name") and corrosion.get("description_raw"):
            field_counts["corrosion_text"] += 1
        if parsed.get("sanity_display") is not None:
            field_counts["sanity_present"] += 1
            if parsed["sanity_display"].get("second_value") is None:
                field_counts["sanity_single_value"] += 1
        if len(parsed.get("resistance_display") or {}) == 7:
            field_counts["seven_resistances"] += 1
        if parsed.get("resource_cost"):
            field_counts["resource_cost"] += 1
        if alternatives:
            field_counts["ego_with_alternatives"] += 1
        for alt in alternatives:
            field_counts["alternative_skill_count"] += 1
            if alt.get("extraction_status") == "pending_review":
                field_counts["alternatives_pending_review"] += 1
                alternative_names.append(f"{slug}: {alt.get('name')}")

        for kind, skill in (("awakening", awakening), ("corrosion", corrosion)):
            num = skill.get("numeric") or {}
            if num:
                field_counts[kind + "_numeric"] += 1
                match = num.get("power_formula_matches_display")
                consistency[f"{kind}_{match}"] += 1
                if match is False or match is None:
                    problems.append((slug, kind + " numeric consistency not confirmed"))
        for warning in parsed.get("extraction_warnings") or []:
            warning_types[str(warning).split(":", 1)[0]] += 1
        standard = parsed.get("source_standard") or {}
        if standard.get("threadspin_iv_verified") is not False:
            problems.append((slug, "Unexpected Threadspin verification flag"))
        if parsed.get("mechanics_verified") is not False:
            problems.append((slug, "Unexpected gameplay verification flag"))

    print("\n=== COLLECTION STATUSES ===")
    for key, value in sorted(statuses.items()):
        print(f"{key}: {value}")
    print("\n=== EXTRACTED FIELD COVERAGE ===")
    for key in (
        "awakening_text", "awakening_numeric", "corrosion_text",
        "corrosion_numeric", "corrosion_absent_in_html", "passive_text",
        "resource_cost", "sanity_present", "sanity_single_value",
        "seven_resistances", "ego_with_alternatives", "alternative_skill_count",
        "alternatives_pending_review",
    ):
        print(f"{key}: {field_counts[key]}")
    print("\n=== POWER ARITHMETIC ===")
    for key, value in sorted(consistency.items()):
        print(f"{key}: {value}")
    print("\n=== SOURCE WARNINGS (NOT ALWAYS ERRORS) ===")
    for key, value in warning_types.most_common():
        print(f"{key}: {value}")
    print("\n=== ALTERNATIVE SKILLS PENDING REVIEW (first 15) ===")
    for name in alternative_names[:15]:
        print("-", name)
    if len(alternative_names) > 15:
        print("... remaining:", len(alternative_names) - 15)
    print("\n=== INTEGRITY PROBLEMS (first 20) ===")
    for slug, message in problems[:20]:
        print(f"- {slug}: {message}")
    print("INTEGRITY PROBLEM COUNT:", len(problems))
    print("THREADSPIN IV INDEPENDENTLY VERIFIED: no")
    print("DATASETS MODIFIED: no")
    print("FILES CREATED: no")
    print("FINAL:", "INTEGRITY PASS; SEMANTIC REVIEW PENDING" if not problems else "INTEGRITY REVIEW REQUIRED")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
