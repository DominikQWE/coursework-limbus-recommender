"""Read-only LimbusDeck HTML parser (saved HTML or Chrome view-source HTML).

Extracts visible values as source candidates. It does NOT assert Level 65,
Uptie IV or any other target progression from the page alone.
"""
from __future__ import annotations

import re
import gzip
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

from bs4 import BeautifulSoup

from src.mechanics.combat_rules import nominal_all_heads

SOURCE_URL = "https://limbusdeck.com/en/database/identities/wedge-office-fixer-don-quixote"
_LEVEL_DISPLAY = re.compile(r"\b(\d+)\s*\(\s*(\d+)\s*([+−-])\s*(\d+)\s*\)")
_COIN_ICONS = {"Coin.png": "ordinary", "Coin - Unbreakable.png": "unbreakable",
               "Coin - Excision.png": "excision", "Coin - Sever.png": "sever", "Coin - Erasure.png": "erasure"}


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _text(tag: Any) -> str:
    return _clean(tag.get_text(" ", strip=True)) if tag else ""


def read_limbusdeck_html(path):
    raw = path.read_bytes()
    return gzip.decompress(raw) if path.suffix == ".gz" else raw


def catalog_name_key(text):
    value = unicodedata.normalize("NFKD", text or "")
    return "".join(char for char in value.casefold() if char.isalnum())


def split_level_display(text):
    if match := _LEVEL_DISPLAY.search(text):
        level, base, sign, magnitude = match.groups()
        modifier = int(magnitude) if sign == "+" else -int(magnitude)
        if int(level) == int(base) + modifier:
            return int(level), int(base), modifier
    return None, None, None


def wiki_numeric_index(raw, required_columns):
    """Read a named-column source table, retaining exact lookup rows."""
    document = BeautifulSoup(raw, "html.parser")
    result = {}
    ambiguous = set()
    for table in document.find_all("table"):
        first = table.find("tr")
        columns = [_text(cell) for cell in first.find_all("th", recursive=False)] if first else []
        if not set(required_columns) <= set(columns) or "Name" not in columns:
            continue
        for row in table.find_all("tr")[1:]:
            cells = row.find_all("td", recursive=False)
            if len(cells) != len(columns):
                continue
            values = dict(zip(columns, map(_text, cells), strict=True))
            key = catalog_name_key(values["Name"])
            if key in result:
                ambiguous.add(key)
            link = cells[columns.index("Name")].find("a", href=True)
            result[key] = {"name": values["Name"], "row_href": link["href"] if link else None,
                           **{column: values[column] for column in required_columns}}
    return {key: value for key, value in result.items() if key not in ambiguous}


def wiki_skill_table(table):
    """Extract source game values and ordered clauses, excluding tooltip expansions."""
    row = table.find("tr")
    cells = row.find_all("td", recursive=False) if row else []
    if len(cells) != 2 or not (heading := cells[1].select_one(".skillgrad-font")):
        return None
    art, body = cells
    level_icon = body.find("img", alt=re.compile(r"^Skill(?:Attack|Defense)\.png$"), recursive=False)
    shown, base_level, modifier = split_level_display(str(level_icon.next_sibling) if level_icon else "")
    icons = [img.get("alt") for img in body.find_all("img", recursive=False)]
    coins = [_COIN_ICONS.get(alt) for alt in icons if alt and alt.startswith("Coin") and not alt.startswith("CoinEffect")]
    power = re.fullmatch(r"(\d+)\s*([+−-])\s*(\d+)", _text(art))
    weight = next((part for tag in body.find_all("font", recursive=False)
                   if (part := re.fullmatch(r"Atk Weight\s+(⯀+)", _text(tag)))), None)
    art_icons = [image.get("alt", "") for image in art.find_all("img")]
    sin = next((match[1] for icon in art_icons if (match := re.fullmatch(
        r"(Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)\d\.png", icon))), None)
    attack = next((icon.removesuffix(".png") for icon in art_icons if icon in {"Slash.png", "Pierce.png", "Blunt.png"}), None)
    numbers = {"base_power": int(power[1]) if power else None,
               "coin_power": (1 if power[2] == "+" else -1) * int(power[3]) if power else None,
               "coin_count": len(coins) if coins else None, "coin_kinds": coins or None,
               "attack_weight": len(weight[1]) if weight else None, "sin": sin, "attack_type": attack,
               "offense_level": shown if level_icon and level_icon["alt"] == "SkillAttack.png" else None,
               "offense_level_base": base_level if level_icon and level_icon["alt"] == "SkillAttack.png" else None,
               "offense_level_modifier": modifier if level_icon and level_icon["alt"] == "SkillAttack.png" else None,
               "defense_level": shown if level_icon and level_icon["alt"] == "SkillDefense.png" else None,
               "defense_level_base": base_level if level_icon and level_icon["alt"] == "SkillDefense.png" else None,
               "defense_level_modifier": modifier if level_icon and level_icon["alt"] == "SkillDefense.png" else None}
    return {"name": _text(heading), **numbers, "source_rows": _wiki_skill_rows(body, heading, len(coins))}


