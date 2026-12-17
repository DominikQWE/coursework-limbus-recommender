"""Capture the current first 18 recommended builds and the public status index."""

import argparse
import gzip
import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup, NavigableString

from scripts.import_limbusdeck_sources import HTTP_HEADERS, parse_parties_index, sleep_rate_limit
from src.mechanics.status_dictionary import STATE_CHUNK, payload_status_records


BASE = "https://limbusdeck.com"
PARTIES_URL = f"{BASE}/en/recommended-parties"
STATUS_URL = f"{BASE}/en/status-dictionary"
ROLES = {"Deck Members", "Core Members", "Regular Members", "Alternative Identities", "Support Members", "Backup Members"}
SECTIONS = {"Sin Distribution", "Attack Types", "Defense Types", "Keywords", "Faction Synergy", "E.G.O"}

CRITICAL_COMPONENTS = Path("data/interim/limbusdeck_control_evidence/run_20261203_critical_components")
CRITICAL_INDEXES = CRITICAL_COMPONENTS.with_name("run_20261203_critical_numeric_indexes")
NUMERIC_COMPLETION = CRITICAL_COMPONENTS.with_name("run_20261203_remaining_skill_numbers")
NUMERIC_TABLES = CRITICAL_COMPONENTS.with_name("run_20261203_skill_stat_tables")
NUMERIC_LINKS = CRITICAL_COMPONENTS.with_name("run_20261203_skill_stat_table_links")
NUMERIC_TABLE_COMMIT = "c4d31114c77f4f2223e8abe5e806be07f1e04d37"
CURRENT_NUMERIC_CONTROLS = CRITICAL_COMPONENTS.with_name("run_20261204_current_skill_controls")
NUMERIC_DISCREPANCIES = CRITICAL_COMPONENTS.with_name("run_20261204_skill_numeric_discrepancies")
REMAINING_STAT_CARDS = CRITICAL_COMPONENTS.with_name("run_20261204_skill_stat_cards")
FOLLOWUP_STAT_CARDS = CRITICAL_COMPONENTS.with_name("run_20261204_skill_stat_followup")
STAT_PANEL_REVIEW = CRITICAL_COMPONENTS.with_name("run_20261204_skill_panel_review")
DEEP_COMPONENT_SOURCES = CRITICAL_COMPONENTS.with_name("run_20261204_component_followup")
DEEP_COIN_SOURCES = CRITICAL_COMPONENTS.with_name("run_20261204_coin_followup")
CURRENT_NUMERIC_BASE = "https://limbus-assets.eldritchtools.com/"
CRITICAL_IDENTITIES = {
    "haute-couture-le-noir-b3f-drying-room-yi-sang": "Le_Noir_B3F_Drying_Room_Yi_Sang",
    "haute-couture-le-rouge-b2f-skein-nest-gregor": "Le_Rouge_B2F_Skein_Nest_Gregor",
}
CRITICAL_EGO_PAGES = {
    "92-faust": "9:2_Faust",
    "lifetime-stew-don-quixote": "Lifetime_Stew_Don_Quixote",
    "soda-ryoshu": "Soda_Ryōshū",
    "4th-match-flame-rodion": "4th_Match_Flame_Rodion",
    "4th-match-flame-ryoshu": "4th_Match_Flame_Ryōshū",
    "4th-match-flame-yi-sang": "4th_Match_Flame_Yi_Sang",
    "lifetime-stew-sinclair": "Lifetime_Stew_Sinclair",
    "hollow-faust": "Hollow_Faust",
    "unbrilliant-glory-gregor": "Unbrilliant_Glory_Gregor",
    "tears-of-the-tarnished-blood-[汚血泣淚]-hong-lu": "Tears_of_the_Tarnished_Blood_汚血泣淚_Hong_Lu",
    "representation-emitter-faust": "Representation_Emitter_Faust",
    "aedd-gregor": "AEDD_Gregor",
    "everlasting-faust": "Everlasting_Faust",
    "cavernous-wailing-hong-lu": "Cavernous_Wailing_Hong_Lu",
}


