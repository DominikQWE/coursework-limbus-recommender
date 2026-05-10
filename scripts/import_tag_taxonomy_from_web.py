"""
MVP 0.6.13 — Effect/status/unique-mechanic tag taxonomy (wiki discovery + seed mining).

MVP 0.6.14.3 — Taxonomy CSV schema includes ``audit_strength``, ``audit_expected_when``,
``audit_notes``; importer preserves manual audit fields on ``--mode seed`` and writes them on auto/web.

Does NOT modify identities_seed.csv or identities_seed_auto.csv.

Run from project root:

    python scripts/import_tag_taxonomy_from_web.py --mode seed
    python scripts/import_tag_taxonomy_from_web.py --mode web
    python scripts/import_tag_taxonomy_from_web.py --mode audit-tags
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import pandas as pd
import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"
BACKUPS_DIR = INTERIM / "backups"

TEMPLATE_PATH = INTERIM / "effect_tag_taxonomy_template.csv"
MANUAL_PATH = INTERIM / "effect_tag_taxonomy.csv"
AUTO_PATH = INTERIM / "effect_tag_taxonomy_auto.csv"
SOURCES_PATH = INTERIM / "effect_tag_taxonomy_sources.csv"
SEED_MANUAL_PATH = INTERIM / "identities_seed.csv"
SEED_AUTO_PATH = INTERIM / "identities_seed_auto.csv"

TAXONOMY_COLUMNS = [
    "tag",
    "display_name",
    "category",
    "scope",
    "description",
    "is_core_status",
    "is_unique_mechanic",
    "is_buff",
    "is_debuff",
    "is_resource",
    "related_tags",
    "aliases",
    "source_url",
    "source_note",
    "is_verified",
    "audit_strength",
    "audit_expected_when",
    "audit_notes",
]

TAG_FIELDS = [
    "status_tags",
    "passive_tags",
    "ego_focus",
    "skill_1_effect_tags",
    "skill_2_effect_tags",
    "skill_3_effect_tags",
    "defense_skill_effect_tags",
]

UNKNOWN_MARKERS = frozenset(
    {
        "",
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)

WIKI_GG = "https://limbuscompany.wiki.gg"
WIKI_GG_WIKI = f"{WIKI_GG}/wiki"
WIKI_GG_API = f"{WIKI_GG}/api.php"
FANDOM_WIKI = "https://limbuscompany.fandom.com/wiki"

HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LCTagTaxonomyImporter/0.1)",
    "Accept-Language": "en-US,en;q=0.9",
}

HTTP_HEADERS_BROWSER = {
    **HTTP_HEADERS,
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
}

# Wiki.gg category/list pages to crawl (titles may 404 if renamed — script tolerates).
# Category titles for MediaWiki API (underscores OK).
WIKI_GG_CATEGORY_API = [
    "Category:Mechanics",
    "Category:Passive_Effects",
    "Category:Status_Effects",
    "Category:Buffs",
    "Category:Debuffs",
    "Category:Keywords",
    "Category:Combat_Mechanics",
]

# Fallback HTML category/list paths when API is unreachable.
WIKI_GG_CATEGORY_SEEDS = list(WIKI_GG_CATEGORY_API) + [
    "Mechanics",
    "Status_Effects",
]

EXCLUDED_TITLE_PREFIXES = (
    "category:",
    "file:",
    "template:",
    "module:",
    "help:",
    "special:",
    "mediawiki:",
    "user:",
    "talk:",
    "project:",
)


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def slugify_tag(text: str) -> str:
    s = text.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_") or "unknown"


def parse_bool_cell(val: Any) -> bool:
    s = str(val).strip().lower()
    return s in {"true", "1", "yes"}


def empty_taxonomy_row() -> dict[str, str]:
    return {c: "" for c in TAXONOMY_COLUMNS}


def taxonomy_row(
    *,
    tag: str,
    display_name: str,
    category: str,
    scope: str,
    description: str,
    is_core_status: bool = False,
    is_unique_mechanic: bool = False,
    is_buff: bool = False,
    is_debuff: bool = False,
    is_resource: bool = False,
    related_tags: str = "",
    aliases: str = "",
    source_url: str = "",
    source_note: str = "",
    is_verified: bool = False,
    audit_strength: str = "",
    audit_expected_when: str = "",
    audit_notes: str = "",
) -> dict[str, str]:
    r = empty_taxonomy_row()
    r["tag"] = tag
    r["display_name"] = display_name
    r["category"] = category
    r["scope"] = scope
    r["description"] = description
    r["is_core_status"] = str(bool(is_core_status))
    r["is_unique_mechanic"] = str(bool(is_unique_mechanic))
    r["is_buff"] = str(bool(is_buff))
    r["is_debuff"] = str(bool(is_debuff))
    r["is_resource"] = str(bool(is_resource))
    r["related_tags"] = related_tags
    r["aliases"] = aliases
    r["source_url"] = source_url
    r["source_note"] = source_note
    r["is_verified"] = str(bool(is_verified))
    r["audit_strength"] = audit_strength
    r["audit_expected_when"] = audit_expected_when
    r["audit_notes"] = audit_notes
    return r


def row_subset_taxonomy_columns(row: dict[str, Any]) -> dict[str, str]:
    """Project to ``TAXONOMY_COLUMNS`` for CSV writers."""
    out: dict[str, str] = {}
    for k in TAXONOMY_COLUMNS:
        v = row.get(k, "")
        if v is None or (isinstance(v, float) and pd.isna(v)):
            out[k] = ""
        else:
            out[k] = str(v).strip()
    return out


def manual_core_rows() -> list[dict[str, str]]:
    """Verified manual taxonomy baseline (MVP 0.6.13). Love/Hate is NOT aliased to charge."""
    note = "manual_core_taxonomy_mvp_0_6_13"
    rows: list[dict[str, str]] = []

    def st(tag: str, dn: str, desc: str = "", related: str = "", aliases: str = "") -> None:
        rows.append(
            taxonomy_row(
                tag=tag,
                display_name=dn,
                category="status",
                scope="combat",
                description=desc or f"Core combat status: {dn}.",
                is_core_status=True,
                related_tags=related,
                aliases=aliases,
                source_note=note,
                is_verified=True,
            )
        )

    st("bleed", "Bleed", related="bleed_count")
    st("bleed_count", "Bleed Count", related="bleed")
    st("rupture", "Rupture", related="rupture_count")
    st("rupture_count", "Rupture Count", related="rupture")
    st("tremor", "Tremor", related="tremor_count;tremor_burst")
    st("tremor_count", "Tremor Count", related="tremor;tremor_burst")
    st("tremor_burst", "Tremor Burst", related="tremor;tremor_count")
    st("burn", "Burn")
    st("sinking", "Sinking", related="sinking_count")
    st("sinking_count", "Sinking Count", related="sinking")
    st("poise", "Poise", related="poise_count")
    st("poise_count", "Poise Count", related="poise")
    rows.append(
        taxonomy_row(
            tag="charge",
            display_name="Charge",
            category="resource",
            scope="combat",
            description="Generic Charge resource (distinct from Love/Hate unique mechanic).",
            is_resource=True,
            related_tags="charge_count",
            aliases="Charge",
            source_note=note,
            is_verified=True,
        )
    )
    rows.append(
        taxonomy_row(
            tag="charge_count",
            display_name="Charge Count",
            category="resource",
            scope="combat",
            description="Generic Charge count/potency wording (not Love/Hate Count).",
            is_resource=True,
            related_tags="charge",
            aliases="Charge Count",
            source_note=note,
            is_verified=True,
        )
    )

    def bf(tag: str, dn: str, cat: str = "buff") -> None:
        rows.append(
            taxonomy_row(
                tag=tag,
                display_name=dn,
                category=cat,
                scope="combat",
                description=f"Combat {cat}: {dn}.",
                is_buff=(cat == "buff"),
                is_debuff=(cat == "debuff"),
                source_note=note,
                is_verified=True,
            )
        )

    for t, d in [
        ("haste", "Haste"),
        ("bind", "Bind"),
        ("paralyze", "Paralyze"),
        ("protection", "Protection"),
        ("damage_up", "Damage Up"),
        ("damage_down", "Damage Down"),
        ("offense_level_up", "Offense Level Up"),
        ("defense_level_up", "Defense Level Up"),
        ("attack_power_up", "Attack Power Up"),
        ("pierce_dmg_up", "Pierce Damage Up"),
        ("blunt_dmg_up", "Blunt Damage Up"),
        ("slash_dmg_up", "Slash Damage Up"),
    ]:
        cat = "debuff" if t == "bind" or t == "paralyze" else "buff"
        if t in {"damage_down"}:
            cat = "debuff"
        bf(t, d, cat=cat)

    rows.append(
        taxonomy_row(
            tag="damage_bonus",
            display_name="Damage Bonus",
            category="skill_modifier",
            scope="combat",
            description="Percentage or conditional damage bonus (often tagged as damage_bonus in seed).",
            is_buff=True,
            related_tags="damage_up",
            aliases="Deal +X% damage",
            source_note=note,
            is_verified=True,
        )
    )

    def sm(tag: str, dn: str, desc: str, **kw: Any) -> None:
        rows.append(
            taxonomy_row(
                tag=tag,
                display_name=dn,
                category="skill_modifier",
                scope="combat",
                description=desc,
                source_note=note,
                is_verified=True,
                **kw,
            )
        )

    sm("coin_power", "Coin Power", "Skill coin power modifiers.")
    sm("clash_power", "Clash Power", "Clash power modifiers.")
    sm("base_power", "Base Power", "Base skill power.")
    sm("final_power", "Final Power", "Final skill power.")
    sm("coin_reuse", "Reuse Coin", "Coin reuse mechanics.")
    sm(
        "unbreakable_coin",
        "Unbreakable Coin",
        "Unbreakable coin skill property.",
    )
    sm(
        "attack_weight",
        "Attack Weight",
        "Attack weight / atk weight mechanics.",
        related_tags="atk_weight_scaling",
        aliases="Atk Weight;Attack Weight",
    )
    sm(
        "atk_weight_scaling",
        "Attack Weight Scaling",
        "Scaling tied to attack weight (seed naming).",
        related_tags="attack_weight",
    )
    sm("speed", "Speed", "Speed-related skill effects.")
    sm(
        "speed_difference",
        "Speed Difference",
        "Effects keyed on speed difference.",
        related_tags="speed_scaling_damage",
    )
    sm(
        "speed_scaling_damage",
        "Speed Scaling Damage",
        "Damage scales with speed.",
        related_tags="speed_difference",
    )

    sm("hp_heal", "HP Heal", "HP healing.", related_tags="healing;self_heal_on_hit", aliases="Heal HP")
    sm("sp_heal", "SP Heal", "SP healing.")
    sm("sp_loss", "SP Loss", "SP loss / damage.", is_debuff=True)

    uniq = [
        ("nails", "Nails", "N Corp. nails mechanic."),
        ("gaze", "Gaze", "Gaze mechanic."),
        ("fanatic", "Fanatic", "Fanatic state."),
        ("bloodfeast", "Bloodfeast", "Bloodfeast resource/mechanic."),
        ("hardblood", "Hardblood", "Hardblood / blood armor style mechanic."),
        ("deathrite", "Deathrite", "Deathrite mechanic."),
        ("linebreaker", "Linebreaker", "Linebreaker."),
        ("strider", "Strider", "Strider identity mechanic (generic)."),
        ("strider_wu", "Strider (Wu)", "Heishou Wu strider branch."),
        ("strider_mao", "Strider (Mao)", "Heishou Mao strider branch."),
        ("tianjiu_stars_blade", "Tianjiu Stars Blade", "Tianjiu / stars blade mechanic."),
        ("borrowed_time", "Borrowed Time", "Borrowed Time."),
        (
            "love_hate",
            "Love/Hate",
            "Unique Love/Hate mechanic — NOT generic Charge (do not alias to charge).",
            {"is_unique_mechanic": True, "is_resource": True, "related_tags": "love_hate_count"},
        ),
        (
            "love_hate_count",
            "Love/Hate Count",
            "Love/Hate count — distinct from charge_count.",
            {"is_unique_mechanic": True, "is_resource": True, "related_tags": "love_hate"},
        ),
        ("hysteria", "Hysteria", "Hysteria stacks/mechanic.", {"is_unique_mechanic": True}),
        ("magical_arcana", "Magical Arcana", "Magical Arcana stacks.", {"is_unique_mechanic": True}),
        (
            "shimmering_bloodfiend",
            "Shimmering Bloodfiend",
            "Combined shimmering + bloodfiend theme mechanic.",
            {"is_unique_mechanic": True, "related_tags": "shimmering;bloodfiend"},
        ),
        ("shimmering", "Shimmering", "Shimmering (component).", {"is_unique_mechanic": True}),
        ("bloodfiend", "Bloodfiend", "Bloodfiend (component).", {"is_unique_mechanic": True}),
        ("responsibility", "Responsibility", "Responsibility mechanic.", {"is_unique_mechanic": True}),
        ("commanding_cry", "Commanding Cry", "Commanding Cry.", {"is_unique_mechanic": True}),
        (
            "heishou_bolus_contamination",
            "Heishou Bolus Contamination",
            "Heishou contamination/bolus mechanic.",
            {"is_unique_mechanic": True},
        ),
        ("mark_of_decay", "Mark of Decay", "Mark of Decay.", {"is_unique_mechanic": True}),
        ("assist_defense", "Assist Defense", "Assist defense keyword.", {"is_unique_mechanic": False}),
        ("shield", "Shield", "Shield / Shield HP.", {"is_unique_mechanic": False}),
        ("concussion", "Concussion", "Concussion.", {"is_unique_mechanic": False}),
    ]

    for item in uniq:
        if len(item) == 4:
            tag, dn, desc, extra = item  # type: ignore[misc]
            um = bool(extra.get("is_unique_mechanic", True))
            rows.append(
                taxonomy_row(
                    tag=tag,
                    display_name=dn,
                    category="unique_mechanic" if um else "skill_modifier",
                    scope="combat",
                    description=desc,
                    is_unique_mechanic=um,
                    is_resource=bool(extra.get("is_resource", False)),
                    related_tags=str(extra.get("related_tags", "")),
                    aliases=str(extra.get("aliases", "")),
                    source_note=note,
                    is_verified=True,
                )
            )
        else:
            tag, dn, desc = item[:3]  # type: ignore[misc]
            rows.append(
                taxonomy_row(
                    tag=tag,
                    display_name=dn,
                    category="unique_mechanic",
                    scope="combat",
                    description=desc,
                    is_unique_mechanic=True,
                    source_note=note,
                    is_verified=True,
                )
            )

    return rows


def _dedupe_manual_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for r in rows:
        t = r["tag"]
        if t in seen:
            continue
        seen.add(t)
        out.append(r)
    return out


def write_template() -> None:
    TEMPLATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TEMPLATE_PATH.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=TAXONOMY_COLUMNS, extrasaction="ignore")
        w.writeheader()


def write_manual_taxonomy_merge() -> tuple[int, int]:
    """
    Create manual taxonomy if missing; otherwise normalize columns (add ``audit_*``) and append core tags not yet present.
    Never overwrites existing cell values including ``audit_strength`` / ``audit_expected_when`` / ``audit_notes``.
    """
    defaults = _dedupe_manual_rows(manual_core_rows())
    default_by_tag = {r["tag"]: r for r in defaults}

    if not MANUAL_PATH.is_file():
        MANUAL_PATH.parent.mkdir(parents=True, exist_ok=True)
        with MANUAL_PATH.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=TAXONOMY_COLUMNS, extrasaction="ignore")
            w.writeheader()
            for r in defaults:
                w.writerow(row_subset_taxonomy_columns(r))
        return len(defaults), 0

    df = pd.read_csv(MANUAL_PATH, dtype=str).fillna("")
    for c in TAXONOMY_COLUMNS:
        if c not in df.columns:
            df[c] = ""
    df = df[TAXONOMY_COLUMNS]
    df.to_csv(MANUAL_PATH, index=False, encoding="utf-8")

    existing_tags = {str(x).strip() for x in df["tag"].tolist() if str(x).strip()}
    appended = 0
    new_rows: list[dict[str, str]] = []
    for tag, row in default_by_tag.items():
        if tag in existing_tags:
            continue
        new_rows.append(row)
        appended += 1

    if new_rows:
        with MANUAL_PATH.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=TAXONOMY_COLUMNS, extrasaction="ignore")
            for r in new_rows:
                w.writerow(row_subset_taxonomy_columns(r))

    return len(df) + appended, appended


def http_get(url: str, *, browser_ua: bool | None = None) -> tuple[int, str]:
    if browser_ua is None:
        browser_ua = "limbuscompany.wiki.gg" in url
    headers = HTTP_HEADERS_BROWSER if browser_ua else HTTP_HEADERS
    r = requests.get(url, headers=headers, timeout=45)
    return r.status_code, r.text


def wiki_gg_category_members(
    cmtitle: str, *, max_titles: int = 120
) -> tuple[list[str], int, str]:
    """MediaWiki API categorymembers (wiki.gg first)."""
    titles: list[str] = []
    cmcontinue: str | None = None
    while len(titles) < max_titles:
        params: dict[str, str] = {
            "action": "query",
            "list": "categorymembers",
            "cmtitle": cmtitle,
            "cmlimit": "50",
            "format": "json",
        }
        if cmcontinue:
            params["cmcontinue"] = cmcontinue
        try:
            r = requests.get(WIKI_GG_API, params=params, headers=HTTP_HEADERS_BROWSER, timeout=45)
        except requests.RequestException as e:
            return titles, 0, f"request_error:{e}"
        if r.status_code != 200:
            return titles, r.status_code, f"http_{r.status_code}"
        try:
            data = r.json()
        except ValueError:
            return titles, r.status_code, "invalid_json"
        batch = data.get("query", {}).get("categorymembers", [])
        for m in batch:
            if int(m.get("ns", -1)) != 0:
                continue
            title = (m.get("title") or "").strip()
            if not title:
                continue
            low = title.lower()
            if low.startswith(EXCLUDED_TITLE_PREFIXES):
                continue
            if title not in titles:
                titles.append(title)
                if len(titles) >= max_titles:
                    break
        cmcontinue = data.get("continue", {}).get("cmcontinue")
        if not cmcontinue:
            break
        time.sleep(0.25)
    return titles, 200, "ok"


def discover_category_links(base: str, category_title: str) -> tuple[list[str], int, str]:
    url = f"{base}/{category_title}"
    try:
        status, html = http_get(url)
    except requests.RequestException as e:
        return [], 0, f"request_error:{e}"
    if status != 200:
        return [], status, f"http_{status}"
    soup = BeautifulSoup(html, "html.parser")
    titles: list[str] = []
    for sel in ("#mw-pages li a", ".mw-category-group li a", "#mw-content-text li a"):
        for a in soup.select(sel):
            href = a.get("href") or ""
            title = (a.get("title") or a.get_text() or "").strip()
            if not title or ":" in title:
                continue
            if href.startswith("/wiki/"):
                titles.append(title)
    seen: set[str] = set()
    out: list[str] = []
    for t in titles:
        tl = t.strip()
        low = tl.lower()
        if low.startswith(EXCLUDED_TITLE_PREFIXES):
            continue
        if tl not in seen:
            seen.add(tl)
            out.append(tl)
    return out, status, "ok"


def first_paragraph_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".mw-parser-output")
    if not content:
        return ""
    for bad in content.select(
        ".toc, .navbox, table.infobox, .metadata, script, style, .mw-editsection"
    ):
        bad.decompose()
    for el in content.find_all(["p", "li"], limit=8):
        txt = el.get_text(" ", strip=True)
        if len(txt) > 40:
            return txt[:1200]
    return ""


def load_importer_module():
    import importlib.util

    path = PROJECT_ROOT / "scripts" / "import_identities_from_web.py"
    spec = importlib.util.spec_from_file_location("_lc_tag_taxonomy_importer", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load importer from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def importer_fallback_taxonomy_rows(
    *,
    manual_tags: set[str],
    seen_tags: set[str],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Phrase/registry-derived stubs when wiki category crawl yields nothing."""
    extra_auto: list[dict[str, str]] = []
    src_diag: list[dict[str, str]] = []
    try:
        mod = load_importer_module()
    except Exception as e:
        src_diag.append(
            {
                "source_url": str(PROJECT_ROOT / "scripts" / "import_identities_from_web.py"),
                "source_kind": "importer_vocab",
                "http_status": "0",
                "fetch_ok": str(False),
                "pages_found": "0",
                "detail": f"load_error:{e}"[:1500],
                "fetched_utc": utc_iso(),
            }
        )
        return extra_auto, src_diag

    tags_seen: set[str] = set()
    pairs = list(mod.EFFECT_TAG_RULES)

    for phrase, tag in pairs:
        if tag in manual_tags or tag in seen_tags or tag in tags_seen:
            continue
        tags_seen.add(tag)
        cat_guess, scope_guess, fl = classify_row(tag.replace("_", " "), phrase)
        extra_auto.append(
            taxonomy_row(
                tag=tag,
                display_name=phrase,
                category=cat_guess,
                scope=scope_guess,
                description=f"Derived from importer EFFECT_TAG_RULES phrase mapping ({phrase!r}).",
                is_core_status=fl["is_core_status"],
                is_unique_mechanic=fl["is_unique_mechanic"],
                is_buff=fl["is_buff"],
                is_debuff=fl["is_debuff"],
                is_resource=fl["is_resource"],
                aliases=phrase,
                source_url="",
                source_note="importer_effect_tag_rules_mvp_0_6_13",
                is_verified=False,
                audit_notes="auto_imported_importer_effect_tag_rules_mvp_0_6_14_3",
            )
        )

    for rx, tag in mod._EFFECT_TAG_REGEX:
        if tag in manual_tags or tag in seen_tags or tag in tags_seen:
            continue
        tags_seen.add(tag)
        cat_guess, scope_guess, fl = classify_row(tag.replace("_", " "), "")
        extra_auto.append(
            taxonomy_row(
                tag=tag,
                display_name=tag.replace("_", " ").title(),
                category=cat_guess,
                scope=scope_guess,
                description=f"Derived from importer regex→tag mapping ({tag}).",
                is_core_status=fl["is_core_status"],
                is_unique_mechanic=fl["is_unique_mechanic"],
                is_buff=fl["is_buff"],
                is_debuff=fl["is_debuff"],
                is_resource=fl["is_resource"],
                source_url="",
                source_note="importer_effect_tag_regex_mvp_0_6_13",
                is_verified=False,
                audit_notes="auto_imported_importer_regex_mvp_0_6_14_3",
            )
        )

    src_diag.append(
        {
            "source_url": str(PROJECT_ROOT / "scripts" / "import_identities_from_web.py"),
            "source_kind": "importer_vocab",
            "http_status": "200",
            "fetch_ok": str(True),
            "pages_found": str(len(extra_auto)),
            "detail": "EFFECT_TAG_RULES + _EFFECT_TAG_REGEX tag sweep",
            "fetched_utc": utc_iso(),
        }
    )
    return extra_auto, src_diag