def _wiki_skill_rows(body, heading, coin_count):
    # The first break after the title separates the static stats from the description.
    header_end = next((node for node in heading.parent.next_siblings if getattr(node, "name", None) == "br"), None)
    if header_end is None:
        return []
    rows = []
    text = []

    def flush(coin=None):
        if clause := _clean(" ".join(text)):
            rows.append((coin, [clause]))
        text.clear()

    for node in header_end.next_siblings:
        if getattr(node, "name", None) == "br":
            flush()
            continue
        if getattr(node, "name", None) == "div" and (badge := node.find("img", alt=re.compile(r"^CoinEffect\d+\.png$"))):
            flush()
            coin = int(re.search(r"\d+", badge["alt"])[0])
            if not 1 <= coin <= coin_count:
                continue
            for child in node.children:
                if getattr(child, "name", None) == "br":
                    flush(coin)
                else:
                    text.append(_text(child) if getattr(child, "name", None) else str(child))
            flush(coin)
        else:
            text.append(_text(node) if getattr(node, "name", None) else str(node))
    flush()
    return rows


def wiki_identity_skill_numbers(raw):
    doc = BeautifulSoup(raw, "html.parser")
    for tooltip in doc.select(".tooltip-contents"):
        tooltip.decompose()
    values, conflicts = {}, set()
    for table in doc.select('[id="mw-customcollapsible-ut4"] table'):
        if skill := wiki_skill_table(table):
            skill.pop("source_rows")
            key = catalog_name_key(skill["name"])
            if key in values and values[key] != skill:
                conflicts.add(key)
            values[key] = skill
    return {key: row for key, row in values.items() if key not in conflicts}


def linked_skill_numbers(component, card, skill_table, linked, *, sparse_defaults=None):
    """Match a tier-IV stat row through the source card's explicit skill links."""
    group = component["group"]
    numbers = component["numbers"]
    if group == "skills":
        ids = [entry["skillId"] for entry in linked.get("attackSkills", ()) if entry["slot"] == component["source_slot"]]
    elif group == "defense_skills":
        ids = linked.get("defenseSkills") or ()
    elif group in {"awakening", "corrosion"}:
        ids = [linked.get(f"{group}Skill")]
    elif card["kind"] == "identity" and group == "alternative_skills":
        # Some variant IDs are absent from the deck slots. Stay within the owning card.
        ids = [row["id"] for key, row in skill_table.items() if key.startswith(str(linked["id"])) and len(key) == 7]
    else:
        return None
    matches = []
    for skill_id in ids:
        skill = skill_table.get(str(skill_id))
        if not skill or not (stats := _tier_row(skill["stats"])) or not (description := _tier_row(skill["levels"])):
            continue
        if not numeric_skill_name_matches(component, description["name"]):
            continue
        if tuple(numbers[name] for name in ("base_power", "coin_power", "coin_count")) != tuple(
            stats.get(name) for name in ("base", "coin", "coins")
        ):
            continue
        if any(value and value.casefold() != skill[key] for name, key in (
            ("sin", "sin"), ("attack_type", "attackType"), ("defense_type", "defType"),
        ) if (value := numbers.get(name))):
            continue
        matches.append((skill, stats))
    if len(matches) != 1:
        return None
    skill, row = matches[0]
    level_type = {"guard": "defense_level", "evade": "defense_level", "counter": "offense_level",
                  "attack": "offense_level"}.get(skill["defType"])
    defaults = sparse_defaults or {}
    values = {"attack_weight": row.get("weight", defaults.get("weight"))} if level_type else {}
    if level_type and (modifier := row.get("levelCorrection", defaults.get("levelCorrection"))) is not None:
        values.update({level_type: 65 + modifier, f"{level_type}_base": 65, f"{level_type}_modifier": modifier})
    return values, skill, row


