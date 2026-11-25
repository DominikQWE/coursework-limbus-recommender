"""Capture the current first 18 recommended builds and the public status index."""

import argparse
import gzip
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup, NavigableString

from scripts.import_limbusdeck_sources import HTTP_HEADERS, parse_parties_index, sleep_rate_limit


BASE = "https://limbusdeck.com"
PARTIES_URL = f"{BASE}/en/recommended-parties"
STATUS_URL = f"{BASE}/en/status-dictionary"
ROLES = {"Deck Members", "Core Members", "Regular Members", "Alternative Identities", "Support Members", "Backup Members"}
SECTIONS = {"Sin Distribution", "Attack Types", "Defense Types", "Keywords", "Faction Synergy", "E.G.O"}
STATE_CHUNK = re.compile(r"self\.__next_f\.push\((\[1,.*?\])\)\s*$", re.DOTALL)
STATUS_ENTRY = re.compile(r'\{\s*"tag"\s*:\s*"')


def parse_status_index(doc):
    """Read named effects from the server-rendered public page payload."""
    records = {}
    decoder = json.JSONDecoder()
    for script in doc.find_all("script", string=True):
        match = STATE_CHUNK.search(script.string)
        if not match:
            continue
        payload = json.loads(match[1])[1]
        for entry in STATUS_ENTRY.finditer(payload):
            record, _ = decoder.raw_decode(payload[entry.start():])
            if not {"tag", "name", "desc"} <= record.keys():
                continue
            tag = record["tag"]
            if tag in records and records[tag] != record:
                raise ValueError(f"Conflicting named status: {tag}")
            records[tag] = record
    if not records:
        raise ValueError("No status definitions in the public page payload")
    heading = doc.find("h1")
    declared = re.search(r"(\d+)$", heading.get_text(strip=True)) if heading else None
    return {"declared_count": int(declared[1]) if declared else None, "records": list(records.values())}


def _section(heading):
    for node in heading.next_elements:
        if getattr(node, "name", None) in {"h1", "h2"}:
            break
        if isinstance(node, NavigableString) and node.parent.name in {"script", "style"}:
            continue
        yield node


def _links(nodes, path):
    result = {}
    for node in nodes:
        if getattr(node, "name", None) != "a":
            continue
        href = re.fullmatch(rf"/en/database/{path}/([a-z0-9%-]+)[/]?", node.get("href", ""))
        name = node.select_one("h3")
        if href:
            result.setdefault(href[1], {"source_slug": href[1], "source_url": BASE + node["href"],
                                        "display_text": (name or node).get_text(" ", strip=True)})
    return list(result.values())


def parse_party_detail(doc):
    heading = doc.find("h1")
    if not heading:
        raise ValueError("Missing build title")
    roles, sections, egos = {}, {}, []
    for heading2 in doc.find_all("h2"):
        name = heading2.get_text(" ", strip=True)
        if name not in ROLES | SECTIONS:
            continue
        nodes = list(_section(heading2))
        if name in ROLES:
            roles[name] = _links(nodes, "identities")
        else:
            sections[name] = [str(node).strip() for node in nodes if isinstance(node, NavigableString) and str(node).strip()][1:]
            if name == "E.G.O":
                egos = _links(nodes, "egos")
    if not any(roles.get(role) for role in ROLES - {"Alternative Identities"}):
        raise ValueError("No primary roster on build page")
    update = re.search(r"\bUpdated:\s*(\d{4}-\d{2}-\d{2})", doc.get_text(" ", strip=True))
    return {"title": heading.get_text(" ", strip=True), "roles": roles, "sections": sections,
            "ego": egos, "updated_at": update[1] if update else None}


def _page(session, url):
    response = session.get(url, timeout=25)
    response.raise_for_status()
    if response.url.rstrip("/") != url.rstrip("/"):
        raise ValueError(f"Unexpected redirect: {response.url}")
    payload = response.content
    return payload, BeautifulSoup(payload, "html.parser")


def collect(output, party_slugs=()):
    if output.exists():
        raise FileExistsError(output)
    snapshots = {}
    with requests.Session() as session:
        session.headers.update(HTTP_HEADERS)
        index, _ = _page(session, PARTIES_URL)
        if party_slugs:
            if len(set(party_slugs)) != len(party_slugs) or any(not re.fullmatch(r"[a-z0-9-]+", slug) for slug in party_slugs):
                raise ValueError("Pass distinct LimbusDeck party slugs")
            cards = [{"party_slug": slug, "source_url": f"{PARTIES_URL}/{slug}"} for slug in party_slugs]
        else:
            cards = parse_parties_index(index.decode("utf-8"))[:18]
            if len(cards) != 18 or len({row["party_slug"] for row in cards}) != 18:
                raise ValueError("Expected 18 distinct builds in source order")
        snapshots["recommended-parties"] = index
        sleep_rate_limit()
        status_source, status_doc = _page(session, STATUS_URL)
        snapshots["status-dictionary"] = status_source
        status = parse_status_index(status_doc)
        controls = []
        for rank, card in enumerate(cards, 1):
            sleep_rate_limit()
            slug = card["party_slug"]
            if not re.fullmatch(r"[a-z0-9-]+", slug) or card["source_url"] != f"{PARTIES_URL}/{slug}":
                raise ValueError("Unrecognized build URL")
            raw, doc = _page(session, card["source_url"])
            snapshots[slug] = raw
            controls.append({"position": rank, **card, **parse_party_detail(doc),
                             "source_html_sha256": hashlib.sha256(raw).hexdigest()})

    output.mkdir(parents=True, exist_ok=False)
    archive = output / "html"
    archive.mkdir()
    for name, raw in snapshots.items():
        with (archive / f"{name}.html.gz").open("xb") as stream:
            stream.write(gzip.compress(raw, mtime=0))
    collected = datetime.now(timezone.utc).isoformat()
    status.update(source_url=STATUS_URL, collected_at=collected, source_html_sha256=hashlib.sha256(status_source).hexdigest())
    metadata = {"source_url": PARTIES_URL, "collected_at": collected,
                "index_html_sha256": hashlib.sha256(index).hexdigest(), "controls": controls}
    for name, value in (("control_builds", metadata), ("status_definitions", status)):
        with (output / f"{name}.json").open("x", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
    print(f"{len(controls)} control builds, {len(status['records'])} status definitions (displayed: {status['declared_count']})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--party-slug", action="append", default=[], help="Capture a specific published build")
    options = parser.parse_args()
    collect(options.output, options.party_slug)