def seed_observed_fallback_rows(
    *,
    manual_tags: set[str],
    seen_tags: set[str],
) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    """Stub rows for tags appearing in seed/auto CSV columns but absent from manual taxonomy."""
    extra: list[dict[str, str]] = []
    obs = extract_tags_from_seed_csv(SEED_MANUAL_PATH) | extract_tags_from_seed_csv(SEED_AUTO_PATH)
    src_diag: list[dict[str, str]] = []
    for tag in sorted(obs):
        if tag in manual_tags or tag in seen_tags:
            continue
        cat_guess, scope_guess, fl = classify_row(tag.replace("_", " "), "")
        extra.append(
            taxonomy_row(
                tag=tag,
                display_name=tag.replace("_", " ").title(),
                category=cat_guess,
                scope=scope_guess,
                description="Observed in identities_seed / identities_seed_auto tag columns (no verified definition yet).",
                is_core_status=fl["is_core_status"],
                is_unique_mechanic=fl["is_unique_mechanic"],
                is_buff=fl["is_buff"],
                is_debuff=fl["is_debuff"],
                is_resource=fl["is_resource"],
                source_url="",
                source_note="mined_identity_seed_columns_mvp_0_6_13",
                is_verified=False,
                audit_notes="mined_from_seed_columns_mvp_0_6_14_3",
            )
        )
        seen_tags.add(tag)
    src_diag.append(
        {
            "source_url": str(SEED_MANUAL_PATH),
            "source_kind": "seed_tag_columns",
            "http_status": "200",
            "fetch_ok": str(True),
            "pages_found": str(len(extra)),
            "detail": "Union tag tokens from seed CSV tag fields",
            "fetched_utc": utc_iso(),
        }
    )
    return extra, src_diag