def _tier_row(rows):
    eligible = [row for row in rows if row["level"] <= 4]
    return max(eligible, key=lambda row: row["level"], default=None)


def sparse_skill_stat_controls(skill_table, details):
    """Compare compact rows to expanded controls by ID and tier-IV power vector."""
    pairs = {"weight": [], "levelCorrection": []}
    for card in details:
        for skill in (*card.get("skills", {}).values(), *card.get("awakeningSkills", ()), *card.get("corrosionSkills", ())):
            tier = _merge_tier_fields(skill["data"])
            if not tier or not (historical := skill_table.get(tier["id"])) or "coins" not in tier:
                continue
            row = _tier_row(historical["stats"])
            if (not row or tier.get("defType") != historical["defType"] or
                    (tier.get("baseValue"), tier.get("coinValue"), len(tier["coins"])) !=
                    (row.get("base"), row.get("coin"), row.get("coins"))):
                continue
            for compact, explicit in (("weight", "atkWeight"), ("levelCorrection", "levelCorrection")):
                if type(tier.get(explicit)) is int:
                    pairs[compact].append({"skill_id": tier["id"], "omitted": compact not in row,
                                           "compact": row.get(compact), "explicit": tier[explicit]})
    return pairs


def numeric_skill_name_matches(component, name):
    local, source = catalog_name_key(component["name"]), catalog_name_key(name)
    if local == source:
        return True
    return (component.get("source_slug") == "red-eyes-(open)-ryoshu"
            and component["group"] in {"awakening", "corrosion"}
            and (local, source) == ("redeyes", "redeyesopen"))


def current_catalog_skill_stats(component, card_id, entry, indexes, details):
    """Find the mode and skill, then resolve explicit numerical fields at tier IV."""
    group = component["group"]
    if component["kind"] == "identity":
        # The same index also lists conditional skills with zero deck copies.
        base_ids = [row["id"] for row in entry["skillTypes"] if row.get("num", 0) > 0]
        defense_ids = {row["id"] for row in entry.get("defenseSkillTypes") or ()}
        all_skills = details.get("skills", {})
        if group == "skills":
            slot = component["source_slot"]
            keys = [base_ids[slot - 1]] if type(slot) is int and 1 <= slot <= len(base_ids) else []
            index_fields = [str(slot)]
        elif group == "defense_skills":
            keys = sorted(defense_ids)
            index_fields = []
        else:
            keys = sorted(set(all_skills) - set(base_ids) - defense_ids)
            index_fields = [key for key in indexes if re.fullmatch(r"[1-4]-\d+", key)]
        candidates = [(key, all_skills[key]) for key in keys if key in all_skills]
    else:
        detail_group = {"awakening": "awakeningSkills", "corrosion": "corrosionSkills",
                        "alternative_skills": "awakeningSkills"}[group]
        available = details.get(detail_group, ())
        if group == "alternative_skills":
            available = available[1:]
        elif group == "awakening":
            available = available[:1]
        candidates = [(None, skill) for skill in available]
        index_fields = {"awakening": ["a"], "corrosion": ["c"], "alternative_skills": []}[group]

    detail_conflict = None
    for lookup in ("detail", "index"):
        matches = []
        if lookup == "detail":
            for identifier, candidate in candidates:
                tier = _merge_tier_fields(candidate["data"])
                if tier is None:
                    continue
                kinds = {"normal": "ordinary", "unbreakable": "unbreakable", "excision": "excision", "sever": "sever", "erasure": "erasure"}
                coins = tier.get("coins")
                row = {"name": tier["name"], "base": tier.get("baseValue"), "coin": tier.get("coinValue"),
                       "coins": len(coins) if coins is not None else None, "affinity": tier.get("affinity"),
                       "levelCorrection": tier.get("levelCorrection"), "attack_type": tier.get("atkType"),
                       "defense_type": tier.get("defType"), "attack_weight": tier.get("atkWeight"),
                       "coin_kinds": [kinds.get(coin.get("type")) for coin in coins] if coins is not None else None}
                matches.append((identifier or tier["id"], row))
        elif component["target_standard_verified"] and (component["kind"] == "identity" or component["tier_exception"] is None):
            matches = [(key, indexes[key]) for key in index_fields if key in indexes]
        if lookup == "detail":
            relaxed = [(identifier, row) for identifier, row in matches if _matches_current_skill(component, row, ignore_attack_type=True)]
            if len(relaxed) == 1 and not _matches_current_skill(component, relaxed[0][1]):
                identifier, row = relaxed[0]
                detail_conflict = {"source_skill_key": identifier, "source_row": row,
                                   "local_attack_type": component["numbers"]["attack_type"]}
        matches = [(identifier, skill) for identifier, skill in matches if _matches_current_skill(component, skill)]
        if len(matches) == 1:
            identifier, skill = matches[0]
            level = "defense_level" if skill.get("defense_type") in {"guard", "evade"} else "offense_level"
            fields = {key: skill.get(key) for key in ("attack_weight", "coin_kinds")}
            if (modifier := skill.get("levelCorrection")) is not None:
                fields.update({level: 65 + modifier, f"{level}_base": 65, f"{level}_modifier": modifier})
            return fields, {"source_entity_id": card_id, "source_skill_key": identifier, "source_view": lookup,
                            "raw_numerical_row": skill, "target_tier": 4,
                            "basis": "explicit_upgrades_through_tier_iv" if lookup == "detail" else "matched_current_clash_index",
                            **({"detail_conflict": detail_conflict} if detail_conflict else {})}
    return {}, {"detail_conflict": detail_conflict} if detail_conflict else {}


