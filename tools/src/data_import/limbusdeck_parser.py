"""Read-only LimbusDeck HTML parser (saved HTML or Chrome view-source HTML).

Extracts visible values as source candidates. It does NOT assert Level 65,
Uptie IV or any other target progression from the page alone.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

SOURCE_URL = "https://limbusdeck.com/en/database/identities/wedge-office-fixer-don-quixote"


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _text(tag: Any) -> str:
    return _clean(tag.get_text(" ", strip=True)) if tag else ""


def _unwrap_view_source(document: str) -> str:
    """Chrome Save As on view-source: gives a syntax highlighted wrapper.

    Reconstruct original markup from td.line-content; BeautifulSoup decodes
    &lt;, &gt;, &amp; and preserves child source text order.
    """
    if 'class="line-content"' not in document:
        return document
    wrapper = BeautifulSoup(document, "html.parser")
    cells = wrapper.select("td.line-content")
    if not cells:
        raise ValueError("View-source wrapper detected, but no source line cells")
    reconstructed = "\n".join(cell.get_text("", strip=False) for cell in cells)
    if "<html" not in reconstructed.lower():
        raise ValueError("Could not reconstruct original HTML from view-source")
    return reconstructed


def _skill(article: Any) -> dict[str, Any] | None:
    name_tag = article.find("h3")
    if not name_tag:
        return None
    name = _text(name_tag)
    outer = article.find("div", recursive=False)
    if outer is None:
        return None
    blocks = outer.find_all("div", recursive=False)
    if len(blocks) < 2:
        return None
    header = _text(blocks[0])
    if not re.match(r"^S\s*[123]\b", header):
        return None
    slot = int(re.match(r"^S\s*([123])", header).group(1))
    stats = _text(blocks[1])
    mbase = re.search(r"Base\s+Power\s+(-?\d+)", stats, re.I)
    mcoin = re.search(r"Coin\s*[×x]\s*(\d+)\s*([+-])\s*(\d+)", stats, re.I)
    mmax = re.search(r"\bMax\s+(-?\d+)", stats, re.I)
    mcopies = re.search(r"Copies\s*[×x]\s*(\d+)", header, re.I)
    if not (mbase and mcoin and mmax and mcopies):
        raise ValueError(f"Missing skill numbers: {name!r}; header={header!r}; stats={stats!r}")
    coin_power = int(mcoin.group(3)) * (1 if mcoin.group(2) == "+" else -1)
    base = int(mbase.group(1))
    count = int(mcoin.group(1))
    source_max = int(mmax.group(1))
    # This is a sanity check for nominal, positive coin skills, not a claim
    # that conditional effects produce exactly the same max.
    calculated_nominal_max = base + max(0, coin_power) * count
    link = article.find("a", href=re.compile(r"clash-calculator"))
    href = link.get("href", "") if link else ""
    params = parse_qs(urlparse(href).query)
    candidate_level = params.get("alv", [None])[0]
    first_line = _text(blocks[0])
    after_name = first_line.split(name, 1)[-1]
    attack_type = next((x for x in ("Slash", "Pierce", "Blunt") if re.search(r"\b"+x+r"\b",after_name)), None)
    sin = next((x for x in ("Wrath", "Lust", "Sloth", "Gluttony", "Gloom", "Pride", "Envy") if re.search(r"\b"+x+r"\b",first_line)), None)
    badges = []
    if len(blocks) > 2:
        badges = [_text(x) for x in blocks[2].select('[data-slot="badge"]')]
    effects = _text(blocks[3]) if len(blocks) > 3 else ""
    return {
        "slot": slot,
        "name": name,
        "sin": sin,
        "attack_type": attack_type,
        "copies": int(mcopies.group(1)),
        "base_power": base,
        "coin_count": count,
        "coin_power": coin_power,
        "shown_max": source_max,
        "nominal_max_check": calculated_nominal_max == source_max,
        "tags": badges,
        "effects_text": effects,
        "clash_calculator_href": href or None,
        "clash_calculator_alv": int(candidate_level) if candidate_level and candidate_level.isdigit() else None,
        "verification_status": "visible_html_unverified_level_uptie",
    }


def parse_identity_html(content: str, source_url: str = SOURCE_URL) -> dict[str, Any]:
    original = _unwrap_view_source(content)
    doc = BeautifulSoup(original, "html.parser")
    title = _text(doc.title)
    if "Limbus Company" not in title:
        raise ValueError("Not an expected LimbusDeck identity page")
    canon = doc.find("link", rel="canonical")
    canonical = canon.get("href", "") if canon else ""
    if "/database/identities/" not in (canonical or source_url):
        raise ValueError("Not an identity detail page")
    meta = doc.find("meta", attrs={"name": "description"})
    desc = meta.get("content", "") if meta else ""
    name = title.split(" – ", 1)[0].split(" - ", 1)[0].strip()
    skills: list[dict[str, Any]] = []
    passives: list[dict[str, Any]] = []
    defense: list[dict[str, Any]] = []
    for article in doc.select("article"):
        skill = _skill(article)
        if skill:
            skills.append(skill)
            continue
        h3 = article.find("h3")
        if not h3:
            continue
        # Passive articles identify type in the first short heading block.
        # Passive cards are flex articles with direct div children, unlike skills.
        blocks = article.find_all("div", recursive=False)
        first = _text(blocks[0]) if blocks else _text(article)[:100]
        if re.match(r"^(Combat|Support)\b", first):
            kind = "combat" if first.startswith("Combat") else "support"
            passives.append({"type": kind, "name": _text(h3), "text": _text(article)})
        elif _text(h3) and any(word in first for word in ("Evade", "Guard", "Counter")):
            defense.append({"name": _text(h3), "text": _text(article)})
    skills.sort(key=lambda x: x["slot"])
    if [x["slot"] for x in skills] != [1, 2, 3]:
        raise ValueError(f"Expected exactly S1, S2, S3; found {[x['slot'] for x in skills]}")
    return {
        "source": "LimbusDeck",
        "source_url": canonical or source_url,
        "identity_name": name,
        "meta_description": desc,
        "target_standard": {"identity_level":65, "identity_uptie":4},
        "target_standard_verified_by_page": False,
        "skills": skills,
        "defense_skills": defense,
        "passives": passives,
        "status": "candidate_requires_level_and_uptie_verification",
    }


def parse_identity_file(path: str | Path) -> dict[str, Any]:
    return parse_identity_html(Path(path).read_text(encoding="utf-8-sig"))