def classify_row(title: str, snippet: str) -> tuple[str, str, dict[str, bool]]:
    tl = f"{title} {snippet}".lower()
    flags = {
        "is_core_status": False,
        "is_unique_mechanic": False,
        "is_buff": False,
        "is_debuff": False,
        "is_resource": False,
    }
    category = "unknown"
    scope = "combat"

    if "ego" in tl or "e.g.o" in tl:
        scope = "ego"
        category = "ego_mechanic"
    if "love" in tl and "hate" in tl:
        category = "unique_mechanic"
        flags["is_unique_mechanic"] = True
        flags["is_resource"] = True
    elif "charge" in tl and "love" not in tl:
        category = "resource"
        flags["is_resource"] = True
    elif any(k in tl for k in ("bleed", "rupture", "tremor", "burn", "sinking", "poise")):
        category = "status"
        flags["is_core_status"] = True
    elif "buff" in tl or "haste" in tl or "shield" in tl:
        category = "buff"
        flags["is_buff"] = True
    elif "debuff" in tl or "bind" in tl or "paralyze" in tl:
        category = "debuff"
        flags["is_debuff"] = True
    elif "passive" in tl:
        scope = "passive"
        category = "skill_modifier"
    elif "faction" in tl or "heishou" in tl:
        scope = "faction"
        category = "faction_mechanic"
        flags["is_unique_mechanic"] = True

    return category, scope, flags