def _matches_current_skill(component, row, *, ignore_attack_type=False):
    numbers = component["numbers"]
    if not numeric_skill_name_matches(component, row.get("name")):
        return False
    if any(numbers.get(field) is None or numbers[field] != row.get(key) for field, key in (
        ("base_power", "base"), ("coin_power", "coin"), ("coin_count", "coins"),
    )):
        return False
    return all(not numbers.get(field) or row.get(key) is None or numbers[field].casefold() == row[key] for field, key in (
        ("sin", "affinity"), ("attack_type", "attack_type"), ("defense_type", "defense_type"),
    ) if field != "attack_type" or not ignore_attack_type)


def _merge_tier_fields(rows):
    """Merge only fields literally present in a skill's ordered progression rows."""
    if not rows or [row["uptie"] for row in rows] != sorted({row["uptie"] for row in rows}):
        return None
    if len({row["id"] for row in rows}) != 1:
        return None
    merged = {}
    for row in rows:
        if row["uptie"] > 4:
            break
        merged.update(row)
    return merged or None


def level65_calculator_convention(raw):
    doc = BeautifulSoup(raw, "html.parser")
    phrase = re.compile(r"identity skill fills in Base Power, Coin Power and Coins at Level 65 / Uptie 4, plus Offense Level", re.I)
    return next((str(tag) for tag in doc.find_all(string=phrase) if tag.parent.name != "script"), None)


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


@lru_cache(maxsize=24)
def _labeled_effect_panels(raw, allow_empty_coins=False):
    """Read only explicit labels and leaf clauses inside a visible effect panel."""
    doc = BeautifulSoup(_unwrap_view_source(raw.decode("utf-8")), "html.parser")
    panels = []
    for panel in doc.select("div.space-y-1"):
        rows = panel.find_all("div", recursive=False)
        if not rows:
            continue
        parsed = []
        for row in rows:
            spans = row.find_all("span", recursive=False)
            if len(spans) != 2 or not row.get("class") or "leading-relaxed" not in row["class"]:
                break
            label = _text(spans[0]).replace(" ", "")
            if label and not re.fullmatch(r"[1-9]\d*\.", label):
                break
            index = int(label[:-1]) if label else None
            if index is None and not spans[0].select_one("svg.lucide-coins"):
                break
            clauses = tuple(_text(item) for item in spans[1].find_all("span", recursive=False) if _text(item))
            if not clauses and _text(spans[1]):
                clauses = (_text(spans[1]),)
            parsed.append((index, clauses))
        else:
            coin_indexes = [index for index, _ in parsed if index is not None]
            ordered = sorted(set(coin_indexes)) if allow_empty_coins else list(range(1, len(coin_indexes) + 1))
            if coin_indexes == ordered:
                panels.append((_text(panel), tuple(parsed)))
    return tuple(panels)