def collect_critical_components(output, *, indexes_only=False, remaining_numbers=False, numeric_tables=False,
                                numeric_links=False, current_numeric_controls=False, numeric_discrepancies=False,
                                stat_cards=(), stat_panel_review=False, passive_rules_source=False):
    """Capture only missing cards, tier exceptions and numerical source controls."""
    from concurrent.futures import ThreadPoolExecutor

    wiki = "https://limbuscompany.wiki.gg/wiki/"
    controls = {"blade-lineage-mentor-meursault": "Blade_Lineage_Mentor_Meursault",
                "blade-lineage-salsu-faust": "Blade_Lineage_Salsu_Faust", "lcb-sinner-ryoshu": "LCB_Sinner_Ryōshū"}
    sources = [("deck_identity", slug, f"{BASE}/en/database/identities/{slug}") for slug in CRITICAL_IDENTITIES]
    sources.extend(("wiki_identity", slug, wiki + quote(title)) for slug, title in (CRITICAL_IDENTITIES | controls).items())
    sources.extend(("wiki_ego", slug, wiki + quote(title)) for slug, title in CRITICAL_EGO_PAGES.items())
    sources.append(("deck_control", "clash-calculator", f"{BASE}/en/clash-calculator"))
    if indexes_only:
        sources = [("wiki_index", "identity-defense", wiki + "List_of_Identities/Data"),
                   ("wiki_index", "ego-mode-cost", wiki + "List_of_E.G.O/Data")]
    if remaining_numbers:
        identities = {
            "kurokumo-clan-wakashu-rodion": "Kurokumo_Clan_Wakashu_Rodion",
            "wild-hunt-heathcliff": "Wild_Hunt_Heathcliff",
            "the-manager-of-la-manchaland-don-quixote": "The_Manager_of_La_Manchaland_Don_Quixote",
            "lcb-sinner-ishmael": "LCB_Sinner_Ishmael",
            "lcb-sinner-heathcliff": "LCB_Sinner_Heathcliff",
        }
        egos = {
            "blind-obsession-ishmael": "Blind_Obsession_Ishmael",
            "blind-obsession-ryoshu": "Blind_Obsession_Ryōshū",
            "fluid-sac-faust": "Fluid_Sac_Faust",
            "dimensional-shredder-hong-lu": "Dimension_Shredder_Hong_Lu",
            "pursuance-meursault": "Pursuance_Meursault",
            "sunshower-yi-sang": "Sunshower_Yi_Sang",
            "telepole-don-quixote": "Telepole_Don_Quixote",
            "rime-shank-rodion": "Rime_Shank_Rodion",
        }
        sources = [("wiki_identity", slug, wiki + quote(title)) for slug, title in identities.items()]
        sources.extend(("wiki_ego", slug, wiki + quote(title)) for slug, title in egos.items())
        sources.append(("wiki_skill_rules", "skill", wiki + "Skill"))
    table_base = f"https://raw.githubusercontent.com/monthofjune/limbus_data/{NUMERIC_TABLE_COMMIT}/"
    if numeric_tables:
        sources = [("numeric_table", name, f"{table_base}{name}.json")
                   for name in ("meta", "identities", "egos", "skills")]
    if numeric_links:
        sources = [("numeric_table", name, f"{table_base}{name}.json")
                   for name in ("identities_detail", "egos_detail")]
    if current_numeric_controls:
        sources = [("current_stat_table", name, CURRENT_NUMERIC_BASE + path) for name, path in (
            ("meta", "meta.json"), ("identities", "data/identities.json"), ("egos", "data/egos.json"),
            ("clashing_data", "data/clashing_data.json"),
        )]
        # Target values spanning ordinary, multi-target, defensive, enhanced and corrosion cases.
        controls = {
            "identities": (10101, 10201, 10301, 10401, 10601, 10701, 10801, 10902, 11101, 11201,
                           10313, 10409, 10710, 10811),
            "egos": (20101, 20202, 20212, 20310, 20406, 20503, 20602, 20707, 20805, 20905, 21009, 21107, 21204),
        }
        for group, ids in controls.items():
            sources.extend(("current_stat_card", f"{group}-{card_id}", CURRENT_NUMERIC_BASE + f"data/{group}/{card_id}.json")
                           for card_id in ids)
    if numeric_discrepancies:
        slug = "r-corp-4th-pack-reindeer-hong-lu"
        sources = [
            ("wiki_identity", slug, wiki + "R_Corp._4th_Pack_Reindeer_Hong_Lu"),
            ("wiki_ego", "red-eyes-(open)-ryoshu", wiki + quote("Red_Eyes_(Open)_Ryōshū")),
            ("wiki_ego", "binds-outis", wiki + "Binds_Outis"),
            ("deck_numeric_control", slug, f"{BASE}/en/database/identities/{slug}"),
            ("current_stat_card", "egos-20211", CURRENT_NUMERIC_BASE + "data/egos/20211.json"),
        ]
    if stat_cards:
        sources = [("current_stat_table", "meta", CURRENT_NUMERIC_BASE + "meta.json")]
        for slug in sorted(set(stat_cards)):
            match = re.fullmatch(r"(identities|egos)-(\d{5})", slug)
            if match is None:
                raise ValueError(f"Expected identities-ID or egos-ID: {slug}")
            group, card_id = match.groups()
            sources.append(("current_stat_card", slug, CURRENT_NUMERIC_BASE + f"data/{group}/{card_id}.json"))
    if stat_panel_review:
        sources = [("wiki_ego", "cavernous-wailing-sinclair", wiki + "Cavernous_Wailing_Sinclair")]
    if passive_rules_source:
        if not stat_cards:
            sources = []
        sources.append(("wiki_passive_rules", "battle", wiki + "Battle"))
    output.mkdir(parents=True, exist_ok=False)

    def capture(source):
        kind, slug, url = source
        row = {"kind": kind, "source_slug": slug, "requested_url": url}
        try:
            response = requests.get(url, headers=HTTP_HEADERS, timeout=25)
            response.raise_for_status()
            is_json = kind in {"numeric_table", "current_stat_table", "current_stat_card"}
            if is_json:
                if response.url != url:
                    raise ValueError("Unexpected table redirect")
                response.json()
            elif not response.url.startswith(("https://limbusdeck.com/", wiki)) or "text/html" not in response.headers.get("Content-Type", ""):
                raise ValueError("Unexpected response or redirect")
        except (requests.RequestException, ValueError) as err:
            return {**row, "error": str(err)}
        payload = response.content
        suffix = "json" if is_json else "html"
        filename = f"{kind}--{slug}.{suffix}.gz"
        with (output / filename).open("xb") as file:
            file.write(gzip.compress(payload, mtime=0))
        return {**row, "source_url": response.url, "html_file": filename, "sha256": hashlib.sha256(payload).hexdigest(),
                "collected_at": datetime.now(timezone.utc).isoformat()}

    with ThreadPoolExecutor(max_workers=3) as executor:
        entries = list(executor.map(capture, sources))
    with (output / "component_sources.json").open("x", encoding="utf-8") as stream:
        json.dump(entries, stream, ensure_ascii=False, indent=2)
    for row in entries:
        print(row["kind"], row["source_slug"], row.get("error", "OK"))


