"""Parse LimbusDeck individual battle E.G.O pages into provenance-aware data.

This parser extracts what the supplied HTML actually displays; it does NOT
verify Threadspin IV, game version, in-game accuracy, or alternative tab data
that is absent from server-rendered HTML.

This module is intentionally side-effect-free: no network requests or file I/O.
"""

from __future__ import annotations

import hashlib
import re
from typing import Any

from bs4 import BeautifulSoup, Tag

from src.mechanics.combat_rules import nominal_all_heads
from src.data_import.limbusdeck_parser import wiki_skill_table, _clean

SINS = ("Wrath", "Lust", "Sloth", "Gluttony", "Gloom", "Pride", "Envy")
RESISTANCE_LEVELS = ("Fatal", "Weak", "Normal", "Endured", "Ineffective")

_POWER_RE = re.compile(
    r"\bBase Power\s+(\d+)\s*\+\s*Coin\s*x\s*"
    r"([+-]\s*\d+)\s*=\s*Max\s+(\d+)",
    re.IGNORECASE,
)
_COST_RE = re.compile(
    r"\b(" + "|".join(SINS) + r")\s*[\u00d7x]\s*(\d+)",
    re.IGNORECASE,
)
_SANITY_RE = re.compile(r"\bSanity\s+(\d+)(?:\s*/\s*(\d+))?(?=\s|$)", re.IGNORECASE)


def _text(node: Tag | None) -> str | None:
    if node is None:
        return None
    value = node.get_text(" ", strip=True)
    return value or None


def _coin_count(block: Tag | None) -> int | None:
    """Count icons only in the stat cell labeled 'Coin', not effect descriptions."""
    if block is None:
        return None
    for label in block.select("p"):
        if _text(label) != "Coin":
            continue
        parent = label.parent
        if not isinstance(parent, Tag):
            continue
        icons = parent.select("svg.lucide-coins")
        if icons:
            return len(icons)
    return None


def _parse_skill(block: Tag | None) -> dict[str, Any]:
    if block is None:
        return {
            "name": None,
            "description_raw": None,
            "numeric": None,
            "extraction_status": "missing",
        }

    raw = _text(block)
    match = _POWER_RE.search(raw or "")
    count = _coin_count(block)
    numeric = None

    if match:
        base = int(match.group(1))
        coin_power = int(match.group(2).replace(" ", ""))
        displayed = int(match.group(3))
        calculated = nominal_all_heads(base, coin_power, count)
        numeric = {
            "base_power": base,
            "coin_power": coin_power,
            "coin_count": count,
            "max_power_displayed": displayed,
            "max_power_calculated": calculated,
            "power_formula_matches_display": (
                calculated == displayed if calculated is not None else None
            ),
            "source": "limbusdeck_visible_html",
            "verified_in_game": False,
        }

    return {
        "name": _text(block.select_one("h3")),
        "description_raw": raw,
        "numeric": numeric,
        "extraction_status": "html_visible" if raw else "empty_html",
    }


def _parse_resistances(hero_text: str) -> dict[str, str]:
    if "Resistance" not in hero_text:
        return {}
    region = hero_text.split("Resistance", 1)[1]
    result: dict[str, str] = {}
    for sin in SINS:
        match = re.search(
            rf"\b{re.escape(sin)}\s+({'|'.join(RESISTANCE_LEVELS)})\b",
            region,
            re.IGNORECASE,
        )
        if match:
            result[sin.lower()] = match.group(1).capitalize()
    return result


def _parse_cost(hero_text: str) -> dict[str, int]:
    if "Cost" not in hero_text:
        return {}
    region = hero_text.split("Cost", 1)[1].split("Resistance", 1)[0]
    return {sin.lower(): int(quantity) for sin, quantity in _COST_RE.findall(region)}