def labeled_effect_rows(raw, component_text, coin_count=None, *, allow_empty_coins=False):
    text = _clean(component_text)
    matches = [rows for body, rows in _labeled_effect_panels(raw, allow_empty_coins) if body and body in text
               and (coin_count is None or all(index is None or index <= coin_count for index, _ in rows))]
    return matches[0] if len(matches) == 1 else ()


@lru_cache(maxsize=8)
def visible_identity_form_skills(raw):
    """Read Enhanced cards under the source slot that they replace in a form."""
    document = BeautifulSoup(_unwrap_view_source(raw.decode("utf-8")), "html.parser")
    result = []
    for card in document.select("article div.rounded-xl.border-dashed"):
        article = card.find_parent("article")
        heading = article.find("h3")
        owner = _text(heading)
        slot = re.match(r"^S\s*([123])\b", _text(article))
        header = card.find("div", recursive=False)
        label = header.find("span", string="Enhanced") if header else None
        title = _text(label.find_next_sibling("span")) if label else ""
        stats = re.search(r"\bCoin\s*:\s*(\d+)\s*x", _text(card))
        panel = card.select_one("div.space-y-1")
        if not (owner and slot and title and stats and panel):
            continue
        text = _text(panel)
        count = int(stats[1])
        relation = next((_text(node).removeprefix("Condition:").strip() for node in card.find_all("div", recursive=False)
                         if _text(node).startswith("Condition:")), None)
        result.append({"name": title, "parent_name": owner, "slot": int(slot[1]),
                       "coin_count": count, "effects_text": text, "source_omits_empty_coins": True,
                       "source_relation_text": relation})
    return tuple(result)


@lru_cache(maxsize=24)
def visible_catalog_badges(raw, kind):
    """Read the badge and affiliation markup from a pinned catalog page."""
    html = _unwrap_view_source(raw.decode("utf-8"))
    document = BeautifulSoup(re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.I | re.S), "html.parser")
    fields = []
    if hero := document.find(id="hero"):
        if kind == "identity":
            fields.extend(("entry", "status_badge", _text(tag), None)
                          for tag in hero.select('a[href*="/guides/keyword/"] [data-slot="badge"]'))
        for heading in hero.find_all(string=re.compile(r"^(?:Affiliation|Traits?)$")):
            category = "faction" if heading.strip() == "Affiliation" else "trait"
            container = heading.parent.parent
            for link in container.find_all("a", href=True):
                if category == "trait" or "/database/factions/" in link["href"]:
                    fields.append(("entry", category, _text(link), link["href"]))
            if category == "trait":
                fields.extend(("entry", category, _text(tag), None)
                              for tag in container.select('[data-slot="badge"]') if not tag.find_parent("a"))
    if kind == "ego":
        for group, panel_id in (("awakening", "skills"), ("corrosion", "corrosion")):
            node = document.find(id=panel_id)
            if node and group == "awakening" and node.select_one('[role="tab"]'):
                node = node.select_one('[role="tabpanel"][data-state="active"]')
            if node:
                fields.extend((f"{group}:0", "component_badge", _text(tag), None)
                              for tag in node.select('[data-slot="badge"]') if _text(tag) not in {"Awakening", "Corrosion"})
    return tuple(dict.fromkeys(fields))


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
    calculated_nominal_max = nominal_all_heads(base, coin_power, count)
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
    heading_name = _text(doc.find("h1"))
    if not heading_name:
        raise ValueError("Identity page H1 heading missing")
    canon = doc.find("link", rel="canonical")
    canonical = canon.get("href", "") if canon else ""
    if "/database/identities/" not in (canonical or source_url):
        raise ValueError("Not an identity detail page")
    meta = doc.find("meta", attrs={"name": "description"})
    desc = meta.get("content", "") if meta else ""
    name = heading_name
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


def identity_passive_bodies(raw):
    """Index passive paragraphs by the exact flattened source article."""
    return {text: row["body"] for text, row in identity_passive_articles(raw).items()}