def mode_web() -> int:
    seed_d_before = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    if AUTO_PATH.is_file():
        shutil.copy2(AUTO_PATH, BACKUPS_DIR / f"effect_tag_taxonomy_auto_before_web_{utc_stamp()}.csv")
    if SOURCES_PATH.is_file():
        shutil.copy2(SOURCES_PATH, BACKUPS_DIR / f"effect_tag_taxonomy_sources_before_web_{utc_stamp()}.csv")

    source_rows: list[dict[str, str]] = []
    auto_rows: list[dict[str, str]] = []
    seen_tags: set[str] = set()

    def record_source(
        url: str,
        kind: str,
        status: int,
        ok: bool,
        detail: str,
        pages_found: str = "",
    ) -> None:
        source_rows.append(
            {
                "source_url": url,
                "source_kind": kind,
                "http_status": str(status),
                "fetch_ok": str(ok),
                "pages_found": pages_found,
                "detail": detail[:1500],
                "fetched_utc": utc_iso(),
            }
        )

    combined_wiki_titles: list[str] = []

    # --- wiki.gg API categories ---
    for cat in WIKI_GG_CATEGORY_API:
        api_url = f"{WIKI_GG_API}?action=query&list=categorymembers&cmtitle={cat}&format=json"
        titles, cstatus, err = wiki_gg_category_members(cat, max_titles=100)
        ok = err == "ok" and bool(titles)
        record_source(api_url, "wiki_gg_api_category", cstatus, ok, err, pages_found=str(len(titles)))
        combined_wiki_titles.extend(titles)

    # Fallback HTML scrape if API produced nothing
    if not combined_wiki_titles:
        for cat in WIKI_GG_CATEGORY_SEEDS:
            url = f"{WIKI_GG_WIKI}/{cat}"
            titles, cstatus, err = discover_category_links(WIKI_GG_WIKI, cat)
            ok = err == "ok" and bool(titles)
            record_source(url, "wiki_gg_category_html", cstatus, ok, err, pages_found=str(len(titles)))
            combined_wiki_titles.extend(titles)

    seen_title: set[str] = set()
    wiki_titles_unique: list[str] = []
    for t in combined_wiki_titles:
        if t not in seen_title:
            seen_title.add(t)
            wiki_titles_unique.append(t)

    # --- fetch pages ---
    for title in wiki_titles_unique[:200]:
        page_url = f"{WIKI_GG_WIKI}/{title.replace(' ', '_')}"
        try:
            st, html = http_get(page_url)
        except requests.RequestException as e:
            record_source(page_url, "wiki_gg_page", 0, False, str(e))
            time.sleep(0.35)
            continue
        if st != 200:
            record_source(page_url, "wiki_gg_page", st, False, "non_200")
            time.sleep(0.35)
            continue
        snippet = first_paragraph_text(html)
        tag = slugify_tag(title)
        if not tag or tag in seen_tags:
            time.sleep(0.35)
            continue
        seen_tags.add(tag)
        cat_guess, scope_guess, fl = classify_row(title, snippet)
        auto_rows.append(
            taxonomy_row(
                tag=tag,
                display_name=title,
                category=cat_guess,
                scope=scope_guess,
                description=snippet[:800],
                is_core_status=fl["is_core_status"],
                is_unique_mechanic=fl["is_unique_mechanic"],
                is_buff=fl["is_buff"],
                is_debuff=fl["is_debuff"],
                is_resource=fl["is_resource"],
                related_tags="",
                aliases="",
                source_url=page_url,
                source_note="web_auto_import taxonomy_mvp_0_6_13 wiki.gg",
                is_verified=False,
                audit_notes="auto_imported_web_wiki_gg_mvp_0_6_14_3",
            )
        )
        record_source(page_url, "wiki_gg_page", st, True, "parsed")
        time.sleep(0.45)

    # --- light fandom fallback: single category try ---
    fam_url = f"{FANDOM_WIKI}/Category:Mechanics"
    try:
        st, html = http_get(fam_url, browser_ua=True)
    except requests.RequestException as e:
        record_source(fam_url, "fandom_category", 0, False, str(e))
        st, html = 0, ""
    if st == 200:
        soup = BeautifulSoup(html, "html.parser")
        links = []
        for a in soup.select(".category-page__member-link"):
            t = (a.get_text() or "").strip()
            if t and ":" not in t:
                links.append(t)
        record_source(fam_url, "fandom_category", st, True, "ok", pages_found=str(len(links)))
        for title in links[:40]:
            slug = title.replace(" ", "_")
            page_url = f"{FANDOM_WIKI}/{slug}"
            try:
                pst, phtml = http_get(page_url, browser_ua=True)
            except requests.RequestException:
                time.sleep(0.5)
                continue
            if pst != 200:
                continue
            tag = slugify_tag(title)
            if tag in seen_tags:
                continue
            seen_tags.add(tag)
            snippet = first_paragraph_text(phtml)
            cat_guess, scope_guess, fl = classify_row(title, snippet)
            auto_rows.append(
                taxonomy_row(
                    tag=tag,
                    display_name=title,
                    category=cat_guess,
                    scope=scope_guess,
                    description=snippet[:800],
                    is_core_status=fl["is_core_status"],
                    is_unique_mechanic=fl["is_unique_mechanic"],
                    is_buff=fl["is_buff"],
                    is_debuff=fl["is_debuff"],
                    is_resource=fl["is_resource"],
                    source_url=page_url,
                    source_note="web_auto_import taxonomy_mvp_0_6_13 fandom",
                    is_verified=False,
                    audit_notes="auto_imported_web_fandom_mvp_0_6_14_3",
                )
            )
            time.sleep(0.55)
    else:
        record_source(fam_url, "fandom_category", st, False, "skip")

    manual_lookup = taxonomy_tags_from_csv(MANUAL_PATH)
    ext_imp, diag_imp = importer_fallback_taxonomy_rows(
        manual_tags=manual_lookup, seen_tags=seen_tags
    )
    auto_rows.extend(ext_imp)
    source_rows.extend(diag_imp)
    for r in ext_imp:
        seen_tags.add(r["tag"])

    ext_obs, diag_obs = seed_observed_fallback_rows(
        manual_tags=manual_lookup, seen_tags=seen_tags
    )
    auto_rows.extend(ext_obs)
    source_rows.extend(diag_obs)

    dedup: dict[str, dict[str, str]] = {}
    for r in auto_rows:
        dedup.setdefault(r["tag"], r)
    auto_rows = list(dedup.values())

    AUTO_PATH.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(auto_rows, columns=TAXONOMY_COLUMNS).to_csv(AUTO_PATH, index=False, encoding="utf-8")
    pd.DataFrame(source_rows).to_csv(SOURCES_PATH, index=False, encoding="utf-8")
    print(f"Wrote {AUTO_PATH} ({len(auto_rows)} rows)")
    print(f"Wrote {SOURCES_PATH} ({len(source_rows)} rows)")
    seed_d_after = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()
    print(f"identities_seed.csv SHA256 unchanged: {seed_d_before == seed_d_after}")
    print_taxonomy_schema_check("auto_after_web", AUTO_PATH)
    print_validation_summary()
    return 0


