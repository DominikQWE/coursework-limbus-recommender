"""
MVP 0.7.1 — E.G.O dataset import proof-of-concept from public wiki HTML.

Run from project root:

    pip install requests beautifulsoup4 pandas
    python scripts/import_ego_from_web.py --mode test
    python scripts/import_ego_from_web.py --mode discover
    python scripts/import_ego_from_web.py --mode bulk-lite

Does NOT modify identities_seed.csv or merge into ego_seed.csv (verified layer).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import logging
import random
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"
BACKUPS_DIR = INTERIM / "backups"

TEMPLATE_PATH = INTERIM / "ego_seed_template.csv"
SEED_PATH = INTERIM / "ego_seed.csv"
AUTO_SEED_PATH = INTERIM / "ego_seed_auto.csv"
SOURCES_PATH = INTERIM / "ego_import_sources.csv"
DISCOVERED_PATH = INTERIM / "ego_import_discovered_sources.csv"
TAXONOMY_MANUAL = INTERIM / "effect_tag_taxonomy.csv"
TAXONOMY_AUTO = INTERIM / "effect_tag_taxonomy_auto.csv"
IDENTITIES_SEED = INTERIM / "identities_seed.csv"

PARSER_VERSION = "0.7.1_ego_poc"
UNKNOWN = "UNKNOWN_FROM_SOURCE"

WIKI_GG_CATEGORY_EGO = "https://limbuscompany.wiki.gg/wiki/Category:E.G.O"
FANDOM_CATEGORY_EGO = "https://limbuscompany.fandom.com/wiki/Category:E.G.O"

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LCEgoImporter/0.7.1)",
    "Accept-Language": "en-US,en;q=0.9",
}
HTTP_HEADERS_BROWSER = {
    **HTTP_HEADERS,
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
}

RISK_LEVELS = ("ZAYIN", "TETH", "HE", "WAW", "ALEPH")
SIN_KEYS = ("wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy")
ATTACK_TYPES = ("slash", "pierce", "blunt")

KNOWN_SINNERS: tuple[str, ...] = (
    "Don Quixote",
    "Yi Sang",
    "Gregor",
    "Rodion",
    "Sinclair",
    "Outis",
    "Ishmael",
    "Hong Lu",
    "Ryōshū",
    "Ryoshu",
    "Meursault",
    "Faust",
    "Heathcliff",
)

TEST_EGO_TARGETS: list[dict[str, Any]] = [
    {
        "ego_name": "Crow's Eye View Yi Sang",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/Crow%27s_Eye_View_Yi_Sang"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/Crow%27s_Eye_View_Yi_Sang"),
        ],
    },
    {
        "ego_name": "Representation Emitter Faust",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/Representation_Emitter_Faust"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/Representation_Emitter_Faust"),
        ],
    },
    {
        "ego_name": "La Sangre de Sancho Don Quixote",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/La_Sangre_de_Sancho_Don_Quixote"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/La_Sangre_de_Sancho_Don_Quixote"),
        ],
    },
    {
        "ego_name": "Branch of Knowledge Sinclair",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/Branch_of_Knowledge_Sinclair"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/Branch_of_Knowledge_Sinclair"),
        ],
    },
    {
        "ego_name": "To Páthos Máthos Outis",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/To_P%C3%A1thos_M%C3%A1thos_Outis"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/To_P%C3%A1thos_M%C3%A1thos_Outis"),
        ],
    },
]

SOURCES_COLUMNS = [
    "ego_id_code",
    "ego_name",
    "sinner",
    "source_url",
    "source_priority_used",
    "http_status",
    "import_status",
    "parsed_fields_count",
    "missing_fields_count",
    "unknown_fields_count",
    "limitations_summary",
]

DISCOVERED_COLUMNS = [
    "discovered_title",
    "discovered_url",
    "source_site",
    "source_type",
    "is_selected_for_import",
    "skip_reason",
    "normalized_ego_id_code",
]

TRACKED_FIELDS = (
    "sinner",
    "ego_name",
    "ego_risk_level",
    "ego_slot",
    "sin_affinity",
    "attack_type",
    "awakening_name",
    "awakening_effect_text",
    "corrosion_name",
    "corrosion_effect_text",
    "passive_name",
    "passive_text",
    "sin_resource_cost",
    "effect_tags",
    "attack_weight",
    "target_count",
)


def load_template_columns() -> list[str]:
    with TEMPLATE_PATH.open(encoding="utf-8", newline="") as f:
        return next(csv.reader(f))


def slugify(text: str) -> str:
    s = text.strip().lower()
    s = s.replace("ō", "o").replace("ū", "u").replace("á", "a").replace("í", "i")
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def infer_sinner(ego_name: str) -> str:
    for candidate in sorted(KNOWN_SINNERS, key=len, reverse=True):
        if ego_name.rstrip().endswith(candidate):
            return "Ryōshū" if candidate == "Ryoshu" else candidate
    return UNKNOWN


def make_ego_id_code(sinner: str, risk_level: str, ego_name: str) -> str:
    sinner_slug = slugify(sinner)
    for s in KNOWN_SINNERS:
        if ego_name.endswith(s):
            ego_name = ego_name[: -len(s)].strip(" -–—")
            break
    name_slug = slugify(ego_name)
    risk_slug = slugify(risk_level) if risk_level != UNKNOWN else "unknown_risk"
    parts = [p for p in (sinner_slug, risk_slug, name_slug) if p]
    return "_".join(parts) if parts else slugify(ego_name)


def fetch_html_with_retry(
    url: str,
    timeout: int = 35,
    *,
    headers: dict[str, str] | None = None,
    max_attempts: int = 4,
) -> tuple[int, str | None, str | None]:
    hdr = headers or HTTP_HEADERS
    last_status: int | None = None
    last_err: str | None = None
    for attempt in range(max_attempts):
        time.sleep(random.uniform(0.5, 1.0))
        try:
            r = requests.get(url, headers=hdr, timeout=timeout)
            last_status = r.status_code
            if r.status_code == 200:
                return 200, r.text, None
            if r.status_code == 404:
                return 404, None, "HTTP 404"
            if r.status_code in (403, 408, 429, 503):
                last_err = f"HTTP {r.status_code}"
                time.sleep(min(2**attempt, 14))
                continue
            return r.status_code, None, f"HTTP {r.status_code}"
        except requests.Timeout:
            last_err = "timeout"
            time.sleep(min(2**attempt, 14))
        except requests.RequestException as exc:
            last_err = str(exc)
            time.sleep(min(2**attempt, 14))
    return last_status or -1, None, last_err or "retry_exhausted"


def backup_if_exists(src: Path, prefix: str) -> None:
    if not src.is_file():
        return
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    shutil.copy2(src, BACKUPS_DIR / f"{prefix}_{ts}.csv")


def _img_tokens(tr: Any) -> list[str]:
    tokens: list[str] = []
    for img in tr.find_all("img"):
        alt = (img.get("alt") or "").strip()
        src = (img.get("src") or "").strip()
        if alt:
            tokens.append(alt)
        if src:
            tokens.append(src)
    return tokens


def parse_risk_from_tokens(tokens: list[str]) -> str:
    blob = " ".join(tokens).upper()
    for risk in RISK_LEVELS:
        if risk in blob:
            return risk
    return UNKNOWN


def parse_sin_from_tokens(tokens: list[str]) -> str:
    blob = " ".join(tokens).lower()
    for sin in SIN_KEYS:
        if f"lcbSin{sin.capitalize()}" in blob.replace("_", "") or f"sin{sin}" in blob:
            return sin
    return UNKNOWN


def parse_attack_type_from_tokens(tokens: list[str]) -> str:
    blob = " ".join(tokens).lower()
    for atk in ATTACK_TYPES:
        if atk in blob:
            return atk
    return UNKNOWN


SIN_IMG_RE = re.compile(r"LcbSin(\w+)\.png", re.I)


def _sins_from_image_tokens(tokens: list[str]) -> list[str]:
    sins: list[str] = []
    blob = " ".join(tokens)
    for m in SIN_IMG_RE.finditer(blob):
        key = m.group(1).lower()
        if key in SIN_KEYS and key not in sins:
            sins.append(key)
    return sins


def parse_sin_resource_cost(tr: Any) -> str:
    tokens = _img_tokens(tr)
    text = tr.get_text(" ", strip=True)
    counts = re.findall(r"x(\d+)", text, flags=re.I)
    sins = _sins_from_image_tokens(tokens)
    if sins and counts:
        pairs: list[str] = []
        for i, sin in enumerate(sins):
            if i < len(counts):
                pairs.append(f"{sin}:{counts[i]}")
        if pairs:
            return ";".join(pairs)
    return UNKNOWN


def _section_text_after_heading(content: Any, keywords: tuple[str, ...]) -> str:
    for h in content.find_all(["h2", "h3", "h4"]):
        title = h.get_text(" ", strip=True).lower()
        if any(kw in title for kw in keywords):
            chunks: list[str] = []
            for sib in h.find_next_siblings():
                if sib.name in ("h2", "h3", "h4"):
                    break
                t = sib.get_text(" ", strip=True)
                if t:
                    chunks.append(t)
            return " ".join(chunks)[:4000]
    return ""


def _collect_skill_effect_blobs(content: Any) -> list[str]:
    blobs: list[str] = []
    for tr in content.find_all("tr"):
        row_text = tr.get_text(" ", strip=True)
        if "Atk Weight" in row_text or "Final Power" in row_text or "Coin Effect" in row_text:
            blobs.append(row_text[:2000])
    return blobs


def _threadspin_awakening_text(content: Any) -> tuple[str, str]:
    name = UNKNOWN
    text_parts: list[str] = []
    for tr in content.find_all("tr"):
        row = tr.get_text(" ", strip=True)
        if "E.G.O Awakening" in row or "Awakening Upgraded" in row:
            name = "E.G.O Awakening Upgraded"
        if "Coin Effect" in row or "Base Power" in row:
            text_parts.append(row[:1500])
    combined = " | ".join(text_parts)[:4000]
    return name, combined if combined else UNKNOWN


def _parse_numeric_hints(text: str) -> tuple[str, str]:
    target_count = UNKNOWN
    attack_weight = UNKNOWN
    m_t = re.search(r"(?:target|targets)\s*[:=]?\s*(\d+)", text, flags=re.I)
    if m_t:
        target_count = m_t.group(1)
    m_w = re.search(r"atk\s*weight\s*[⯀↔]?\s*(\d+)", text, flags=re.I)
    if m_w:
        attack_weight = m_w.group(1)
    elif re.search(r"atk\s*weight", text, flags=re.I):
        attack_weight = UNKNOWN
    return target_count, attack_weight


def load_taxonomy_index() -> dict[str, dict[str, str]]:
    frames: list[pd.DataFrame] = []
    for path in (TAXONOMY_MANUAL, TAXONOMY_AUTO):
        if path.is_file():
            frames.append(pd.read_csv(path, dtype=str).fillna(""))
    if not frames:
        return {}
    tax = pd.concat(frames, ignore_index=True).drop_duplicates(subset=["tag"], keep="first")
    index: dict[str, dict[str, str]] = {}
    for _, row in tax.iterrows():
        tag = str(row.get("tag", "")).strip().lower()
        if tag:
            index[tag] = {k: str(row.get(k, "")).strip() for k in row.index}
    return index


def _collect_tags_from_texts(texts: list[str]) -> set[str]:
    sys.path.insert(0, str(PROJECT_ROOT / "scripts"))
    import audit_identity_effects as audit  # noqa: WPS433

    found: set[str] = set()
    for text in texts:
        if not text or text == UNKNOWN:
            continue
        found |= audit.collect_expected_tags_from_text(text)
    # Never map love_hate family to charge (taxonomy already separates; filter charge if love/hate present)
    if found & {"love_hate", "love_hate_count", "hysteria", "magical_arcana"}:
        found.discard("charge")
        found.discard("charge_count")
    return {t.lower().strip() for t in found if t}


def bucket_tags(tags: set[str], tax_index: dict[str, dict[str, str]]) -> dict[str, str]:
    buckets: dict[str, list[str]] = {
        "effect_tags": [],
        "resource_tags": [],
        "synergy_tags": [],
        "status_tags": [],
        "unique_mechanics": [],
    }
    for tag in sorted(tags):
        meta = tax_index.get(tag, {})
        cat = meta.get("category", "").lower()
        if meta.get("is_unique_mechanic", "").lower() == "true" or cat == "unique_mechanic":
            buckets["unique_mechanics"].append(tag)
        elif meta.get("is_core_status", "").lower() == "true" or cat == "status":
            buckets["status_tags"].append(tag)
        elif meta.get("is_resource", "").lower() == "true" or cat == "resource":
            buckets["resource_tags"].append(tag)
        elif "synergy" in tag or cat == "synergy":
            buckets["synergy_tags"].append(tag)
        else:
            buckets["effect_tags"].append(tag)

    out: dict[str, str] = {}
    for key, vals in buckets.items():
        out[key] = ";".join(vals) if vals else ""
    if not any(out.values()):
        out["effect_tags"] = UNKNOWN
    return out


def build_source_note(
    *,
    import_status: str,
    limitations: list[str],
    tag_rule: str,
) -> str:
    parts = [
        "source_type: web_auto_import",
        f"importer_parser_version: {PARSER_VERSION}",
        f"import_status: {import_status}",
        f"import_limitations: {' | '.join(limitations) if limitations else 'none'}",
        f"tag_extraction_rule: {tag_rule}",
        "no_manual_verification",
    ]
    return "; ".join(parts)


def parse_ego_html(html: str, source_url: str, ego_name_hint: str) -> dict[str, str]:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.find(id="mw-content-text")
    if content is None:
        content = soup

    h1 = soup.find("h1", id="firstHeading")
    ego_name = (h1.get_text(strip=True) if h1 else ego_name_hint) or ego_name_hint
    sinner = infer_sinner(ego_name)

    risk_level = UNKNOWN
    sin_affinity = UNKNOWN
    sin_resource_cost = UNKNOWN
    attack_type = UNKNOWN
    limitations: list[str] = []

    for tr in content.find_all("tr"):
        row_label = tr.get_text(" ", strip=True)
        if "Risk Level" in row_label and "Affinity" in row_label:
            tokens = _img_tokens(tr)
            risk_level = parse_risk_from_tokens(tokens)
            sin_affinity = parse_sin_from_tokens(tokens)
        elif row_label.strip().startswith("E.G.O Resources"):
            sin_resource_cost = parse_sin_resource_cost(tr)
        elif "Resistances" in row_label:
            atk_toks = _img_tokens(tr) + _img_tokens(tr.find_next("tr") or tr)
            attack_type = parse_attack_type_from_tokens(atk_toks)

    awakening_name, awakening_text = _threadspin_awakening_text(content)
    corrosion_text = _section_text_after_heading(content, ("corrosion",))
    passive_text = _section_text_after_heading(content, ("passive", "support passive"))
    corrosion_name = UNKNOWN
    passive_name = UNKNOWN
    if corrosion_text:
        corrosion_name = "Corrosion"
    if passive_text:
        passive_name = "Passive"

    if awakening_text == UNKNOWN:
        skill_blobs = _collect_skill_effect_blobs(content)
        if skill_blobs:
            awakening_text = " | ".join(skill_blobs)[:4000]
            limitations.append("awakening_from_skill_rows")
        else:
            limitations.append("awakening_text_missing")

    if corrosion_text == "":
        corrosion_text = UNKNOWN
        limitations.append("corrosion_section_missing")
    if passive_text == "":
        passive_text = UNKNOWN
        limitations.append("passive_section_missing")

    combined_for_nums = awakening_text if awakening_text != UNKNOWN else ""
    target_count, attack_weight = _parse_numeric_hints(combined_for_nums)

    tax_index = load_taxonomy_index()
    tag_texts = [t for t in (awakening_text, corrosion_text, passive_text) if t and t != UNKNOWN]
    tags = _collect_tags_from_texts(tag_texts)
    tag_buckets = bucket_tags(tags, tax_index)

    ego_slot = risk_level if risk_level != UNKNOWN else UNKNOWN
    ego_id = make_ego_id_code(sinner, risk_level, ego_name)

    row = {
        "ego_id_code": ego_id,
        "sinner": sinner,
        "ego_name": ego_name,
        "ego_risk_level": risk_level,
        "ego_slot": ego_slot,
        "sin_affinity": sin_affinity,
        "attack_type": attack_type,
        "awakening_name": awakening_name,
        "awakening_effect_text": awakening_text,
        "corrosion_name": corrosion_name,
        "corrosion_effect_text": corrosion_text,
        "passive_name": passive_name,
        "passive_text": passive_text,
        "sin_resource_cost": sin_resource_cost,
        **tag_buckets,
        "target_count": target_count,
        "attack_weight": attack_weight,
        "source_url": source_url,
        "source_note": "",
        "is_verified": "False",
    }
    row["_limitations"] = limitations
    return row


def finalize_row(row: dict[str, str], import_status: str) -> dict[str, str]:
    limitations = list(row.pop("_limitations", []))
    row["source_note"] = build_source_note(
        import_status=import_status,
        limitations=limitations,
        tag_rule="audit.collect_expected_tags_from_text+taxonomy_buckets; love_hate_not_mapped_to_charge",
    )
    row["is_verified"] = "False"
    return row


def count_field_stats(row: dict[str, str]) -> tuple[int, int, int]:
    parsed = missing = unknown = 0
    for field in TRACKED_FIELDS:
        val = row.get(field, "")
        if not val:
            missing += 1
        elif val == UNKNOWN:
            unknown += 1
        else:
            parsed += 1
    return parsed, missing, unknown


def extract_category_links(html: str, base_url: str) -> list[tuple[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    pages_div = soup.find(id="mw-pages")
    out: list[tuple[str, str]] = []
    if pages_div is None:
        return out
    for a in pages_div.select(".mw-category-generated a[href]"):
        href = (a.get("href") or "").strip()
        if "/wiki/" not in href:
            continue
        title = unquote(href.split("/wiki/", 1)[1].split("#")[0])
        if title.lower().startswith(("category:", "file:", "template:")):
            continue
        text = a.get_text(strip=True)
        if not text:
            continue
        if "gift" in text.lower() and "E.G.O" not in text:
            continue
        out.append((text, urljoin(base_url, href)))
    return out


def discover_ego_pages() -> list[dict[str, Any]]:
    discovered: list[dict[str, Any]] = []
    status, html, err = fetch_html_with_retry(WIKI_GG_CATEGORY_EGO)
    site = "wiki.gg"
    if status != 200 or not html:
        status, html, err = fetch_html_with_retry(FANDOM_CATEGORY_EGO, headers=HTTP_HEADERS_BROWSER)
        site = "fandom"
    pairs: list[tuple[str, str]] = []
    if status == 200 and html:
        pairs = extract_category_links(html, WIKI_GG_CATEGORY_EGO if site == "wiki.gg" else FANDOM_CATEGORY_EGO)
    seen_slug: set[str] = set()
    for title, url in pairs:
        slug = slugify(title)
        if slug in seen_slug:
            continue
        seen_slug.add(slug)
        skip = ""
        if not title or title.lower() in ("navigation", "identities"):
            skip = "hub_page"
        discovered.append(
            {
                "discovered_title": title,
                "discovered_url": url,
                "source_site": site,
                "source_type": "category_listing",
                "is_selected_for_import": "False",
                "skip_reason": skip,
                "normalized_ego_id_code": slug,
            }
        )
    return discovered


def import_ego_target(
    ego_name: str,
    urls: list[tuple[str, str]],
) -> tuple[dict[str, str] | None, dict[str, Any]]:
    meta: dict[str, Any] = {
        "ego_name": ego_name,
        "source_priority_used": "none",
        "http_status": -1,
        "import_status": "failed",
        "limitations_summary": "",
    }
    html = None
    used_url = ""
    for priority, url in urls:
        hdr = HTTP_HEADERS if priority == "wiki.gg" else HTTP_HEADERS_BROWSER
        status, body, err = fetch_html_with_retry(url, headers=hdr)
        meta["http_status"] = status
        if status == 200 and body:
            meta["source_priority_used"] = priority
            html = body
            used_url = url
            break
        meta["limitations_summary"] = err or f"HTTP_{status}"

    if not html or not used_url:
        return None, meta

    try:
        row = parse_ego_html(html, used_url, ego_name)
        row = finalize_row(row, import_status="ok")
        meta["import_status"] = "ok"
        note = row.get("source_note", "")
        lim = ""
        if "import_limitations:" in note:
            lim = note.split("import_limitations:", 1)[1].split("; tag_extraction", 1)[0].strip()
        meta["limitations_summary"] = lim[:300]
        p, m, u = count_field_stats(row)
        meta["parsed_fields_count"] = p
        meta["missing_fields_count"] = m
        meta["unknown_fields_count"] = u
        return row, meta
    except Exception as exc:
        meta["import_status"] = "parse_error"
        meta["limitations_summary"] = str(exc)[:300]
        logging.exception("Parse failed for %s", ego_name)
        return None, meta


def write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columns, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in columns})


def seed_sha256() -> str:
    return hashlib.sha256(IDENTITIES_SEED.read_bytes()).hexdigest()


def run_mode(mode: str, *, bulk_limit: int = 40) -> dict[str, Any]:
    columns = load_template_columns()
    if SEED_PATH.is_file():
        with SEED_PATH.open(encoding="utf-8", newline="") as f:
            seed_header = next(csv.reader(f))
        if seed_header != columns:
            backup_if_exists(SEED_PATH, "ego_seed_before_header_sync")
            write_csv(SEED_PATH, columns, [])

    seed_before = seed_sha256()
    backup_if_exists(AUTO_SEED_PATH, "ego_seed_auto_before_import")
    backup_if_exists(SOURCES_PATH, "ego_import_sources_before_import")

    auto_rows: list[dict[str, str]] = []
    source_rows: list[dict[str, Any]] = []
    discovered_rows: list[dict[str, Any]] = []

    if mode == "discover":
        discovered_rows = discover_ego_pages()
        write_csv(DISCOVERED_PATH, DISCOVERED_COLUMNS, discovered_rows)
        # discover-only: do not overwrite ego_seed_auto.csv or ego_import_sources.csv
        return {
            "mode": mode,
            "discovered": len(discovered_rows),
            "imported": 0,
            "auto_rows": [],
            "source_rows": [],
            "seed_hash_before": seed_before,
            "seed_hash_after": seed_sha256(),
        }

    targets: list[dict[str, Any]] = []
    if mode == "test":
        targets = TEST_EGO_TARGETS
    elif mode == "bulk-lite":
        discovered_rows = discover_ego_pages()
        write_csv(DISCOVERED_PATH, DISCOVERED_COLUMNS, discovered_rows)
        count = 0
        for d in discovered_rows:
            if d.get("skip_reason"):
                continue
            title = d["discovered_title"]
            canon = d["discovered_url"]
            if "wiki.gg" in canon:
                urls = [("wiki.gg", canon)]
            else:
                tail = canon.split("/wiki/", 1)[-1]
                urls = [
                    ("wiki.gg", f"https://limbuscompany.wiki.gg/wiki/{tail}"),
                    ("fandom", canon),
                ]
            targets.append({"ego_name": title, "urls": urls})
            count += 1
            if count >= bulk_limit:
                break
        for d in discovered_rows:
            if not d.get("skip_reason") and d["discovered_title"] in {t["ego_name"] for t in targets}:
                d["is_selected_for_import"] = "True"

    for target in targets:
        row, meta = import_ego_target(target["ego_name"], target["urls"])
        src_row = {
            "ego_id_code": row.get("ego_id_code", "") if row else "",
            "ego_name": target["ego_name"],
            "sinner": row.get("sinner", "") if row else infer_sinner(target["ego_name"]),
            "source_url": row.get("source_url", target["urls"][0][1]) if row else target["urls"][0][1],
            **meta,
        }
        source_rows.append(src_row)
        if row:
            auto_rows.append({c: row.get(c, "") for c in columns})

    # Deduplicate by ego_id_code (keep first)
    deduped: dict[str, dict[str, str]] = {}
    for row in auto_rows:
        deduped[row["ego_id_code"]] = row
    auto_rows = list(deduped.values())

    if mode in ("test", "bulk-lite"):
        write_csv(AUTO_SEED_PATH, columns, auto_rows)
        write_csv(SOURCES_PATH, SOURCES_COLUMNS, source_rows)
    if mode == "bulk-lite" and discovered_rows:
        write_csv(DISCOVERED_PATH, DISCOVERED_COLUMNS, discovered_rows)

    return {
        "mode": mode,
        "imported": len(auto_rows),
        "sources": len(source_rows),
        "discovered": len(discovered_rows),
        "auto_rows": auto_rows,
        "source_rows": source_rows,
        "seed_hash_before": seed_before,
        "seed_hash_after": seed_sha256(),
    }


def validate_outputs(columns: list[str], stats: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for path in (TEMPLATE_PATH, SEED_PATH, AUTO_SEED_PATH, SOURCES_PATH):
        if not path.is_file():
            issues.append(f"missing:{path.name}")
    if stats["mode"] == "test" and len(stats.get("auto_rows", [])) < 3:
        issues.append("ego_seed_auto<3_rows")
    if AUTO_SEED_PATH.is_file():
        df = pd.read_csv(AUTO_SEED_PATH, dtype=str).fillna("")
        if list(df.columns) != columns:
            issues.append("auto_columns_mismatch")
        if df["ego_id_code"].duplicated().any():
            issues.append("duplicate_ego_id_code")
        if not df["source_url"].str.startswith("http", na=False).all():
            issues.append("invalid_source_url")
        if not (df["is_verified"].str.lower() == "false").all():
            issues.append("is_verified_not_false")
    if stats["seed_hash_before"] != stats["seed_hash_after"]:
        issues.append("identities_seed_hash_changed")
    return issues


def print_ukrainian_report(stats: dict[str, Any], issues: list[str]) -> None:
    columns = load_template_columns()
    auto_rows = stats.get("auto_rows", [])
    source_rows = stats.get("source_rows", [])

    parsed_total = sum(r.get("parsed_fields_count", 0) for r in source_rows)
    missing_total = sum(r.get("missing_fields_count", 0) for r in source_rows)
    unknown_total = sum(r.get("unknown_fields_count", 0) for r in source_rows)

    dup = 0
    if AUTO_SEED_PATH.is_file():
        df = pd.read_csv(AUTO_SEED_PATH, dtype=str)
        dup = int(df["ego_id_code"].duplicated().sum())

    print("=== MVP 0.7.1 — E.G.O import POC ===")
    print("Створено/оновлено:")
    for p in (
        "scripts/import_ego_from_web.py",
        "data/interim/ego_seed_template.csv",
        "data/interim/ego_seed.csv",
        "data/interim/ego_seed_auto.csv",
        "data/interim/ego_import_sources.csv",
        "data/interim/ego_import_discovered_sources.csv",
        "docs/ego_data_layer.md",
    ):
        rel = Path(p)
        status = "так" if (PROJECT_ROOT / rel).is_file() else "очікується"
        print(f"  - {p}: {status}")

    print(f"\nРежим: {stats['mode']}")
    print(f"Імпортовано E.G.O (test/auto): {stats.get('imported', 0)}")
    print(f"Рядків ego_seed_auto: {len(auto_rows)}")
    print(f"Рядків ego_import_sources: {len(source_rows)}")
    print(f"Рядків ego_import_discovered_sources: {stats.get('discovered', 0)}")

    print("\nПоля (сума по import_sources):")
    print(f"  parsed: {parsed_total}")
    print(f"  missing: {missing_total}")
    print(f"  unknown: {unknown_total}")
    print(f"Дублікатів ego_id_code: {dup}")
    print("is_verified: усі False (auto-import)")
    print("source_url: HTTP(S) для успішних рядків")

    print("\nidentities_seed.csv:")
    if stats["seed_hash_before"] == stats["seed_hash_after"]:
        print("  SHA256 не змінився — OK")
    else:
        print("  УВАГА: хеш змінився!")

    if issues:
        print("\nПроблеми валідації:")
        for i in issues:
            print(f"  - {i}")
    else:
        print("\nВалідація: без критичних зауважень")

    print("\nНаступний крок: MVP 0.7.2 — інтегрувати E.G.O resources у quality-aware recommender")


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Import E.G.O rows from public wiki (POC).")
    parser.add_argument(
        "--mode",
        choices=("test", "discover", "bulk-lite"),
        default="test",
        help="test=5 curated E.G.O; discover=category listing; bulk-lite=import subset",
    )
    parser.add_argument("--bulk-limit", type=int, default=40, help="Max rows for bulk-lite")
    args = parser.parse_args()

    columns = load_template_columns()
    stats = run_mode(args.mode, bulk_limit=args.bulk_limit)
    issues = validate_outputs(columns, stats)
    print_ukrainian_report(stats, issues)
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
