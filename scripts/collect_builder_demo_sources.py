"""Collect a local, demo-only cache from the three actual builder rosters."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
import csv
import json
import re

import requests
from bs4 import BeautifulSoup

from src.recommender import team_mechanical_analysis as analysis


RUN = analysis.INTERIM / "builder_demo/run_20261125_predefense"
REGISTRY = analysis.INTERIM / "visual_assets_registry.csv"
WIKI = "https://limbuscompany.wiki.gg/wiki/"
PROFILES = ("poise", "bleed", "burn")
ICONS = {
    **{f"sin-{name.lower()}": (f"LcbSin{name}.png", f"{name}.png") for name in
       ("Wrath", "Lust", "Sloth", "Gluttony", "Gloom", "Pride", "Envy")},
    **{f"type-{name.lower()}": (f"{name}.png",) for name in ("Slash", "Pierce", "Blunt")},
    "type-guard": ("SkillGuard.png", "Guard.png"), "type-evade": ("SkillEvade.png", "Evade.png"),
    "type-counter": ("SkillCounter.png", "Counter.png"), "type-defense": ("SkillGuard.png", "Guard.png"),
    **{f"status-{name.lower()}": (f"{name}.png",) for name in
       ("Poise", "Bleed", "Burn", "Charge", "Sinking", "Rupture", "Tremor")},
}
WIKI_TITLES = {
    "92-faust": "9:2 Faust",
    "blade-of-the-house-of-spiders-ryoshu": "Blade of the House of Spiders Ryōshū",
}
ASSET_FIELDS = ("entity_type", "entity_id", "source_url", "source_page_url", "local_path", "sha256",
                "source_name", "usage_status", "availability")
USAGE = "local_predefense_only"
HEADERS = {"User-Agent": "LimbusDiploma/1.0 (local academic demonstration source check)"}


def cache(source, path, *, allowed_hosts, limit=6_000_000, expected_sha256=None):
    if urlsplit(source).scheme != "https" or urlsplit(source).hostname not in allowed_hosts:
        raise ValueError("Unapproved source origin")
    if path.is_file():
        content = path.read_bytes()
        if expected_sha256 and sha256(content).hexdigest() != expected_sha256:
            raise ValueError("Cached file differs from the registry hash")
        return content
    with requests.get(source, headers=HEADERS, timeout=(8, 15), stream=True) as reply:
        reply.raise_for_status()
        if urlsplit(reply.url).hostname not in allowed_hosts:
            raise ValueError("Source redirected to an unrelated host")
        content = bytearray()
        for chunk in reply.iter_content(65_536):
            content.extend(chunk)
            if len(content) > limit:
                raise ValueError("Source exceeds size limit")
    if expected_sha256 and sha256(content).hexdigest() != expected_sha256:
        raise ValueError("Source bytes differ from the registry hash")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return bytes(content)


def collect_rosters(endpoint):
    entities, rosters = {}, {}
    for profile in PROFILES:
        example = profile == "poise"
        reply = requests.post(f"{endpoint}/builder/build", timeout=35, json={
            "profile_id": profile, "example": example, "mechanical_support": not example,
        })
        reply.raise_for_status()
        team = reply.json()
        roster = {}
        for role, members in team["roster"].items():
            roster[role] = [member["source_slug"] for member in members]
            for member in members:
                slug = member["source_slug"]
                proof = team["evidence"]["identities"][slug]
                entities["identity", slug] = {"name": member["name"], "page_url": member["source_url"],
                    "staging_file": proof["staging_file"], "staging_sha256": proof["staging_sha256"],
                    "html_sha256": (proof["source_snapshot"] or {}).get("sha256")}
        roster["ego"] = []
        for slug, proof in team["ego"]["threadspin_evidence"].items():
            source = proof["snapshot"]
            roster["ego"].append(slug)
            entities["ego", slug] = {"name": proof["display_name"], "page_url": source["source_url"],
                "staging_file": source["json_path"], "html_sha256": source["source_html_sha256"]}
        rosters[profile] = roster
    return entities, rosters


def portrait_sources(entities):
    archive = analysis._csv_rows(analysis.ROOT / REGISTRY)
    variants = ("full-sm", "full-md", "full-uptied", "other")
    for (kind, slug), entry in sorted(entities.items()):
        matching = []
        for row in archive:
            url = urlsplit(row["asset_url"])
            category = "identities" if kind == "identity" else "egos"
            if (row["entity_type"] == kind and row["entity_key"] == slug
                    and row["source_page_url"] == entry["page_url"]
                    and url.scheme == "https" and url.hostname == "assets.limbusdeck.com"
                    and url.path.startswith(f"/{category}/") and unquote(url.path).endswith(f"/{slug}.webp")
                    and row["asset_variant"] in variants):
                matching.append(row)
        selected = min(matching, key=lambda row: variants.index(row["asset_variant"]), default=None)
        yield kind, slug, selected and selected["asset_url"], entry["page_url"], "LimbusDeck"


def fetch_asset(spec, output):
    kind, slug, url, page, name = spec
    record = dict(entity_type=kind, entity_id=slug, source_url=url, source_page_url=page,
                  source_name=name, usage_status=USAGE, local_path=None, sha256=None, availability="unavailable")
    if not url:
        return record
    suffix = ".webp" if kind != "icon" else ".png"
    path = output / "cache/assets" / kind / f"{slug}{suffix}"
    try:
        content = cache(url, path, allowed_hosts={urlsplit(url).hostname}, limit=2_000_000)
        if not (content[:8] == b"\x89PNG\r\n\x1a\n" if kind == "icon" else content[:4] == b"RIFF" and content[8:12] == b"WEBP"):
            raise ValueError("Unexpected image format")
    except (requests.RequestException, ValueError) as error:
        print(f"Asset unavailable {kind}/{slug}: {error}", flush=True)
        return record
    return {**record, "local_path": path.relative_to(analysis.ROOT).as_posix(),
            "sha256": sha256(content).hexdigest(), "availability": "downloaded"}


def wiki_page(kind, slug, title, output):
    url = WIKI + quote(title.replace(" ", "_"), safe="')(")
    path = output / "cache/wiki" / f"{kind}-{slug}.html"
    try:
        content = cache(url, path, allowed_hosts={"limbuscompany.wiki.gg"})
    except (requests.RequestException, ValueError) as error:
        print(f"wiki.gg unavailable {kind}/{slug}: {error}", flush=True)
        return {"url": url, "path": None, "sha256": None}
    return {"url": url, "path": path.relative_to(analysis.ROOT).as_posix(), "sha256": sha256(content).hexdigest()}


def icon_sources(wiki_pages):
    candidates = {}
    names = {label for aliases in ICONS.values() for label in aliases}
    for source in wiki_pages:
        if not source["path"]:
            continue
        html = (analysis.ROOT / source["path"]).read_bytes()
        for img in BeautifulSoup(html, "html.parser").find_all("img", alt=lambda alt: alt in names):
            url = urljoin(source["url"], img.get("src", ""))
            parts = urlsplit(url)
            if parts.hostname == "limbuscompany.wiki.gg" and parts.path.startswith("/images/") and parts.path.endswith(".png"):
                candidates.setdefault(img["alt"], (url, source["url"]))
        if names <= candidates.keys():
            break
    for slug, alternatives in ICONS.items():
        url, page = next((candidates[name] for name in alternatives if name in candidates), (None, None))
        yield "icon", slug, url, page, "Limbus Company Wiki (wiki.gg)"


def restore_images(output):
    files = analysis._csv_rows(output / "assets.csv")
    rows = [row for row in files if row["availability"] == "downloaded" and row["usage_status"] == USAGE]
    for row in rows:
        kind, slug = row["entity_type"], row["entity_id"]
        if kind not in {"identity", "ego", "icon"}:
            raise ValueError(f"Unexpected registry asset type: {kind}")
        expected = ".png" if kind == "icon" else ".webp"
        path = (analysis.ROOT / row["local_path"]).resolve()
        if path.parent != output / "cache/assets" / kind or path.stem != slug or path.suffix != expected:
            raise ValueError(f"Unexpected registry path for {kind}/{slug}")
        if not re.fullmatch(r"[a-f0-9]{64}", row["sha256"]):
            raise ValueError(f"Missing or invalid SHA-256 for {kind}/{slug}")
        host = "limbuscompany.wiki.gg" if kind == "icon" else "assets.limbusdeck.com"
        cache(row["source_url"], path, allowed_hosts={host}, limit=2_000_000, expected_sha256=row["sha256"])
    print(f"Local assets checked: {len(rows)}", flush=True)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--endpoint", default="http://127.0.0.1:8767")
    parser.add_argument("--output", type=Path, default=RUN)
    parser.add_argument("--restore-images", action="store_true", help="Restore only the images pinned by an existing run")
    args = parser.parse_args()
    if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d+", args.endpoint):
        parser.error("Pass the loopback builder server")
    output = (analysis.ROOT / args.output).resolve()
    if not output.is_relative_to(analysis.ROOT / analysis.INTERIM / "builder_demo"):
        parser.error("Pass a run directory under data/interim/builder_demo")
    if args.restore_images:
        restore_images(output)
        return
    if output.exists():
        parser.error("Pass a new run directory under data/interim/builder_demo")
    entities, rosters = collect_rosters(args.endpoint)
    output.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        art = [pool.submit(fetch_asset, spec, output) for spec in portrait_sources(entities)]
        wiki = {(kind, slug): pool.submit(wiki_page, kind, slug, WIKI_TITLES.get(slug, entry["name"]), output)
                for (kind, slug), entry in sorted(entities.items())}
        general = [pool.submit(wiki_page, "reference", slug, title, output) for slug, title in
                   (("skills", "Skills"), ("sin", "Sin"), ("statuses", "Status Effects"))]
        records = {f"{kind}/{slug}": {**entities[kind, slug], "wiki": job.result()}
                   for (kind, slug), job in wiki.items()}
        icon_pages = [job.result() for job in general] + [entry["wiki"] for entry in records.values()]
        icons = [pool.submit(fetch_asset, spec, output) for spec in icon_sources(icon_pages)]
        assets = [job.result() for job in art + icons]
    with (output / "assets.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=ASSET_FIELDS)
        writer.writeheader()
        writer.writerows(assets)
    with (output / "sources.json").open("x", encoding="utf-8") as stream:
        json.dump({"profiles": rosters, "records": records}, stream, ensure_ascii=False, indent=2)
    print(f"Assets downloaded: {sum(row['availability'] == 'downloaded' for row in assets)}/{len(assets)}", flush=True)


if __name__ == "__main__":
    main()