def extract_tags_from_seed_csv(path: Path) -> set[str]:
    if not path.is_file():
        return set()
    df = pd.read_csv(path, dtype=object)
    acc: set[str] = set()
    for col in TAG_FIELDS:
        if col not in df.columns:
            continue
        for val in df[col].tolist():
            if val is None or (isinstance(val, float) and pd.isna(val)):
                continue
            s = str(val).strip()
            if not s or s.upper() in UNKNOWN_MARKERS:
                continue
            for part in re.split(r"[;,]", s):
                t = part.strip().lower().replace(" ", "_")
                if t and t.upper() not in UNKNOWN_MARKERS:
                    acc.add(t)
    return acc


def taxonomy_tags_from_csv(path: Path) -> set[str]:
    if not path.is_file() or path.stat().st_size == 0:
        return set()
    try:
        df = pd.read_csv(path, dtype=object)
    except pd.errors.EmptyDataError:
        return set()
    if "tag" not in df.columns:
        return set()
    return {str(x).strip() for x in df["tag"].tolist() if str(x).strip()}


def duplicate_tag_count(path: Path) -> int:
    if not path.is_file() or path.stat().st_size == 0:
        return 0
    try:
        df = pd.read_csv(path, dtype=object)
    except pd.errors.EmptyDataError:
        return 0
    if "tag" not in df.columns:
        return 0
    vc = df["tag"].astype(str).str.strip().value_counts()
    return int((vc > 1).sum())