def parse_status_index(doc):
    """Read named effects from the server-rendered public page payload."""
    records = {}
    for record in payload_status_records(script.string for script in doc.find_all("script", string=True)):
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
    parser.add_argument("--critical-components", action="store_true", help="Capture only the fixed KT-2/KT-3 component sources")
    parser.add_argument("--critical-indexes", action="store_true", help="Capture only the two numeric index sources")
    parser.add_argument("--remaining-skill-numbers", action="store_true", help="Capture targeted remaining skill numbers")
    parser.add_argument("--skill-stat-tables", action="store_true", help="Capture pinned supplementary numerical tables")
    parser.add_argument("--skill-stat-links", action="store_true", help="Capture the pinned skill-to-card links")
    parser.add_argument("--current-skill-controls", action="store_true", help="Capture current numerical indexes and targeted skill cards")
    parser.add_argument("--skill-numeric-discrepancies", action="store_true", help="Capture individually matched numerical discrepancies")
    parser.add_argument("--skill-stat-card", action="append", default=[], help="Capture one numerical detail card by identities-ID or egos-ID")
    parser.add_argument("--skill-panel-review", action="store_true", help="Capture the Cavernous Wailing Sinclair panel for the Corrosion attack-type discrepancy")
    parser.add_argument("--passive-rules-source", action="store_true", help="Capture the source rules for passives and Sin gates")
    options = parser.parse_args()
    if (options.critical_components or options.critical_indexes or options.remaining_skill_numbers
            or options.skill_stat_tables or options.skill_stat_links or options.current_skill_controls
            or options.skill_numeric_discrepancies or options.skill_stat_card or options.skill_panel_review or options.passive_rules_source):
        collect_critical_components(options.output, indexes_only=options.critical_indexes,
                                    remaining_numbers=options.remaining_skill_numbers, numeric_tables=options.skill_stat_tables,
                                    numeric_links=options.skill_stat_links, current_numeric_controls=options.current_skill_controls,
                                    numeric_discrepancies=options.skill_numeric_discrepancies, stat_cards=options.skill_stat_card,
                                    stat_panel_review=options.skill_panel_review, passive_rules_source=options.passive_rules_source)
    else:
        collect(options.output, options.party_slug)