def parse_ego_html(
    html: str | bytes,
    *,
    source_url: str | None = None,
) -> dict[str, Any]:
    """Parse one E.G.O detail page, preserving unknowns and extraction warnings.

    Missing sections are reported in ``extraction_warnings`` instead of being
    silently treated as complete. Unavailable alternative tab descriptions
    remain ``None`` with ``pending_review`` status.

    ``source_html_sha256`` hashes the bytes supplied to this function; for
    byte-for-byte HTTP provenance, pass ``response.content``.
    """
    raw_bytes = html.encode("utf-8") if isinstance(html, str) else html
    soup = BeautifulSoup(html, "html.parser")
    warnings: list[str] = []

    hero = soup.select_one("section#hero")
    skills = soup.select_one("section#skills")
    corrosion_section = soup.select_one("section#corrosion")
    passive_section = soup.select_one("section#passive")
    for name, node in (
        ("hero", hero),
        ("skills", skills),
        ("corrosion", corrosion_section),
        ("passive", passive_section),
    ):
        if node is None:
            warnings.append(f"missing_section:{name}")

    active = (
        skills.select_one('[role="tabpanel"][data-state="active"]')
        if skills is not None
        else None
    )
    # A single Awakening is rendered directly inside section#skills.
    # Alternate-skill E.G.O use a tabpanel for each version instead.
    if skills is not None and active is None:
        if not skills.select('[role="tab"]'):
            active = skills
        else:
            warnings.append("missing_active_awakening_panel")
    awakening = _parse_skill(active)
    corrosion = _parse_skill(corrosion_section)
    if corrosion_section is None:
        corrosion["extraction_status"] = "absent_in_source"

    alternatives: list[dict[str, Any]] = []
    if skills is not None:
        panels = {
            panel.get("id"): panel
            for panel in skills.select('[role="tabpanel"]')
            if panel.get("id")
        }
        for tab in skills.select('[role="tab"]'):
            if tab.get("aria-selected") == "true":
                continue
            panel = panels.get(tab.get("aria-controls"))
            alternative = _parse_skill(panel)
            alternative["name"] = _text(tab) or alternative["name"]
            if not panel or not _text(panel):
                alternative["description_raw"] = None
                alternative["numeric"] = None
                alternative["extraction_status"] = "pending_review"
                warnings.append(
                    "alternative_skill_not_rendered:"
                    + (alternative["name"] or "unnamed")
                )
            alternatives.append(alternative)

    passive_heading = (
        _text(passive_section.select_one("h3"))
        if passive_section is not None else None
    )
    passive_paragraph = (
        passive_section.select_one("p.whitespace-pre-line")
        if passive_section is not None else None
    )
    passive_raw = _text(passive_paragraph)
    if passive_section is not None and passive_raw is None:
        warnings.append("passive_text_missing")

    hero_text = _text(hero) or ""
    sanity_match = _SANITY_RE.search(hero_text)
    sanity = (
        {
            "first_value": int(sanity_match.group(1)),
            "second_value": (
                int(sanity_match.group(2)) if sanity_match.group(2) else None
            ),
            "source": "limbusdeck_hero_html",
            "semantic_interpretation_verified": False,
        }
        if sanity_match else None
    )
    costs = _parse_cost(hero_text)
    resistances = _parse_resistances(hero_text)
    if hero is not None and sanity is None:
        warnings.append("sanity_missing")
    if hero is not None and not costs:
        warnings.append("resource_cost_missing")
    if hero is not None and len(resistances) != len(SINS):
        warnings.append(f"resistances_incomplete:{len(resistances)}/7")

    for key, skill in (("awakening", awakening), ("corrosion", corrosion)):
        if key == "corrosion" and corrosion_section is None:
            continue  # Absence is recorded, not treated as a numeric parse failure.
        if skill["numeric"] is None:
            warnings.append(f"{key}_numeric_missing")
        elif skill["numeric"]["power_formula_matches_display"] is False:
            warnings.append(f"{key}_power_inconsistent")
        elif skill["numeric"]["coin_count"] is None:
            warnings.append(f"{key}_coin_count_missing")

    return {
        "display_name": _text(soup.select_one("h1")),
        "source_url": source_url,
        "source_html_sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "awakening": awakening,
        "alternative_skills": alternatives,
        "corrosion": corrosion,
        "passive": {
            "name": passive_heading,
            "description_raw": passive_raw,
            "extraction_status": "html_visible" if passive_raw else "missing",
        },
        "resource_cost": costs,
        "sanity_display": sanity,
        "resistance_display": resistances,
        "source_standard": {
            "target_threadspin": 4,
            "source_threadspin": None,
            "threadspin_iv_verified": False,
        },
        "mechanics_verified": False,
        "extraction_warnings": warnings,
    }


