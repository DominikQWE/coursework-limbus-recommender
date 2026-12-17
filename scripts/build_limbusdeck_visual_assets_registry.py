"""Step 577: build an isolated visual URL registry from SAVED LimbusDeck HTML.

Run from LimbusDiploma/main:
    python scripts/build_limbusdeck_visual_assets_registry.py

No HTTP requests, no downloaded images and no existing seed/catalog edits.
Only one output CSV in data/interim. URLs are OBSERVED, not validated.
"""
from __future__ import annotations

import argparse
import csv
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlsplit

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
EGO_RUNS = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
IDENTITY_HTML = ROOT / "data" / "external" / "limbusdeck" / "html"
DEFAULT_OUTPUT = ROOT / "data" / "interim" / "visual_assets_registry.csv"
EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".svg", ".avif", ".gif"}
COLUMNS = [
    "entity_type", "entity_key", "asset_url", "asset_role_candidate",
    "asset_variant", "image_format_hint", "image_alt", "discovery_methods",
    "source_page_url", "source_html_path", "source_site",
    "availability_status", "local_path", "sha256", "usage_rights_status",
    "review_status", "registry_created_at_utc",
]


def full_run() -> Path | None:
    if not EGO_RUNS.is_dir():
        return None
    runs = sorted(
        (p for p in EGO_RUNS.glob("run_*_n117") if p.is_dir() and (p / "html").is_dir()),
        reverse=True,
    )
    return runs[0] if runs else None


def absolute_image_url(raw: str, base: str) -> str | None:
    raw = (raw or "").strip()
    if not raw or raw.startswith(("data:", "blob:", "javascript:", "#")):
        return None
    url = urljoin(base, raw)
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return None
    if Path(parts.path.lower()).suffix not in EXTENSIONS:
        return None
    return url


def classify(url: str, entity_type: str) -> tuple[str, str]:
    """Classify ONLY using URL paths; not an assertion about the actual image."""
    p = urlsplit(url).path.lower()
    bits = p.split("/")
    if "/identities/" in p and entity_type == "identity":
        if "full-uptied" in bits:
            return "identity_illustration_candidate", "full-uptied"
        if "full-md" in bits:
            return "identity_illustration_candidate", "full-md"
        if "full-sm" in bits:
            return "identity_illustration_candidate", "full-sm"
        return "identity_visual_candidate", "other"
    if "/egos/" in p and entity_type == "ego":
        if "full-md" in bits:
            return "ego_illustration_candidate", "full-md"
        if "full-sm" in bits:
            return "ego_illustration_candidate", "full-sm"
        return "ego_visual_candidate", "other"
    if any(t in p for t in ("/status/", "/statuses/", "status-icon")):
        return "status_icon_candidate", "unknown"
    if any(t in p for t in ("/skills/", "skill-icon")):
        return "skill_icon_candidate", "unknown"
    if any(t in p for t in ("/sins/", "sin-icon", "sin-affinity")):
        return "sin_icon_candidate", "unknown"
    return "unclassified_image_candidate", "unknown"


def srcset_urls(srcset: str):
    # srcset observed in archived source uses simple comma separated URLs.
    # Do not reconstruct missing sizes or invent URLs.
    for part in (srcset or "").split(","):
        split = part.strip().split()
        if split:
            yield split[0]