def identity_passive_articles(raw):
    """Read the passive body and its separate requirement container."""
    html = _unwrap_view_source(raw.decode("utf-8-sig"))
    doc = BeautifulSoup(re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.I | re.S), "html.parser")
    bodies = {}
    for article in doc.select("article"):
        header = article.find("div", recursive=False)
        paragraphs = article.find_all("p", recursive=False)
        head_children = header.find_all(recursive=False) if header else []
        if (len(paragraphs) == 1 and [tag.name for tag in head_children] == ["span", "h3", "div"]
                and _text(head_children[0]) in {"Combat", "Support"}):
            text, body = _text(article), _text(paragraphs[0])
            if body and text.endswith(body):
                requirements = head_children[-1]
                summaries = [badge for block in article.find_all("div", recursive=False) if block is not header
                             for badge in block.find_all("span", attrs={"data-slot": "badge"}, recursive=False)]
                bodies[text] = {"body": body, "requirement_header": _text(requirements),
                                "badges": [_text(b) for b in requirements.find_all("button", recursive=False)],
                                "summary_badges": [_text(b) for b in summaries]}
    return bodies


def current_passive_record(component, details):
    group = {"combat": "combatPassives", "support": "supportPassives"}.get(component["passive"]["role"])
    tier = max((row for row in details.get(group, ()) if row["uptie"] <= 4), key=lambda row: row["uptie"], default=None)
    if tier is None:
        return None
    records = details.get("passiveData", {})
    matches = [(key, records[key]) for key in tier["passives"] if key in records
               and catalog_name_key(records[key]["name"]) == catalog_name_key(component["name"])]
    return matches[0] if len(matches) == 1 else None


def catalog_detail_fields(raw, kind, snapshot):
    """Read fixed fields inside the source header and matched skill stat blocks."""
    html = _unwrap_view_source(raw.decode("utf-8-sig"))
    doc = BeautifulSoup(re.sub(r"<script\b[^>]*>.*?</script>", "", html, flags=re.I | re.S), "html.parser")
    hero = doc.find(id="hero")
    image = doc.find("meta", property="og:image")
    canonical = doc.find("link", rel="canonical")
    source_view = {"canonical_url": canonical.get("href") if canonical else None,
                   "image_url": image.get("content") if image else None}
    panels = {}
    if kind == "ego":
        section = doc.find(id="skills")
        active = section.select_one('[role="tabpanel"][data-state="active"]') if section else None
        if section is not None and active is None and not section.select('[role="tab"]'):
            active = section
        panels["awakening", 0] = active
        panels["corrosion", 0] = doc.find(id="corrosion")
        if section:
            tabs = section.select('[role="tab"]:not([aria-selected="true"])')
            for index, tab in enumerate(tabs):
                panels["alternative_skills", index] = section.find(id=tab.get("aria-controls"))
        source_view["corrosion_section_present"] = doc.find(id="corrosion") is not None
        fields = {}
    else:
        text = _text(hero).partition(" Stats ")[2]
        speed = re.search(r"\bSpeed\s+(\d+)\s*[~–-]\s*(\d+)", text)
        hp = re.search(r"\bHP\s+(\d+)", text)
        resistance = text.partition("Resistance ")[2].partition(" Stagger Threshold")[0]
        level = re.search(r"\bDefense (?:Level|Lv)\s+(\d+)(?:\s*\(\s*\d+\s*[+−-]\s*\d+\s*\))?", text)
        _, base, modifier = split_level_display(level[0]) if level else (None, None, None)
        fields = {"hp": int(hp[1]) if hp else None, "speed_min": int(speed[1]) if speed else None,
                  "speed_max": int(speed[2]) if speed else None, "defense_level": int(level[1]) if level else None,
                  "defense_level_base": base, "defense_level_modifier": modifier,
                  "physical_resistances": dict(re.findall(
                      r"\b(Slash|Pierce|Blunt)\s+(Fatal|Weak|Normal|Endured|Ineffective)\b", resistance)),
                  "factions": [{"name": _text(tag), "href": tag["href"]}
                               for tag in hero.select('a[href*="/database/factions/"]')] if hero else None}
        source_view["identity_level"] = base
        for group in ("skills", "defense_skills", "alternative_skills"):
            choices = (doc.select("article div.rounded-xl.border-dashed") if group == "alternative_skills"
                       else doc.select("article"))
            for index, item in enumerate(snapshot.get(group) or []):
                matches = [tag for tag in choices if (
                    _text(tag.find("h3")) == item["name"] and _text(tag).startswith(item.get("text", ""))
                    if group != "alternative_skills" else
                    _text(tag).startswith(f"Enhanced {item['name']} ")
                )]
                panels[group, index] = matches[0] if len(matches) == 1 else None
    return fields, {key: _visible_skill_numbers(panel, kind, key[0]) for key, panel in panels.items()}, source_view