def duplicate_tag_row_stats(path: Path) -> tuple[int, int]:
    """(number of tag values with duplicates, extra duplicate rows beyond first per tag)."""
    if not path.is_file() or path.stat().st_size == 0:
        return 0, 0
    try:
        df = pd.read_csv(path, dtype=object)
    except pd.errors.EmptyDataError:
        return 0, 0
    if "tag" not in df.columns:
        return 0, 0
    vc = df["tag"].astype(str).str.strip().value_counts()
    dup_vc = vc[vc > 1]
    extra_rows = int((dup_vc - 1).sum()) if len(dup_vc) else 0
    return int(len(dup_vc)), extra_rows


def taxonomy_csv_missing_columns(path: Path) -> list[str]:
    if not path.is_file() or path.stat().st_size == 0:
        return list(TAXONOMY_COLUMNS)
    try:
        df = pd.read_csv(path, nrows=0)
    except pd.errors.EmptyDataError:
        return list(TAXONOMY_COLUMNS)
    return [c for c in TAXONOMY_COLUMNS if c not in df.columns]


def print_taxonomy_schema_check(label: str, path: Path) -> None:
    miss = taxonomy_csv_missing_columns(path)
    if miss:
        print(f"{label}: MISSING columns {miss}")
    else:
        print(f"{label}: OK ({len(TAXONOMY_COLUMNS)} columns incl. audit_*)")