def parse_ego_threadspin_iv(raw):
    """Read explicit IV components from the captured corroborating wiki view."""
    soup = BeautifulSoup(raw, "html.parser")
    panel = soup.select_one('.tiers-tabber article[role="tabpanel"][id^="IV-"]')
    if panel is None:
        return None
    heading = soup.select_one("#firstHeading")
    if heading is None:
        return None
    for popup in panel.select(".tooltip-contents"):
        popup.decompose()
    cards = [node for node in panel.find_all("div", recursive=False) if node.find("table")]
    if not 1 <= len(cards) <= 2:
        return None
    modes = [[skill for table in node.find_all("table") if (skill := wiki_skill_table(table))] for node in cards]
    if not modes[0] or len(modes) == 2 and len(modes[1]) != 1:
        return None
    for variants in modes:
        for skill in variants:
            skill["description_raw"] = " ".join(
                f"{coin} . {' '.join(lines)}" if coin is not None else " ".join(lines)
                for coin, lines in skill["source_rows"]
            ) or None
            skill["extraction_status"] = "wiki_explicit_threadspin_iv"
    passive_heading = next((tag for tag in panel.find_all("div", recursive=False) if _text(tag) == "Passive"), None)
    passive_node = passive_heading.find_next_sibling("div") if passive_heading else None
    passive_name_tag = (passive_node.select_one(".skillgrad-font") or passive_node.find(["b", "strong"])) if passive_node else None
    passive = None
    if passive_node is not None and (passive_name := _text(passive_name_tag)):
        text = _text(passive_node)
        if text.startswith(passive_name):
            passive = {"name": passive_name, "description_raw": _clean(text[len(passive_name):]),
                       "extraction_status": "wiki_explicit_threadspin_iv"}
    cost = _wiki_cost_table(soup, "Cost")
    overclock = _wiki_cost_table(soup, "Cost (Overclock)")
    return {"display_name": _text(heading), "awakening": modes[0][0], "alternative_skills": modes[0][1:],
            "corrosion": modes[1][0] if len(modes) == 2 else None, "passive": passive,
            "mode_costs": cost, "overclock_cost": overclock,
            "wiki_panel_id": panel["id"]}


def _wiki_cost_table(soup, heading):
    for table in soup.find_all("table"):
        first = table.find("tr")
        if _text(first) != heading:
            continue
        data = {}
        for row in table.find_all("tr")[1:]:
            cells = row.find_all(["td", "th"], recursive=False)
            if not cells:
                continue
            label = _text(cells[0])
            if label == "Sanity":
                data["sanity"] = [int(value) for cell in cells[1:] for value in re.findall(r"\b\d+\b", _text(cell))]
            if label == "E.G.O Resources":
                images = row.find_all("img", alt=re.compile(r"^LcbSin\w+\.png$"))
                amounts = re.findall(r"\bx\s*(\d+)", _text(row))
                if len(images) == len(amounts):
                    data["sin"] = {img["alt"][6:-4].lower(): int(amount) for img, amount in zip(images, amounts, strict=True)}
        return data
    return {}