def _visible_skill_numbers(panel, kind, group):
    if panel is None:
        return {}
    children = panel.find_all("div", recursive=False)
    blocks = children[0].find_all("div", recursive=False) if group in {"skills", "defense_skills"} and children else children
    if kind == "ego":
        header = panel.find("h3")
        badges = [_text(badge) for badge in panel.select('[data-slot="badge"]')]
        stat = " ".join(_text(label.parent) for label in panel.find_all("p")
                        if _text(label) in {"Base Power", "Coin", "Max", "Offense Level", "Atk Weight", "Attack Weight"})
    else:
        header_block = blocks[0] if blocks else None
        badges = [_text(badge) for badge in header_block.select('[data-slot="badge"]')] if header_block else []
        if group == "alternative_skills" and header_block:
            badges.extend(header_block.stripped_strings)
        if group == "defense_skills" and header_block:
            name = panel.find("h3")
            badges.extend(_text(child) for child in header_block.find_all(["span", "div"], recursive=False)
                          if name not in child.descendants and child is not name)
        stat_tag = next((tag for tag in (*blocks, *children) if any(
            re.match(r"^Base Power\s*:?\s*-?\d", _text(child)) for child in tag.find_all("span", recursive=False)
        )), None)
        stat = _text(stat_tag)
    base = re.search(r"\bBase Power\s*:?\s*(-?\d+)", stat)
    coin = re.search(r"\bCoin\s*:?\s*(?:(\d+)\s*[x×]|[x×]\s*(\d+))\s*([+-])\s*(\d+)", stat)
    weight = re.search(r"\b(?:Atk|Attack) Weight\s*:?\s*(\d+)", stat)
    offense = re.search(r"\bOff(?:ense)?(?: Level|\. Lv)\s*:?\s*(\d+)(?:\s*\(\s*\d+\s*[+−-]\s*\d+\s*\))?", stat)
    _, offense_base, offense_modifier = split_level_display(offense[0]) if offense else (None, None, None)
    link = panel.find("a", href=re.compile("clash-calculator"))
    query = parse_qs(urlparse(link["href"]).query) if link else {}
    alv = query.get("alv", [""])[0]
    power = int(coin[3] + coin[4]) if coin else None
    effect_panel = next((block for block in blocks[2:] if "rounded-xl" in block.get("class", ())
                         and "bg-muted" in block.get("class", ())), None) if group == "skills" else None
    return {"base_power": int(base[1]) if base else None, "coin_count": int(coin[1] or coin[2]) if coin else None,
            "coin_power": power, "coin_polarity": ("negative" if power < 0 else "positive" if power > 0 else "zero")
            if power is not None else None,
            "attack_weight": int(weight[1]) if weight else None, "offense_level": int(offense[1]) if offense else None,
            "offense_level_base": offense_base, "offense_level_modifier": offense_modifier,
            "calculator_attacker_level": int(alv) if alv.isdigit() else None,
            "calculator_href": link["href"] if link else None, "calculator_skill_id": query.get("aid", [None])[0],
            "calculator_skill_vector": query.get("a", [None])[0],
            "visible_effect_text": _text(effect_panel) if effect_panel else None, "coin_kinds": None,
            "sin": next((tag for tag in badges if tag in {"Wrath", "Lust", "Sloth", "Gluttony", "Gloom", "Pride", "Envy"}), None),
            "attack_type": next((tag for tag in badges if tag in {"Slash", "Pierce", "Blunt"}), None),
            "defense_type": next((tag for tag in badges if tag in {"Guard", "Evade", "Counter"}), None)}
