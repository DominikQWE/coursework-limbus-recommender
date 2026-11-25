"""Step 576: read-only visual-asset discovery in saved LimbusDeck snapshots.

Run from the LimbusDiploma/main project root:
    python scripts/audit_limbusdeck_visual_assets.py

This is a *sample audit*, not an asset downloader or a final asset registry.
No network access, file writes, seed edits, or guessed asset URLs.
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit, parse_qs

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
EGO_RUNS = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
IDENTITY_HTML = ROOT / "data" / "external" / "limbusdeck" / "html"
IDENTITY_JSON = ROOT / "data" / "interim" / "limbusdeck_batch"
IMG_EXT = (".png", ".jpg", ".jpeg", ".webp", ".svg", ".avif", ".gif")
URL_CSS = re.compile(r"url\(\s*['\"]?([^'\")]+)", re.IGNORECASE)


def latest_ego_run() -> Path | None:
    if not EGO_RUNS.is_dir():
        return None
    valid = sorted((p for p in EGO_RUNS.glob("run_*_n117")
                    if p.is_dir() and (p / "html").is_dir()), reverse=True)
    return valid[0] if valid else None


def normalize_ref(value: str, base: str) -> str | None:
    """Return observed HTTP(S) URL only. Do not fetch or fabricate."""
    value = (value or "").strip()
    if not value or value.startswith(("data:", "blob:", "javascript:", "#")):
        return None
    result = urljoin(base, value)
    parts = urlsplit(result)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    return result


def role_hint(url: str, context: str) -> str:
    text = (urlsplit(url).path + " " + context).lower()
    if any(t in text for t in ("sin-icon", "sin_icon", "sin-affinity", "sin_affinity")):
        return "sin_icon_candidate"
    if any(t in text for t in ("status-icon", "status_icon", "buff-icon", "buff_icon")):
        return "status_icon_candidate"
    if any(t in text for t in ("skill-icon", "skill_icon")):
        return "skill_icon_candidate"
    if "portrait" in text:
        return "portrait_candidate"
    if any(t in text for t in ("ego", "identity", "card", "thumbnail", "thumb")):
        return "card_or_art_candidate"
    return "unclassified_image_candidate"


def extract_html(path: Path, base: str) -> dict:
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    found: dict[str, set[str]] = {}
    raw_occurrences = Counter()
    svg_inline = len(soup.select("svg"))

    def offer(raw: str | None, method: str, context: str = "") -> None:
        if not raw:
            return
        url = normalize_ref(raw, base)
        if not url:
            return
        # hrefs that point to pages are not image assets.
        if method == "preload" and not any(urlsplit(url).path.lower().endswith(x) for x in IMG_EXT):
            return
        found.setdefault(url, set()).add(method + (":" + context[:70] if context else ""))
        raw_occurrences[method] += 1

    for img in soup.select("img"):
        ctx = " ".join(filter(None, [img.get("alt"), img.get("class") and " ".join(img.get("class")), img.get("aria-label")]))
        for key in ("src", "data-src", "data-original", "data-lazy-src"):
            offer(img.get(key), "img." + key, ctx)
        for key in ("srcset", "data-srcset"):
            for item in (img.get(key) or "").split(","):
                offer(item.strip().split(" ")[0], "img." + key, ctx)

    for source in soup.select("picture source"):
        for item in (source.get("srcset") or "").split(","):
            offer(item.strip().split(" ")[0], "picture.srcset")

    for meta in soup.select('meta[property="og:image"], meta[name="twitter:image"], meta[property="twitter:image"]'):
        offer(meta.get("content"), "meta:image")

    for link in soup.select('link[rel="preload"], link[rel="image_src"]'):
        if link.get("as") == "image" or "image_src" in (link.get("rel") or []):
            offer(link.get("href"), "preload")

    for tag in soup.select("[style]"):
        for raw in URL_CSS.findall(tag.get("style") or ""):
            offer(raw, "style:url", " ".join(tag.get("class") or []))

    roles = Counter()
    for url, contexts in found.items():
        roles[role_hint(url, " ".join(contexts))] += 1
    return {
        "unique_candidate_urls": len(found),
        "inline_svg_elements": svg_inline,
        "discovery_methods": raw_occurrences,
        "role_hints": roles,
        "examples": sorted(found.items(), key=lambda item: item[0])[:5],
        "all_urls": set(found),
    }


def inspect_identity_json(path: Path) -> list[tuple[str, str]]:
    """Search explicit image-looking fields, not arbitrary text descriptions."""
    try:
        obj = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        return []
    hits: list[tuple[str, str]] = []

    def walk(node, loc: str, depth: int = 0) -> None:
        if depth > 8 or len(hits) >= 30:
            return
        if isinstance(node, dict):
            for k, v in node.items():
                key = str(k)
                if isinstance(v, str) and any(term in key.lower() for term in (
                    "image", "img", "art", "icon", "portrait", "thumbnail", "sprite")):
                    if v.strip().startswith(("https://", "http://", "/")):
                        hits.append((loc + "." + key, v[:180]))
                elif isinstance(v, (dict, list)):
                    walk(v, loc + "." + key, depth + 1)
        elif isinstance(node, list):
            for i, v in enumerate(node[:30]):
                walk(v, loc + f"[{i}]", depth + 1)

    walk(obj, "$")
    return hits


def sample_files(paths: list[Path], sample_count: int) -> list[Path]:
    if len(paths) <= sample_count:
        return paths
    # Evenly span alphabetical range; reproducible, no randomness.
    return [paths[(i * (len(paths) - 1)) // (sample_count - 1)]
            for i in range(sample_count)] if sample_count > 1 else paths[:1]


def audit_group(label: str, paths: list[Path], count: int, base_for) -> None:
    print(f"\n=== {label} ===")
    print("FILES AVAILABLE:", len(paths))
    selected = sample_files(sorted(paths, key=lambda p: p.name), count)
    print("FILES SAMPLED:", len(selected))
    if not selected:
        print("STATUS: NOT AVAILABLE LOCALLY; no assumption about missing website assets")
        return
    total_urls: set[str] = set()
    total_svg = 0
    method_total = Counter()
    role_total = Counter()
    failures = 0
    for path in selected:
        try:
            result = extract_html(path, base_for(path))
        except (OSError, UnicodeError, ValueError) as exc:
            failures += 1
            print("ERROR:", path.name, type(exc).__name__, str(exc)[:100])
            continue
        total_urls.update(result["all_urls"])
        total_svg += result["inline_svg_elements"]
        method_total.update(result["discovery_methods"])
        role_total.update(result["role_hints"])
        print(f"- {path.name}: image_url_candidates={result['unique_candidate_urls']}, "
              f"inline_svg={result['inline_svg_elements']}")
        for url, methods in result["examples"][:2]:
            print("    EXAMPLE:", url[:180], "METHOD:", "; ".join(sorted(methods))[:110])
    print("SAMPLE UNIQUE URLS (deduplicated):", len(total_urls))
    print("INLINE SVG ELEMENTS IN SAMPLE:", total_svg)
    print("DISCOVERY METHODS:", dict(sorted(method_total.items())))
    print("HEURISTIC ROLE CANDIDATES:", dict(sorted(role_total.items())))
    print("HTML READ ERRORS:", failures)
    print("IMPORTANT: role labels are guesses; URLs are NOT download/usage verified")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--sample", type=int, default=5, help="HTML files per category, 1..20")
    args = ap.parse_args()
    if not 1 <= args.sample <= 20:
        ap.error("--sample must be between 1 and 20")
    print("=== STEP 576: VISUAL ASSET SOURCE AUDIT ===")
    print("MODE: READ ONLY; NO NETWORK; NO FILES CREATED OR MODIFIED")
    print("PROJECT ROOT:", ROOT)
    run = latest_ego_run()
    if run:
        print("E.G.O STAGING:", run)
        ego_files = list((run / "html").glob("*.html"))
        audit_group("E.G.O SAVED HTML", ego_files, args.sample,
                    lambda p: "https://limbusdeck.com/en/database/egos/" + p.stem)
    else:
        print("E.G.O: no local full staging run_n117 found")
        ego_files = []

    identity_html = list(IDENTITY_HTML.rglob("*.html")) if IDENTITY_HTML.is_dir() else []
    audit_group("IDENTITY SAVED HTML (ARCHIVED SNAPSHOTS)", identity_html,
                args.sample, lambda p: "https://limbusdeck.com/en/database/identities/" + p.stem)

    identity_json = sorted(IDENTITY_JSON.glob("*.json")) if IDENTITY_JSON.is_dir() else []
    print("\n=== IDENTITY JSON IMAGE FIELD PROBE ===")
    print("FILES AVAILABLE:", len(identity_json))
    sample = sample_files(identity_json, args.sample)
    print("FILES SAMPLED:", len(sample))
    for file in sample:
        hits = inspect_identity_json(file)
        print(f"- {file.name}: image-looking fields={len(hits)}")
        for field, url in hits[:2]:
            print("    FIELD:", field, "VALUE:", url)
    print("\nFINAL: DISCOVERY ONLY; no asset downloads, no rights verification")
    if not ego_files and not identity_html and not identity_json:
        print("STATUS: NO EXPECTED LOCAL SOURCES FOUND")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