def mode_audit_tags() -> int:
    seed_digest_before = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()

    print("\n=== MVP 0.6.14.3 taxonomy CSV schema ===")
    print_taxonomy_schema_check("template", TEMPLATE_PATH)
    print_taxonomy_schema_check("manual", MANUAL_PATH)
    print_taxonomy_schema_check("auto", AUTO_PATH)

    tags_seed = extract_tags_from_seed_csv(SEED_MANUAL_PATH)
    tags_auto_seed = extract_tags_from_seed_csv(SEED_AUTO_PATH)
    tags_union_data = tags_seed | tags_auto_seed

    tax_manual = taxonomy_tags_from_csv(MANUAL_PATH)
    tax_auto = taxonomy_tags_from_csv(AUTO_PATH)
    tax_union = tax_manual | tax_auto

    missing = sorted(tags_union_data - tax_union)
    unused_taxonomy = sorted(tax_union - tags_union_data)

    print("\n=== MVP 0.6.14.3 audit-tags ===")
    print(f"tags_from_identities_seed.csv: {len(tags_seed)}")
    print(f"tags_from_identities_seed_auto.csv: {len(tags_auto_seed)}")
    print(f"union_tags_across_seeds: {len(tags_union_data)}")
    print(f"taxonomy_manual_tags: {len(tax_manual)}")
    print(f"taxonomy_auto_tags: {len(tax_auto)}")
    print(f"taxonomy_union: {len(tax_union)}")
    print(f"missing_from_taxonomy (count): {len(missing)}")
    if missing:
        print(f"top_missing_tags (up to 40): {missing[:40]}")
    print(f"taxonomy_tags_not_used_in_seeds (count): {len(unused_taxonomy)}")
    print(f"sample_unused_taxonomy (up to 25): {unused_taxonomy[:25]}")

    dup_m_tags, dup_m_extra = duplicate_tag_row_stats(MANUAL_PATH)
    dup_a_tags, dup_a_extra = duplicate_tag_row_stats(AUTO_PATH)
    print(f"duplicate_distinct_tags_manual: {dup_m_tags} (extra_duplicate_rows: {dup_m_extra})")
    print(f"duplicate_distinct_tags_auto: {dup_a_tags} (extra_duplicate_rows: {dup_a_extra})")

    lh_ok = "love_hate" in tax_union and "charge" in tax_union
    lh_row = pd.read_csv(MANUAL_PATH, dtype=str).fillna("") if MANUAL_PATH.is_file() else pd.DataFrame()
    alias_safe = True
    if len(lh_row) and "tag" in lh_row.columns:
        lh_lines = lh_row[lh_row["tag"].astype(str) == "love_hate"]
        if len(lh_lines):
            aliases = str(lh_lines.iloc[0].get("aliases", "")).lower()
            if "charge" in aliases and "love" not in aliases:
                alias_safe = False
            if re.search(r"(?<![a-z])charge(?![a-z])", aliases) and "love" not in aliases:
                alias_safe = False
        ch_lines = lh_row[lh_row["tag"].astype(str) == "charge"]
        if len(ch_lines):
            ca = str(ch_lines.iloc[0].get("aliases", "")).lower()
            if "love/hate" in ca or "love_hate" in ca:
                alias_safe = False
    print(f"Love/Hate separate from charge (both tags exist): {lh_ok}")
    print(f"love_hate/charge alias sanity check: {alias_safe}")
    if len(lh_row) and "is_verified" in lh_row.columns:
        nmv = int(
            lh_row["is_verified"].astype(str).str.strip().str.lower().isin(["true", "1", "yes"]).sum()
        )
        print(f"manual_taxonomy_rows_is_verified_true: {nmv}")
    print(f"manual_taxonomy_data_rows: {len(lh_row)}")

    seed_digest_after = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()
    print(f"identities_seed.csv SHA256 unchanged: {seed_digest_before == seed_digest_after}")
    print(f"SHA256: {seed_digest_before}")
    print_validation_summary()
    return 0