def inspect_page(path: Path, kind: str, page_url: str, at: str) -> list[dict]:
    soup = BeautifulSoup(path.read_bytes(), "html.parser")
    seen: dict[str, dict] = {}

    def add(raw: str | None, method: str, alt: str = "") -> None:
        url = absolute_image_url(raw or "", page_url)
        if url is None:
            return
        if url not in seen:
            role, variant = classify(url, kind)
            seen[url] = {
                "entity_type": kind,
                "entity_key": path.stem,
                "asset_url": url,
                "asset_role_candidate": role,
                "asset_variant": variant,
                "image_format_hint": Path(urlsplit(url).path).suffix.lower().lstrip("."),
                "image_alt": (alt or "").strip()[:240],
                "discovery_methods": set(),
                "source_page_url": page_url,
                "source_html_path": path.relative_to(ROOT).as_posix(),
                "source_site": "limbusdeck.com",
                "availability_status": "not_checked",
                "local_path": "",
                "sha256": "",
                "usage_rights_status": "not_reviewed",
                "review_status": "pending_review",
                "registry_created_at_utc": at,
            }
        seen[url]["discovery_methods"].add(method)
        if alt and not seen[url]["image_alt"]:
            seen[url]["image_alt"] = alt.strip()[:240]

    for img in soup.select("img"):
        alt = img.get("alt") or ""
        for k in ("src", "data-src", "data-original", "data-lazy-src"):
            add(img.get(k), f"img.{k}", alt)
        for k in ("srcset", "data-srcset"):
            for u in srcset_urls(img.get(k) or ""):
                add(u, f"img.{k}", alt)
    for source in soup.select("picture source"):
        for u in srcset_urls(source.get("srcset") or ""):
            add(u, "picture.srcset")
    for meta in soup.select('meta[property="og:image"],meta[name="twitter:image"],meta[property="twitter:image"]'):
        add(meta.get("content"), "meta:image")
    for link in soup.select('link[rel="preload"],link[rel="image_src"]'):
        if link.get("as") == "image" or "image_src" in (link.get("rel") or []):
            add(link.get("href"), "link:image")
    for tag in soup.select("[style]"):
        for u in re.findall(r"url\(\s*['\"]?([^'\")]+)", tag.get("style") or "", re.I):
            add(u, "style:url")

    records = []
    for entry in seen.values():
        entry["discovery_methods"] = ";".join(sorted(entry["discovery_methods"]))
        records.append(entry)
    return records


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--output", type=Path, default=DEFAULT_OUTPUT,
                    help="New CSV path; existing file is never overwritten")
    args = ap.parse_args()
    out = args.output.resolve()
    print("=== STEP 577: LOCAL VISUAL ASSET REGISTRY ===")
    print("NETWORK: disabled by design; IMAGE DOWNLOADS: none")
    print("ORIGINAL DATASETS MODIFIED: no")
    print("OUTPUT:", out)
    if out.exists():
        print("STOP: output already exists; refusing overwrite")
        return 2
    if out.parent != (ROOT / "data" / "interim").resolve():
        print("STOP: output must be inside data/interim to keep changes isolated")
        return 2

    run = full_run()
    if run is None:
        print("STOP: complete E.G.O staging run_n117 not found")
        return 2
    egos = sorted((run / "html").glob("*.html"))
    ids = sorted(IDENTITY_HTML.rglob("*.html")) if IDENTITY_HTML.is_dir() else []
    print("E.G.O HTML FOUND:", len(egos))
    print("IDENTITY HTML FOUND:", len(ids))
    if len(egos) != 117 or not ids:
        print("STOP: expected 117 E.G.O HTML files and existing Identity HTML snapshots")
        return 2

    at = datetime.now(timezone.utc).isoformat(timespec="seconds")
    records: list[dict] = []
    errors: list[str] = []
    for kind, paths in (("ego", egos), ("identity", ids)):
        for path in paths:
            page_url = ("https://limbusdeck.com/en/database/egos/" if kind == "ego"
                        else "https://limbusdeck.com/en/database/identities/") + path.stem
            try:
                records.extend(inspect_page(path, kind, page_url, at))
            except (OSError, ValueError, UnicodeError) as e:
                errors.append(f"{kind}/{path.name}: {type(e).__name__}: {str(e)[:100]}")
    if errors:
        print("STOP: page read errors; output not created:", len(errors))
        for err in errors[:15]:
            print(" -", err)
        return 2

    records.sort(key=lambda r: (r["entity_type"], r["entity_key"], r["asset_url"]))
    # No guessed URLs: every URL must have been observed in a saved HTML source.
    counts = Counter(r["entity_type"] for r in records)
    role_counts = Counter(r["asset_role_candidate"] for r in records)
    entity_counts = {k: len({r["entity_key"] for r in records if r["entity_type"] == k})
                     for k in ("ego", "identity")}
    if not records:
        print("STOP: no image URLs observed; output not created")
        return 2
    with out.open("x", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(records)
    print("\n=== SUMMARY ===")
    print("TOTAL URL RECORDS:", len(records))
    print("E.G.O URL RECORDS:", counts["ego"])
    print("IDENTITY URL RECORDS:", counts["identity"])
    print("E.G.O WITH URLS:", entity_counts["ego"], "/", len(egos))
    print("IDENTITY SNAPSHOTS WITH URLS:", entity_counts["identity"], "/", len(ids))
    print("ROLE CANDIDATES:", dict(sorted(role_counts.items())))
    print("HTML READ ERRORS: 0")
    print("IMAGE URL ACCESS CHECK: not performed")
    print("COPYRIGHT/USAGE RIGHTS CHECK: not performed")
    print("FINAL: REGISTRY CREATED; image URLs and role labels PENDING REVIEW")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
