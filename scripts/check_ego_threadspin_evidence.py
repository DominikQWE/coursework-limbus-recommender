"""Step 572: read-only evidence scan for E.G.O Threadspin standard.

Scan the latest complete 117-page E.G.O staging snapshot locally.
Do not update the seed/catalog, parser, or stored snapshots.
Run from the project root:
    python scripts/check_ego_threadspin_evidence.py

This script searches for explicit mentions. Absence of mentions is NOT proof
that the source uses or does not use Threadspin IV.
"""

from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "interim" / "limbusdeck_ego_catalog_current.csv"
RUNS = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
EXPECTED = 117

# Keep matches conservative. 'IV' alone, 'level', and generic 'tier' are
# intentionally excluded: they frequently describe unrelated game elements.
TERMS = {
    "threadspin": re.compile(r"thread[\s-]*spin(?:ning)?", re.I),
    "threadspin_tier": re.compile(r"thread[\s-]*spin(?:ning)?[^.\n]{0,50}\b(?:iv|4|tier\s*4)\b", re.I),
    "threadspin_4_first": re.compile(r"\b(?:iv|4|tier\s*4)\b[^.\n]{0,50}thread[\s-]*spin(?:ning)?", re.I),
}


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def short_snippet(content: str, match: re.Match[str], span: int = 95) -> str:
    first = max(0, match.start() - span)
    last = min(len(content), match.end() + span)
    return " ".join(content[first:last].split())[:240]


def main() -> int:
    print("=== STEP 572: THREADSPIN SOURCE EVIDENCE SCAN ===")
    candidates = sorted(p for p in RUNS.glob("run_*_n117") if p.is_dir())
    if not CATALOG.is_file() or not candidates:
        print("STOP: Catalog or full staging run is missing")
        return 2
    run = candidates[-1]
    print("RUN:", run)
    print("READ ONLY: yes; NO NETWORK REQUESTS")
    catalog = read_rows(CATALOG)
    if len(catalog) != EXPECTED or len({x["source_slug"] for x in catalog}) != EXPECTED:
        print("STOP: Catalog is not 117 unique rows")
        return 2
    counts = Counter()
    visible_hits: list[tuple[str, str]] = []
    script_hits: list[tuple[str, str]] = []
    raw_only_hits: list[tuple[str, str]] = []
    exact_candidates: list[str] = []
    invalid: list[str] = []

    for row in catalog:
        slug = row["source_slug"]
        html_path = run / "html" / (slug + ".html")
        json_path = run / "json" / (slug + ".json")
        if not html_path.is_file() or not json_path.is_file():
            invalid.append(slug + ": missing HTML/JSON")
            continue
        try:
            raw = html_path.read_text(encoding="utf-8")
            data = json.loads(json_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            invalid.append(slug + ": " + type(exc).__name__)
            continue
        if data.get("source_slug") != slug:
            invalid.append(slug + ": mismatched JSON slug")
            continue
        counts["pages_read"] += 1
        soup = BeautifulSoup(raw, "html.parser")
        for node in soup(["script", "style", "noscript", "svg"]):
            node.decompose()
        visible = soup.get_text(" ", strip=True)
        scripts_soup = BeautifulSoup(raw, "html.parser")
        inline = "\n".join(tag.string or tag.get_text() for tag in scripts_soup.select("script") if not tag.get("src"))
        # React/Next.js can escape strings; this is only a keyword scan,
        # not an attempt to interpret embedded state or verify a game version.
        visible_match = TERMS["threadspin"].search(visible)
        inline_match = TERMS["threadspin"].search(inline)
        raw_match = TERMS["threadspin"].search(raw)
        if visible_match:
            counts["visible_keyword_pages"] += 1
            visible_hits.append((slug, short_snippet(visible, visible_match)))
        if inline_match:
            counts["inline_script_keyword_pages"] += 1
            script_hits.append((slug, short_snippet(inline, inline_match)))
        if raw_match and not visible_match and not inline_match:
            counts["other_html_keyword_pages"] += 1
            raw_only_hits.append((slug, short_snippet(raw, raw_match)))
        if (TERMS["threadspin_tier"].search(visible)
                or TERMS["threadspin_4_first"].search(visible)):
            counts["visible_iv_phrase_candidates"] += 1
            exact_candidates.append(slug)

    print("\n=== COVERAGE ===")
    print("CATALOG ENTRIES:", len(catalog))
    print("HTML/JSON PAIRS READ:", counts["pages_read"])
    print("INVALID OR MISSING:", len(invalid))
    print("\n=== EXPLICIT SOURCE MENTIONS ===")
    print("PAGES WITH THREADSPIN KEYWORD IN VISIBLE TEXT:", counts["visible_keyword_pages"])
    print("PAGES WITH THREADSPIN KEYWORD IN INLINE SCRIPTS:", counts["inline_script_keyword_pages"])
    print("PAGES WITH KEYWORD ONLY ELSEWHERE IN HTML:", counts["other_html_keyword_pages"])
    print("VISIBLE THREADSPIN IV PHRASE CANDIDATES:", counts["visible_iv_phrase_candidates"])
    for title, hits in (
        ("VISIBLE EXAMPLES", visible_hits),
        ("SCRIPT EXAMPLES", script_hits),
        ("OTHER HTML EXAMPLES", raw_only_hits),
    ):
        print("\n=== " + title + " (UP TO 5) ===")
        for slug, snippet in hits[:5]:
            print(slug, "::", snippet)
    print("\nVISIBLE IV CANDIDATE SLUGS (UP TO 20):", exact_candidates[:20])
    for problem in invalid[:15]:
        print("ERROR:", problem)
    if invalid:
        print("FINAL: INPUT REVIEW REQUIRED; NO FILES MODIFIED")
        return 1
    print("\nFINAL: EVIDENCE SCAN COMPLETE; NOT A THREADSPIN IV VERIFICATION")
    print("Interpretation: missing visible evidence means UNKNOWN, not IV or non-IV.")
    print("FILES CREATED OR MODIFIED: none")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