def mode_seed() -> int:
    seed_d_before = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()
    write_template()
    total, appended = write_manual_taxonomy_merge()
    seed_d_after = hashlib.sha256(SEED_MANUAL_PATH.read_bytes()).hexdigest()
    print(f"Wrote template {TEMPLATE_PATH} ({len(TAXONOMY_COLUMNS)} columns)")
    print(f"Manual taxonomy rows (approx total): {total}; appended_missing_defaults: {appended}")
    print(f"identities_seed.csv SHA256 unchanged: {seed_d_before == seed_d_after}")
    print_taxonomy_schema_check("manual_after_seed", MANUAL_PATH)
    print_validation_summary()
    return 0


def print_validation_summary() -> None:
    """After all modes — concise rollup."""
    print("\n=== MVP 0.6.14.3 validation summary ===")
    print(f"template_columns: {len(TAXONOMY_COLUMNS)}")
    man_n = sum(1 for _ in open(MANUAL_PATH, encoding="utf-8")) - 1 if MANUAL_PATH.is_file() else 0
    auto_n = sum(1 for _ in open(AUTO_PATH, encoding="utf-8")) - 1 if AUTO_PATH.is_file() else 0
    src_n = sum(1 for _ in open(SOURCES_PATH, encoding="utf-8")) - 1 if SOURCES_PATH.is_file() else 0
    print(f"manual_taxonomy_rows: {man_n}")
    print(f"auto_taxonomy_rows: {auto_n}")
    print(f"sources_rows: {src_n}")
    tags_seed = extract_tags_from_seed_csv(SEED_MANUAL_PATH)
    print(f"tags_extracted_identities_seed.csv: {len(tags_seed)}")
    tax_manual = taxonomy_tags_from_csv(MANUAL_PATH)
    tax_auto = taxonomy_tags_from_csv(AUTO_PATH)
    missing_n = len(tags_seed - tax_manual - tax_auto)
    print(f"tags_missing_from_union_taxonomy (seed only check): {missing_n}")


def main() -> int:
    ap = argparse.ArgumentParser(description="MVP 0.6.13/0.6.14.3 tag taxonomy import")
    ap.add_argument(
        "--mode",
        choices=("seed", "web", "audit-tags"),
        required=True,
        help="seed=template+manual baseline; web=wiki auto CSVs; audit-tags=compare seeds vs taxonomy",
    )
    args = ap.parse_args()

    if args.mode == "seed":
        return mode_seed()
    if args.mode == "web":
        return mode_web()
    if args.mode == "audit-tags":
        return mode_audit_tags()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
