"""
Proof-of-concept importer for Limbus Company identity seed rows from public wiki HTML.

Run from project root:

    python scripts/import_identities_from_web.py --mode test
    python scripts/import_identities_from_web.py --mode bulk
"""

from __future__ import annotations

import argparse
import csv
import logging
import random
import re
import shutil
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from src.recommender.skill_header_parser import parse_skill_header

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_template.csv"
AUTO_SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_auto.csv"
SOURCES_PATH = PROJECT_ROOT / "data" / "interim" / "identity_import_sources.csv"
DISCOVERED_SOURCES_PATH = PROJECT_ROOT / "data" / "interim" / "identity_import_discovered_sources.csv"
BACKUPS_DIR = PROJECT_ROOT / "data" / "interim" / "backups"

UNKNOWN = "UNKNOWN_FROM_SOURCE"

PARSER_VERSION_TEST = "0.6.5.3"
PARSER_VERSION_BULK = "0.6.9_bulk"

WIKI_GG_CATEGORY_IDENTITIES = "https://limbuscompany.wiki.gg/wiki/Category:Identities"
FANDOM_CATEGORY_IDENTITIES = "https://limbuscompany.fandom.com/wiki/Category:Identities"
LIMBUSDECK_IDENTITIES_INDEX = "https://limbusdeck.com/en/database/identities"

# wiki.gg may reject common browser User-Agent strings with HTTP 403 in some environments.
HTTP_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; LCSeedImporter/0.1)",
    "Accept-Language": "en-US,en;q=0.9",
}

# Some hosts (e.g. Fandom) intermittently block minimal bots; keep a conventional desktop UA for discovery fallbacks.
HTTP_HEADERS_BROWSER = {
    **HTTP_HEADERS,
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
}

EXCLUDED_WIKI_TITLE_PREFIXES = (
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

KNOWN_SINNERS = (
    "Don Quixote",
    "Yi Sang",
    "Gregor",
    "Rodion",
    "Sinclair",
    "Outis",
    "Ishmael",
    "Hong Lu",
    "Ryoshu",
    "Meursault",
    "Faust",
    "Heathcliff",
)

ARCHETYPE_KEYWORDS = (
    "bleed",
    "rupture",
    "tremor",
    "burn",
    "sinking",
    "nails",
    "bloodfeast",
    "hardblood",
    "bloodfiend",
    "fanatic",
    "poise",
)

ROMAN_UPTIE = {
    "IV": 4,
    "III": 3,
    "II": 2,
    "IX": 9,
    "VIII": 8,
    "VII": 7,
    "VI": 6,
    "V": 5,
    "I": 1,
}

_EFFECT_TAG_PHRASES: list[tuple[str, str]] = [
    # Long / specific phrases first (extract_effect_tags sorts by length descending).
    ("Attack Power Up", "attack_power_up"),
    ("Offense Level Up", "offense_level_up"),
    ("Defense Level Up", "defense_level_up"),
    ("Slash Damage Up", "slash_dmg_up"),
    ("Slash DMG Up", "slash_dmg_up"),
    ("Pierce Damage Up", "pierce_dmg_up"),
    ("Pierce DMG Up", "pierce_dmg_up"),
    ("Blunt Damage Up", "blunt_dmg_up"),
    ("Blunt DMG Up", "blunt_dmg_up"),
    ("Final Power", "final_power"),
    ("Base Power", "base_power"),
    ("Mark of Decay", "mark_of_decay"),
    ("Tremor Reverb", "tremor_reverb"),
    ("Sinking Count", "sinking_count"),
    ("Charge Count", "charge_count"),
    ("Bleed Count", "bleed_count"),
    ("Rupture Count", "rupture_count"),
    ("Tremor Count", "tremor_count"),
    ("Poise Count", "poise_count"),
    ("Poise Potency", "poise_count"),
    ("Damage Bonus", "damage_bonus"),
    ("Damage Down", "damage_down"),
    ("Damage Up", "damage_up"),
    ("Speed Scaling", "speed_scaling_damage"),
    ("Speed difference", "speed_scaling_damage"),
    ("Self Heal on Hit", "self_heal_on_hit"),
    ("Heal on Hit", "self_heal_on_hit"),
    ("Assist Defense", "assist_defense"),
    ("Unbreakable Coin", "unbreakable_coin"),
    ("Reuse Coin", "coin_reuse"),
    ("Attack Weight", "atk_weight_scaling"),
    ("Hardblood", "hardblood"),
    ("Bloodfeast", "bloodfeast"),
    ("Bloodfiend", "bloodfiend"),
    ("Deathrite", "deathrite"),
    ("Concussion", "concussion"),
    ("Linebreaker", "linebreaker"),
    ("Shimmering", "shimmering"),
    ("Responsibility", "responsibility"),
    ("Fanatic", "fanatic"),
    ("Tremor Burst", "tremor_burst"),
    ("Clash Power", "clash_power"),
    ("Coin Power", "coin_power"),
    ("Heal SP", "sp_heal"),
    ("heal SP", "sp_heal"),
    ("SP Heal", "sp_heal"),
    ("heals SP", "sp_heal"),
    ("Heals SP", "sp_heal"),
    ("HP heal", "hp_heal"),
    ("heal HP", "hp_heal"),
    ("Heals HP", "hp_heal"),
    ("heals HP", "hp_heal"),
    ("Shield HP", "shield"),
    ("SP damage", "sp_loss"),
    ("lose SP", "sp_loss"),
    ("loses SP", "sp_loss"),
    ("Loss SP", "sp_loss"),
    ("SP loss", "sp_loss"),
    ("SP Loss", "sp_loss"),
    ("Bleed", "bleed"),
    ("Rupture", "rupture"),
    ("Tremor", "tremor"),
    ("Sinking", "sinking"),
    ("Paralyze", "paralyze"),
    ("Protection", "protection"),
    ("Poise", "poise"),
    ("Shield", "shield"),
    ("Nails", "nails"),
    ("Gaze", "gaze"),
    ("Haste", "haste"),
    ("Bind", "bind"),
    ("Burn", "burn"),
    ("Speed", "speed"),
]

EFFECT_TAG_RULES: tuple[tuple[str, str], ...] = tuple(
    sorted(_EFFECT_TAG_PHRASES, key=lambda kv: len(kv[0]), reverse=True)
)

_EFFECT_TAG_REGEX: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bslash\s+(?:dmg|damage)\s+up\b", re.I), "slash_dmg_up"),
    (re.compile(r"\bpierce\s+dmg\s+up\b", re.I), "pierce_dmg_up"),
    (re.compile(r"\bblunt\s+dmg\s+up\b", re.I), "blunt_dmg_up"),
    (re.compile(r"\bspeed\s+difference\b", re.I), "speed_scaling_damage"),
    (re.compile(r"\bspeed\s+faster\b", re.I), "speed_scaling_damage"),
    (re.compile(r"\bfaster\s+than\b[^\n]{0,80}\bspeed\b", re.I), "speed_scaling_damage"),
    (re.compile(r"\bdamage\s+bonus\b", re.I), "damage_bonus"),
    (re.compile(r"\bdeal\s+\+\d+%\s+damage\b", re.I), "damage_bonus"),
    (re.compile(r"\bdeal\s+(?:\+\s*)?\d+%\s+more\s+damage\b", re.I), "damage_bonus"),
    (re.compile(r"\battack\s+power\s+up\b", re.I), "attack_power_up"),
    (re.compile(r"\boffense\s+level\s+up\b", re.I), "offense_level_up"),
    (re.compile(r"\bdefense\s+level\s+up\b", re.I), "defense_level_up"),
    (re.compile(r"\bfinal\s+power\b", re.I), "final_power"),
    (re.compile(r"\bbase\s+power\b", re.I), "base_power"),
    (re.compile(r"\bself[\s-]?heal\s+on\s+hit\b", re.I), "self_heal_on_hit"),
    (re.compile(r"\bheal[s]?\s+[\d.]+%[^\n]{0,40}\bhp\b", re.I), "hp_heal"),
    (re.compile(r"\bheal[s]?\s+\d+\s+hp\b", re.I), "hp_heal"),
    (re.compile(r"\b(?:recover|restore)s?\s+\d+\s+hp\b", re.I), "hp_heal"),
    (re.compile(r"\bteam(?:mates)?\s+heal\s+\d+\s+sp\b", re.I), "sp_heal"),
    (re.compile(r"\bheal\s+all\s+allies\s+for\s+\d+\s+sp\b", re.I), "sp_heal"),
    (re.compile(r"\bheal[s]?\s+\d+\s+sp\b", re.I), "sp_heal"),
    (re.compile(r"\b(?:target\s+)?lose[s]?\s+\d+\s+sp\b", re.I), "sp_loss"),
    (re.compile(r"\bcharge\s+count\b", re.I), "charge_count"),
    (re.compile(r"(?<![a-z])charge(?![a-z])", re.I), "charge"),
    (re.compile(r"\bsinking\s+count\b", re.I), "sinking_count"),
    (re.compile(r"\btremor\s+reverb\b", re.I), "tremor_reverb"),
    (re.compile(r"\bmark\s+of\s+decay\b", re.I), "mark_of_decay"),
    (re.compile(r"\bbloodfiend\b", re.I), "bloodfiend"),
    (re.compile(r"\bshimmering\b", re.I), "shimmering"),
    (re.compile(r"\bresponsibility\b", re.I), "responsibility"),
    (re.compile(r"\bfanatic\b", re.I), "fanatic"),
    (re.compile(r"\blinebreaker\b", re.I), "linebreaker"),
    (re.compile(r"\bconcussion\b", re.I), "concussion"),
    (re.compile(r"\bstrider\b", re.I), "strider"),
    (re.compile(r"(?i)before\s+attack[^\n]{0,120}atk\s+weight\s*\+"), "atk_weight_scaling"),
    (re.compile(r"(?i)atk\s+weight\s*\+\s*\d"), "atk_weight_scaling"),
    (re.compile(r"(?i)\battack\s+weight\b[^\n]{0,40}\+"), "atk_weight_scaling"),
    (re.compile(r"\breuse\s+coin\b", re.I), "coin_reuse"),
)


DEFAULT_TARGETS: list[dict[str, Any]] = [
    {
        "display_name": "The Ring Pointillist Student Yi Sang",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/The_Ring_Pointillist_Student_Yi_Sang"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/The_Ring_Pointillist_Student_Yi_Sang"),
            (
                "limbusdeck",
                "https://limbusdeck.com/en/database/identities/the-ring-pointillist-student-yi-sang",
            ),
        ],
    },
    {
        "display_name": "The One Who Grips Faust",
        "urls": [
            ("wiki.gg", "https://limbuscompany.wiki.gg/wiki/The_One_Who_Grips_Faust"),
            ("fandom", "https://limbuscompany.fandom.com/wiki/The_One_Who_Grips_Faust"),
            ("limbusdeck", "https://limbusdeck.com/en/database/identities/the-one-who-grips-faust"),
        ],
    },
    {
        "display_name": "The Manager of La Manchaland Don Quixote",
        "urls": [
            (
                "wiki.gg",
                "https://limbuscompany.wiki.gg/wiki/The_Manager_of_La_Manchaland_Don_Quixote",
            ),
            (
                "fandom",
                "https://limbuscompany.fandom.com/wiki/The_Manager_of_La_Manchaland_Don_Quixote",
            ),
            (
                "limbusdeck",
                "https://limbusdeck.com/en/database/identities/the-manager-of-la-manchaland-don-quixote",
            ),
        ],
    },
]


def slugify_identity_name(name: str) -> str:
    s = name.strip().lower()
    s = re.sub(r"[^a-z0-9]+", "_", s)
    return s.strip("_")


def make_id_code(display_name: str, sinner: str) -> str:
    """
    Seed convention (matches manual rows): slug derived from the public identity title.
    The sinner argument is accepted for API symmetry and future validation only.
    """
    _ = sinner
    return slugify_identity_name(display_name)


_ROMAN_UPTIE_PATTERN = "|".join(sorted((k for k in ROMAN_UPTIE.keys() if k != "I"), key=len, reverse=True))


def normalize_uptie_tier_value(raw: str) -> str:
    if raw is None:
        return ""
    raw = raw.strip()
    if not raw or raw == UNKNOWN:
        return raw
    s = raw.upper()
    if s.isdigit():
        return str(int(s))
    if s in ROMAN_UPTIE:
        return str(ROMAN_UPTIE[s])
    m = re.search(rf"\b({_ROMAN_UPTIE_PATTERN})\b", s)
    if m and m.group(1).upper() in ROMAN_UPTIE:
        return str(ROMAN_UPTIE[m.group(1).upper()])
    return raw.strip()


def normalize_semicolon_field(value: str, delimiter: str = "; ") -> str:
    if not value or value == UNKNOWN:
        return value
    parts_raw = re.split(r"[;,]", value)
    seen: dict[str, str] = {}
    for p in parts_raw:
        q = p.strip().rstrip(".").strip()
        if not q:
            continue
        key = q.casefold()
        if key not in seen:
            seen[key] = q
    ordered = sorted(seen.values(), key=lambda x: x.casefold())
    return delimiter.join(ordered)


def wiki_skill_plain_core(plain: str) -> str:
    """Strip mechanic encyclopedia tails that duplicate status keywords."""
    t = plain
    for sep in ("Bloodfeast - Max Value:", "Hardblood - Max Stack:", "Bloodfeast - Max Value"):
        if sep in t:
            t = t.split(sep, 1)[0]
    return t


def _truncate_panel_before_alt_amt_x0(html: str, plain: str) -> tuple[str, str]:
    """wiki.gg panels often append x0 empowered variants after the base xN deck row."""
    x0_m = re.search(r"<b>Amt\.</b>\s*x0\b", html, flags=re.I)
    deck_m = re.search(r"<b>Amt\.</b>\s*x[1-9]", html, flags=re.I)
    if x0_m and deck_m and deck_m.start() < x0_m.start():
        html = html[: x0_m.start()]
    px0 = re.search(r"Amt\.\s*x0\b", plain, flags=re.I)
    pdeck = re.search(r"Amt\.\s*x[1-9]", plain, flags=re.I)
    if px0 and pdeck and pdeck.start() < px0.start():
        plain = plain[: px0.start()]
    return html, plain


def scrub_plain_for_tag_scan(text: str) -> str:
    """Drop long wiki.gg mechanic tooltip dumps that duplicate keywords (Bleed, Bloodfeast, etc.)."""
    if not text:
        return text
    t = text
    split_pat = re.compile(
        r"(?=\[(?:On Hit|On Use|Combat Start|Before Attack|Clash Win|Heads Hit|On Kill|On Evade)\]|Coin I\b)",
        flags=re.I,
    )
    chunks = split_pat.split(t)
    out_parts: list[str] = []
    for chunk in chunks:
        cut = len(chunk)
        for starter in (
            "Bloodfeast - Max Value:",
            "Hardblood - Max Stack:",
            "Bleed The next Y time(s)",
            "Nails Unique Bleed Turn Start:",
            "Rupture The next Y time(s)",
            "Tremor When hit by attacks",
            "Burn Turn End:",
            "Sinking At ",
        ):
            i = chunk.find(starter)
            if i != -1:
                cut = min(cut, i)
        out_parts.append(chunk[:cut])
    return " ".join(out_parts)


def compact_effect_text(text: str, limit: int = 520) -> str:
    if not text:
        return ""
    t = re.sub(r"\s+", " ", text).strip()
    t = re.sub(r"(?i)(?:skill\s+\d+\s*-\s*\d+\s*){2,}", " ", t)
    return t[:limit]


def count_skill_coin_images(html: str, skill_marker_idx: int, gap: int = 450) -> int:
    """
    Count Coin.png icons belonging to the skill's coin row (last contiguous cluster before SkillAttack/SkillDefense).
    """
    if skill_marker_idx < 0:
        return 0
    head = html[:skill_marker_idx]
    poses = [m.start() for m in re.finditer(r'<img[^>]+alt="Coin\.png"', head, flags=re.I)]
    if not poses:
        return 0
    groups: list[list[int]] = []
    cur = [poses[0]]
    for p in poses[1:]:
        if p - cur[-1] <= gap:
            cur.append(p)
        else:
            groups.append(cur)
            cur = [p]
    groups.append(cur)
    return len(groups[-1])


def extract_attack_weight_numeric(html: str, plain: str, skill_marker_idx: int) -> str:
    """Numeric attack weight only; excludes deck copy counts (Amt. xN) and unrelated digits."""
    
    # wiki.gg can represent Attack Weight using
    # yellow diamond symbols instead of digits.
    symbol_match = re.search(
        r"Atk\s*Weight\s*([⯀\s]+)",
        plain,
        flags=re.I,
    )

    if symbol_match:
        symbol_count = symbol_match.group(1).count("⯀")
        if symbol_count > 0:
            return str(symbol_count)


    lowp = plain.lower()
    if "atk weight" in lowp:
        idx_aw = lowp.index("atk weight")
        frag = plain[idx_aw : idx_aw + 96]
        low_frag = frag.lower()
        if "amt." in low_frag:
            frag = frag.split("Amt.")[0]
        m_plain = re.search(r"(?i)atk\s*weight[^\d]{0,24}(\d{1,2})\b", frag)
        if m_plain:
            return str(int(m_plain.group(1)))
        return ""
    if skill_marker_idx >= 0:
        tail_html = html[skill_marker_idx : skill_marker_idx + 900]
        for pat in (
            r"(?is)atk\s*weight[^0-9]{0,48}(\d{1,2})\b",
            r"(?is)attack\s*weight[^0-9]{0,48}(\d{1,2})\b",
        ):
            m = re.search(pat, tail_html)
            if m:
                return str(int(m.group(1)))
    return ""


def extract_attack_type_near_skill_attack(html: str, skill_marker_idx: int) -> str:
    """Prefer the attack-type icon on the skill coin row (last Pierce/Slash/Blunt before SkillAttack)."""
    if skill_marker_idx < 0:
        return ""
    chunk = html[:skill_marker_idx]
    last = None
    for m in re.finditer(r'alt="(Pierce|Slash|Blunt)\.png"', chunk, flags=re.I):
        last = m.group(1)
    return normalize_attack_type(last) if last else ""


def count_unbreakable_coin_images(html: str) -> int:
    return len(re.findall(r'(?i)<img[^>]+alt="[^"]*Unbreakable[^"]*Coin[^"]*"', html))


def normalize_sin(value: str) -> str:
    if not value:
        return ""
    v = value.strip()
    if v.lower().endswith(".png"):
        v = re.sub(r"\d+\.png$", "", v, flags=re.I)
        v = v.removesuffix(".png")
    return v.strip()


def normalize_attack_type(value: str) -> str:
    if not value:
        return ""
    v = value.strip()
    if v.lower().endswith(".png"):
        v = v.removesuffix(".png")
    mapping = {"pierce": "Pierce", "slash": "Slash", "blunt": "Blunt"}
    key = v.lower()
    return mapping.get(key, v[:1].upper() + v[1:] if v else "")



def normalize_defense_skill_type(panel_html: str, plain_text: str) -> str:
    # Prefer an explicit Clashable defense type.
    match = re.search(
        r"\bClashable\s+(Guard|Counter|Evade)\b",
        plain_text,
        flags=re.I,
    )
    if match:
        return f"Clashable {match.group(1).capitalize()}"

    # Recognize defense types from their visible skill headers.
    match = re.search(
        r"\b(Guard|Counter|Evade)\b",
        plain_text,
        flags=re.I,
    )
    if match:
        return match.group(1).capitalize()

    # Fall back to the wiki's image identifiers.
    if re.search(r"Counter(?:attack)?\.png", panel_html, flags=re.I):
        return "Counter"

    if re.search(r"Evade\.png", panel_html, flags=re.I):
        return "Evade"

    if re.search(r"Guard\.png", panel_html, flags=re.I):
        return "Guard"

    return UNKNOWN



def extract_effect_tags(text: str) -> str:
    if not text:
        return ""
    scrubbed = scrub_plain_for_tag_scan(wiki_skill_plain_core(text))
    lowered = scrubbed.lower()
    tags: set[str] = set()
    for phrase, tag in EFFECT_TAG_RULES:
        if phrase.lower() in lowered:
            tags.add(tag)
    for rx, tag in _EFFECT_TAG_REGEX:
        if rx.search(scrubbed):
            tags.add(tag)
    return ";".join(sorted(tags, key=str.casefold))



def _infer_sinner(display_name: str) -> str:
    import unicodedata

    def normalize_name(value: str) -> str:
        value = unicodedata.normalize("NFKD", value)
        value = "".join(
            char for char in value
            if not unicodedata.combining(char)
        )
        return value.casefold().strip()

    normalized_title = normalize_name(display_name)

    for candidate in sorted(KNOWN_SINNERS, key=len, reverse=True):
        if normalized_title.endswith(normalize_name(candidate)):
            return candidate

    return UNKNOWN



def _site_priority_label(netloc: str) -> str:
    host = netloc.lower()
    if "wiki.gg" in host:
        return "wiki.gg"
    if "fandom.com" in host:
        return "fandom"
    if "limbusdeck.com" in host:
        return "limbusdeck"
    return host or UNKNOWN


def _mw_root(soup: BeautifulSoup) -> Any | None:
    return soup.find(id="mw-content-text")


def fetch_html_with_retry(
    url: str,
    timeout: int = 35,
    *,
    headers: dict[str, str] | None = None,
    max_attempts: int = 4,
) -> tuple[int, str | None, str | None]:
    """
    Rate-limited fetch with retries for transient failures (403/408/429/503/timeouts).
    Does not retry 404 (permanent for stable URLs).
    """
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


def utc_timestamp_compact() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")


def backup_if_exists(src: Path, backup_filename_prefix: str) -> Path | None:
    """Copy existing CSV to data/interim/backups/<prefix>_<utc>.csv; return destination or None."""
    if not src.is_file():
        return None
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUPS_DIR / f"{backup_filename_prefix}_{utc_timestamp_compact()}.csv"
    shutil.copy2(src, dst)
    logging.info("Backup wrote %s", dst)
    return dst


def _wiki_path_tail(url: str) -> str | None:
    parsed = urlparse(url)
    if "/wiki/" not in parsed.path:
        return None
    return parsed.path.split("/wiki/", 1)[1]


def canonical_wiki_gg_identity_url(member_url: str) -> str:
    """Normalize identity URL to limbuscompany.wiki.gg/wiki/<Title> when possible."""
    tail = _wiki_path_tail(member_url)
    if tail:
        return f"https://limbuscompany.wiki.gg/wiki/{tail}"
    return member_url


def companion_source_urls(wiki_gg_identity_url: str, display_name: str) -> list[tuple[str, str]]:
    """Mirror importer priority: wiki.gg, then fandom, then limbusdeck slug route."""
    canon = canonical_wiki_gg_identity_url(wiki_gg_identity_url)
    out: list[tuple[str, str]] = [("wiki.gg", canon)]
    tail = _wiki_path_tail(canon)
    if tail:
        out.append(("fandom", f"https://limbuscompany.fandom.com/wiki/{tail}"))
    deck_slug = slugify_identity_name(display_name).replace("_", "-")
    out.append(("limbusdeck", f"{LIMBUSDECK_IDENTITIES_INDEX.rstrip('/')}/{deck_slug}"))
    return out


def extract_identity_links_from_category(html: str, category_page_url: str) -> list[tuple[str, str]]:
    """Parse Category listing pages (mw-pages); exclude Category/File/Template namespaces."""
    soup = BeautifulSoup(html, "html.parser")
    pages_div = soup.find(id="mw-pages")
    out: list[tuple[str, str]] = []
    if pages_div is None:
        return out
    for a in pages_div.select(".mw-category-generated a[href]"):
        href = (a.get("href") or "").strip()
        if "/wiki/" not in href:
            continue
        title_part = href.split("/wiki/", 1)[1].split("#")[0]
        title_lower = title_part.split("?", 1)[0].lower()
        if any(title_lower.startswith(p) for p in EXCLUDED_WIKI_TITLE_PREFIXES):
            continue
        text = a.get_text(strip=True)
        if not text or text.startswith(("Category:", "File:", "Template:")):
            continue
        abs_url = urljoin(category_page_url, href)
        out.append((text, abs_url))
    return out


def discover_identities_from_category_url(category_url: str, *, browser_headers: bool = False) -> tuple[list[tuple[str, str]], str | None]:
    headers = HTTP_HEADERS_BROWSER if browser_headers else HTTP_HEADERS
    status, html, err = fetch_html_with_retry(category_url, headers=headers)
    if status != 200 or not html:
        return [], err or f"HTTP_{status}"
    pairs = extract_identity_links_from_category(html, category_url)
    return pairs, None



def _valid_discovery_title(display_name: str) -> bool:
    """Exclude invalid listing titles, but keep playable LCB Sinner identities."""
    n = (display_name or "").strip()

    if not n:
        return False

    slug = slugify_identity_name(n)

    if slug == slugify_identity_name(UNKNOWN):
        return False

    if slug == "identities":
        return False

    return True


def merge_identity_discovery_lists(
    primary_pairs: list[tuple[str, str]],
    secondary_pairs: list[tuple[str, str]],
) -> tuple[list[dict[str, Any]], int]:
    """Deduplicate by id_code from display title text (slug convention). Prefer wiki.gg listing."""
    merged: dict[str, dict[str, Any]] = {}
    dup_secondary = 0

    def ingest(display_name: str, member_url: str, discovery_source_url: str) -> None:
        if not _valid_discovery_title(display_name):
            return
        idx = slugify_identity_name(display_name)
        if idx in merged:
            return
        canon = canonical_wiki_gg_identity_url(member_url)
        merged[idx] = {
            "display_name": display_name,
            "urls": companion_source_urls(canon, display_name),
            "_discovery_source_url": discovery_source_url,
        }

    for display_name, url in primary_pairs:
        ingest(display_name, url, WIKI_GG_CATEGORY_IDENTITIES)

    for display_name, url in secondary_pairs:
        if not _valid_discovery_title(display_name):
            continue
        idx = slugify_identity_name(display_name)
        if idx in merged:
            dup_secondary += 1
            continue
        ingest(display_name, url, FANDOM_CATEGORY_IDENTITIES)

    return list(merged.values()), dup_secondary


def extract_limbusdeck_identity_slugs(html: str) -> list[str]:
    found = re.findall(r"/en/database/identities/([a-z0-9-]+)", html, flags=re.I)
    out: list[str] = []
    seen: set[str] = set()
    for s in found:
        low = s.lower()
        if low in seen:
            continue
        seen.add(low)
        out.append(low)
    return out


def discover_bulk_targets() -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Discover wiki.gg identities + optional Fandom merge + limbusdeck slug metrics."""
    stats: dict[str, Any] = {
        "wiki_gg_pairs_raw": 0,
        "wiki_gg_pairs": 0,
        "wiki_gg_pairs_filtered_out": 0,
        "fandom_pairs_raw": 0,
        "fandom_pairs": 0,
        "fandom_error": None,
        "limbusdeck_slugs": 0,
        "limbusdeck_fetch_error": None,
        "duplicate_secondary_skipped": 0,
    }

    wiki_pairs, w_err = discover_identities_from_category_url(WIKI_GG_CATEGORY_IDENTITIES)
    stats["wiki_gg_pairs_raw"] = len(wiki_pairs)
    wiki_pairs = [(d, u) for d, u in wiki_pairs if _valid_discovery_title(d)]
    stats["wiki_gg_pairs"] = len(wiki_pairs)
    stats["wiki_gg_pairs_filtered_out"] = stats["wiki_gg_pairs_raw"] - stats["wiki_gg_pairs"]
    if w_err:
        stats["wiki_gg_error"] = w_err

    fandom_pairs: list[tuple[str, str]] = []
    fp, f_err = discover_identities_from_category_url(FANDOM_CATEGORY_IDENTITIES, browser_headers=True)
    stats["fandom_pairs_raw"] = len(fp)
    fp_f = [(d, u) for d, u in fp if _valid_discovery_title(d)]
    stats["fandom_pairs"] = len(fp_f)
    stats["fandom_error"] = f_err
    if not f_err:
        fandom_pairs = fp_f

    deck_slugs: list[str] = []
    ds, dh, d_err = fetch_html_with_retry(LIMBUSDECK_IDENTITIES_INDEX, headers=HTTP_HEADERS_BROWSER)
    stats["limbusdeck_fetch_error"] = d_err
    if ds == 200 and dh:
        deck_slugs = extract_limbusdeck_identity_slugs(dh)
    stats["limbusdeck_slugs"] = len(deck_slugs)

    merged, dup_skip = merge_identity_discovery_lists(wiki_pairs, fandom_pairs)
    stats["duplicate_secondary_skipped"] = dup_skip
    stats["discovered_unique_targets"] = len(merged)

    merged.sort(key=lambda x: slugify_identity_name(x["display_name"]))
    wiki_id_codes = [slugify_identity_name(d) for d, _ in wiki_pairs]
    stats["duplicate_primary_same_category_url"] = len(wiki_pairs) - len(set(wiki_id_codes))
    return merged, stats


def dedupe_import_bundle(
    out_rows: list[dict[str, str]],
    meta_rows: list[dict[str, Any]],
    discovery_audit: list[dict[str, str]] | None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]], list[dict[str, str]] | None, int]:
    """Keep the strongest row per id_code (filled fields, then parsed status). Preserves deterministic order."""
    if not out_rows:
        return out_rows, meta_rows, discovery_audit, 0
    audits: list[dict[str, str] | None]
    if discovery_audit is not None:
        audits = list(discovery_audit)
    else:
        audits = [None] * len(out_rows)

    best_score: dict[str, tuple[int, int]] = {}
    best_row: dict[str, dict[str, str]] = {}
    best_meta: dict[str, dict[str, Any]] = {}
    best_aud: dict[str, dict[str, str] | None] = {}

    for row, meta, aud in zip(out_rows, meta_rows, audits):
        ic = row["id_code"]
        score = (int(meta.get("parsed_fields_count") or 0), 1 if meta.get("import_status") == "parsed" else 0)
        prev = best_score.get(ic)
        if prev is None or score > prev:
            best_score[ic] = score
            best_row[ic] = row
            best_meta[ic] = meta
            best_aud[ic] = aud

    sorted_ids = sorted(best_row.keys())
    new_out = [best_row[i] for i in sorted_ids]
    new_meta = [best_meta[i] for i in sorted_ids]
    new_aud_list = [best_aud[i] for i in sorted_ids] if discovery_audit is not None else None
    removed = len(out_rows) - len(new_out)
    return new_out, new_meta, new_aud_list, removed


def write_discovered_sources_csv(rows: list[dict[str, str]]) -> None:
    DISCOVERED_SOURCES_PATH.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "id_code_guess",
        "display_name_guess",
        "sinner_guess",
        "source_priority",
        "source_url",
        "discovery_source_url",
        "discovery_status",
        "notes",
    ]
    with DISCOVERED_SOURCES_PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def _parse_speed_hp_def(lines: list[str]) -> tuple[str, str, str, str, str]:
    hp = atk = de = smin = smax = ""
    try:
        si = lines.index("Status")
    except ValueError:
        return hp, atk, de, smin, smax
    chunk = lines[si + 1 : si + 6]
    nums = [ln for ln in chunk if re.fullmatch(r"\d+", ln) or re.fullmatch(r"\d+~\d+", ln)]
    if len(nums) >= 3:
        hp = nums[0]
        if "~" in nums[1]:
            parts = nums[1].split("~", 1)
            smin, smax = parts[0].strip(), parts[1].strip()
        de = nums[2]
    return hp, atk, de, smin, smax


def _traits_block(lines: list[str]) -> list[str]:
    try:
        ti = lines.index("Traits")
        si = lines.index("Status")
    except ValueError:
        return []
    block = []
    for ln in lines[ti + 1 : si]:
        if not ln.strip():
            continue
        if ln in {"This Mirror World's name and icon are unofficial"}:
            continue
        if ln.startswith("and based on"):
            continue
        block.append(ln.strip())
    return block


def _resistance_blob(lines: list[str]) -> str:
    try:
        ri = lines.index("Resistances")
    except ValueError:
        return ""
    parts: list[str] = []
    for ln in lines[ri + 1 : ri + 12]:
        if ln in {"Panic Type", "Skills", "Combat Passives"}:
            break
        parts.append(ln.strip())
    return " ".join(p for p in parts if p).strip()


def _extract_categories(soup: BeautifulSoup) -> list[str]:
    out: list[str] = []
    cat = soup.select_one("#mw-normal-catlinks") or soup.select_one(".mw-normal-catlinks")
    if not cat:
        return out
    for a in cat.select("a[href]"):
        t = a.get_text(strip=True)
        if not t or t.lower() == "categories":
            continue
        out.append(t)
    return out


def _guess_archetype(skill_blob: str, passive_blob: str, categories: list[str]) -> str:
    blob = f"{skill_blob}\n{passive_blob}\n{' '.join(categories)}".lower()
    for kw in ARCHETYPE_KEYWORDS:
        if kw in blob:
            return kw
    return UNKNOWN


def _uptie_tier_from_lines(lines: list[str]) -> str:
    try:
        si = lines.index("Skills")
    except ValueError:
        si = len(lines)
    blob = "\n".join(lines[:si])
    m_hdr = re.search(r"(?im)^[^\n]{0,56}\bUptie\s+(IV|III|II|IX|VIII|VII|VI|V|I)\b", blob)
    if m_hdr:
        key = m_hdr.group(1).upper()
        span_start = max(0, m_hdr.start() - 160)
        span_end = min(len(blob), m_hdr.end() + 160)
        ctx = blob[span_start:span_end]
        if not re.search(
            r"(?i)uptie\s+tier\s+(?:ii|iii|iv|i)\+|"
            r"unlocked at uptie tier|unlocked by default|uptie tier ii\+|uptie tier iii\+|"
            r"skill \d+ is unlocked",
            ctx,
        ):
            val = ROMAN_UPTIE.get(key)
            if val is not None:
                return str(val)
    for m in re.finditer(rf"\b({_ROMAN_UPTIE_PATTERN})\b", blob, flags=re.I):
        span_start = max(0, m.start() - 160)
        span_end = min(len(blob), m.end() + 160)
        ctx = blob[span_start:span_end]
        if re.search(
            r"(?i)uptie\s+tier\s+(?:ii|iii|iv|i)\+|"
            r"unlocked at uptie tier|unlocked by default|uptie tier ii\+|uptie tier iii\+|"
            r"uptie iii animation|skill \d+ is unlocked",
            ctx,
        ):
            continue
        abs_pre = blob[max(0, m.start() - 14) : m.start()]
        if re.search(r"(?i)hardblood\s+$", abs_pre):
            continue
        key = m.group(1).upper()
        val = ROMAN_UPTIE.get(key)
        if val is not None:
            return str(val)
    if re.search(r"(?i)\buptie\s+I\b", blob):
        return "1"
    return ""


def _slice_lines(lines: list[str], start: str, end: str | None) -> list[str]:
    try:
        i0 = lines.index(start)
    except ValueError:
        return []
    if end is None:
        return lines[i0 + 1 :]
    try:
        i1 = lines.index(end, i0 + 1)
    except ValueError:
        return lines[i0 + 1 :]
    return lines[i0 + 1 : i1]


def _passive_blob(lines: list[str]) -> tuple[str, str]:
    combat = _slice_lines(lines, "Combat Passives", "Support Passive")
    support = _slice_lines(lines, "Support Passive", "Uptie")
    return "\n".join(combat).strip(), "\n".join(support).strip()


def _skill_plain_blob(lines: list[str]) -> str:
    try:
        si = lines.index("Skills")
    except ValueError:
        return ""
    try:
        ei = lines.index("Combat Passives", si + 1)
    except ValueError:
        ei = len(lines)
    return "\n".join(lines[si:ei]).strip()


def _parse_sin_ring_alt(panel: Any) -> str:
    icon = panel.select_one("div.skillIcon")
    if not icon:
        return ""
    for img in icon.find_all("img", alt=True):
        alt = img["alt"]
        m = re.fullmatch(r"([A-Za-z]+)\d+\.png", alt.strip())
        if m:
            return normalize_sin(m.group(1))
    return ""


def _select_uptie4_panel(
    soup: BeautifulSoup,
    article_id: str,
) -> Any | None:
    """
    Select only the Uptie IV version of a skill panel.
    Never mix data from different Uptie tiers.
    """
    article = soup.select_one(f"article[id='{article_id}']")
    if article is None:
        return None

    return article.select_one("#mw-customcollapsible-ut4")


def _parse_attack_skill_panel(article_id: str, soup: BeautifulSoup) -> dict[str, Any]:
    panel = _select_uptie4_panel(soup, article_id)
    out: dict[str, Any] = {
        "name": "",
        "attack_type": "",
        "sin": "",
        "offense_level": "",
        "identity_frag": "",
        "skill_bonus": "",
        "coin_count": "",
        "coin_power": "",
        "copies": "",
        "attack_weight": "",
        "unbreakable_coin_count": "",
        "effect_text_short": "",
        "effect_tags": "",
        "base_power": UNKNOWN,
    }
    if panel is None:
        return out

    html = str(panel)
    plain = panel.get_text("\n", strip=True)
    html, plain = _truncate_panel_before_alt_amt_x0(html, plain)

    span = panel.select_one('span[style*="margin-right:3em"]')
    if span:
        out["name"] = span.get_text(strip=True)

    out["sin"] = _parse_sin_ring_alt(panel)

    idx = html.find("SkillAttack.png")
    atk_near = extract_attack_type_near_skill_attack(html, idx)
    if atk_near:
        out["attack_type"] = atk_near
    else:
        atk_m = re.search(r'<img[^>]+alt="(Pierce|Slash|Blunt)\.png"', html, flags=re.I)
        if atk_m:
            out["attack_type"] = normalize_attack_type(atk_m.group(1))

    cp_m = re.search(
        r'alt="(?:Pierce|Slash|Blunt)\.png"[^>]*>\s*<b>\+\s*(\d+)</b>',
        html,
        flags=re.I | re.S,
    )
    if cp_m:
        out["coin_power"] = cp_m.group(1)

    if idx != -1:
        out["coin_count"] = str(count_skill_coin_images(html, idx))
        
        m_off = re.search(
            r"SkillAttack\.png.{0,500}?(\d+)\s*"
            r"\(\s*(\d+)\s*([+-])\s*(\d+)\s*\)",
            html[idx : idx + 1200],
            re.S | re.I,
        )

        if m_off:
            out["offense_level"] = m_off.group(1)
            out["identity_frag"] = m_off.group(2)

            sign = m_off.group(3)
            modifier = int(m_off.group(4))

            out["skill_bonus"] = str(
                modifier if sign == "+" else -modifier
            )


    aw = extract_attack_weight_numeric(html, plain, idx)
    if aw:
        out["attack_weight"] = aw

    amt_m = re.search(r"Amt\.\s*x\s*(\d+)", plain, flags=re.I)
    if amt_m and amt_m.group(1) != "0":
        out["copies"] = amt_m.group(1)

    out["unbreakable_coin_count"] = str(count_unbreakable_coin_images(html))

    
    fx = compact_effect_text(plain)
    out["effect_text_short"] = fx if fx else UNKNOWN

    out["effect_tags"] = extract_effect_tags(plain) or UNKNOWN

    # Fallback for missing skill name and Base Power
    header = parse_skill_header(plain.replace("\n", " "))

    if header is not None:
        if not out["name"]:
            out["name"] = header["name"]

        if out["base_power"] in ("", UNKNOWN):
            out["base_power"] = str(header["base_power"])

        if not out["coin_power"]:
            out["coin_power"] = str(header["coin_power"])

        if not out["offense_level"]:
            out["offense_level"] = str(header["offense_level"])

    return out


def _parse_defense_skill_panel(soup: BeautifulSoup) -> dict[str, Any]:
    panel = _select_uptie4_panel(soup, "Defense-0")
    out: dict[str, Any] = {
        "name": "",
        "type": "",
        "sin": "",
        "base_power": "",
        "coin_power": "",
        "level": "",
        "attack_weight": "",
        "effect_tags": "",
        "effect_text_short": "",
        "coin_count": "",
    }
    if panel is None:
        return out

    html = str(panel)
    plain = panel.get_text("\n", strip=True)
    html, plain = _truncate_panel_before_alt_amt_x0(html, plain)

    out["sin"] = _parse_sin_ring_alt(panel)

    span = panel.select_one('span[style*="margin-right:3em"]')
    if span:
        out["name"] = span.get_text(strip=True)

    out["type"] = normalize_defense_skill_type(html, plain)
        # Fallback: defense skill name and defense level
    # from the selected Uptie IV panel.
    defense_header = re.search(
        r"(\d+)\s*\+\s*(\d+)\s+"
        r"(Clashable\s+Guard|Clashable\s+Counter|Clashable\s+Evade|Guard|Counter|Evade)"
        r"\s+(\d+)\s*\(\s*\d+\s*[+-]\s*\d+\s*\)",
        plain.replace("\n", " "),
        flags=re.I,
    )

    if defense_header:
        if not out["name"]:
            out["name"] = defense_header.group(3).strip()

        if not out["level"]:
            out["level"] = defense_header.group(4)

    bp_m = re.search(
        r'<b>(\d+)</b>\s*<img[^>]+alt="(?:Guard|Counter|Evade|Pierce|Slash|Blunt)\.png"',
        html,
        flags=re.I | re.S,
    )
    if bp_m:
        out["base_power"] = bp_m.group(1)

    cp_m = re.search(
        r'alt="(?:Guard|Counter|Evade|Pierce|Slash|Blunt)\.png"[^>]*>\s*<b>\+\s*(\d+)</b>',
        html,
        flags=re.I | re.S,
    )
    if cp_m:
        out["coin_power"] = cp_m.group(1)

    marker = ""
    if "SkillDefense.png" in html:
        marker = "SkillDefense.png"
    elif "SkillAttack.png" in html:
        marker = "SkillAttack.png"

    idx = html.find(marker) if marker else -1
    if idx != -1:
        out["coin_count"] = str(count_skill_coin_images(html, idx))
        esc = re.escape(marker)
        m_lv = re.search(
            esc + r".{0,500}?(\d+)\s*\(\s*(\d+)\s*\+\s*(\d+)\s*\)",
            html[idx : idx + 1200],
            re.S | re.I,
        )
        if m_lv:
            out["level"] = m_lv.group(1)

    if not out["level"]:
        dl_m = re.search(r"(?i)defense\s*level[^\d]{0,30}(\d+)", plain)
        if dl_m:
            out["level"] = dl_m.group(1)

    aw = extract_attack_weight_numeric(html, plain, idx)
    if aw:
        out["attack_weight"] = aw

    fx = compact_effect_text(plain)
    out["effect_text_short"] = fx if fx else UNKNOWN
    out["effect_tags"] = extract_effect_tags(plain) or UNKNOWN
    return out


def parse_identity_page(url: str) -> dict[str, Any]:
    """
    Fetch and parse a single identity detail URL.

    Returns a dict with structured fields plus meta keys starting with '_'.
    """
    parsed: dict[str, Any] = {
        "display_name": "",
        "sinner": "",
        "faction": "",
        "archetype": "",
        "hp": "",
        "atk": "",
        "def": "",
        "speed_min": "",
        "speed_max": "",
        "identity_level": "",
        "uptie_tier": "",
        "skills": [{}, {}, {}],
        "defense_skill": {},
        "status_tags": "",
        "passive_tags": "",
        "ego_focus": "",
        "source_url": url,
        "_limitations": [],
        "_import_status": "partial",
        "_priority_used": _site_priority_label(urlparse(url).netloc),
        "_http_status": "",
        "_fetch_error": "",
        "_filled_preview": [],
        "_missing_preview": [],
    }

    status, html, err = fetch_html_with_retry(url)
    parsed["_http_status"] = str(status)
    if err:
        parsed["_fetch_error"] = err
        parsed["_limitations"].append(f"fetch_failed:{err}")
        parsed["_import_status"] = "partial"
        return parsed

    assert html is not None
    soup = BeautifulSoup(html, "html.parser")
    root = _mw_root(soup)
    if root is None:
        parsed["_limitations"].append("missing_mw-content-text_not_mediawiki_layout")
        parsed["_import_status"] = "partial"
        return parsed

    title_tag = soup.find("title")
    if title_tag and title_tag.string:
        raw_title = title_tag.string.strip()
        parsed["display_name"] = re.sub(r"\s*-\s*Limbus Company Wiki\s*$", "", raw_title, flags=re.I).strip()

    lines = [ln.strip() for ln in root.get_text("\n", strip=True).splitlines()]
    parsed["display_name"] = parsed["display_name"] or (lines[0] if lines else UNKNOWN)

    parsed["sinner"] = _infer_sinner(parsed["display_name"])
    if parsed["sinner"] == UNKNOWN:
        parsed["_limitations"].append("sinner_not_inferred")

    traits = _traits_block(lines)
    parsed["faction"] = normalize_semicolon_field("; ".join(traits)) if traits else UNKNOWN

    hp, atk, df, smin, smax = _parse_speed_hp_def(lines)
    parsed["hp"], parsed["atk"], parsed["def"] = hp, atk or "", df
    parsed["speed_min"], parsed["speed_max"] = smin, smax

    resist = _resistance_blob(lines)
    if resist:
        parsed["status_tags"] = resist
    else:
        parsed["status_tags"] = UNKNOWN
        parsed["_limitations"].append("resistance_block_missing_or_unparsed")

    passive_combat, passive_support = _passive_blob(lines)
    passive_blob = f"{passive_combat}\n{passive_support}".strip()
    passive_kw_tags = extract_effect_tags(passive_blob)
    parsed["passive_tags"] = passive_kw_tags or UNKNOWN

    skill_plain = _skill_plain_blob(lines)
    categories = _extract_categories(soup)
    parsed["archetype"] = _guess_archetype(skill_plain, passive_blob, categories)

    
    # Confirm Uptie IV from the actual HTML skill panels.
    required_panels = [
        "Skill_1-0",
        "Skill_2-0",
        "Skill_3-0",
        "Defense-0",
    ]

    has_complete_uptie4 = all(
        soup.select_one(
            f"article[id='{panel_id}'] #mw-customcollapsible-ut4"
        ) is not None
        for panel_id in required_panels
    )

    if has_complete_uptie4:
        parsed["uptie_tier"] = "4"
    else:
        parsed["uptie_tier"] = UNKNOWN
        parsed["_limitations"].append("uptie4_panels_missing")


    for idx, aid in enumerate(["Skill_1-0", "Skill_2-0", "Skill_3-0"], start=1):
        parsed["skills"][idx - 1] = _parse_attack_skill_panel(aid, soup)

    parsed["defense_skill"] = _parse_defense_skill_panel(soup)

    il_levels = [
        sk.get("identity_frag")
        for sk in parsed["skills"]
        if isinstance(sk, dict) and sk.get("identity_frag", "").isdigit()
    ]
    if il_levels:
        parsed["identity_level"] = il_levels[0]

    sins_order: list[str] = []
    for sk in parsed["skills"]:
        if isinstance(sk, dict):
            s = sk.get("sin", "")
            if s and s not in sins_order:
                sins_order.append(s)
    ds = ""
    if isinstance(parsed["defense_skill"], dict):
        ds = str(parsed["defense_skill"].get("sin") or "")
    if ds and ds not in sins_order:
        sins_order.append(ds)
    ego_bits = [s for s in sins_order if s and s != UNKNOWN]
    parsed["ego_focus"] = normalize_semicolon_field(";".join(ego_bits), delimiter=";") if ego_bits else UNKNOWN

    if all(isinstance(sk, dict) and sk.get("name") for sk in parsed["skills"]) and parsed["defense_skill"].get(
        "name"
    ):
        parsed["_import_status"] = "parsed"
    else:
        parsed["_limitations"].append("skill_or_defense_name_missing")

    return parsed


def build_seed_row(
    parsed: dict[str, Any],
    template_columns: list[str],
    *,
    parser_version: str,
    bulk_import: bool,
) -> dict[str, str]:
    limitations = list(parsed.get("_limitations", []))
    if parsed.get("_fetch_error"):
        limitations.append(f"http:{parsed.get('_fetch_error')}")

    bulk_suffix = " | bulk_import: true | is_verified: False" if bulk_import else ""
    note = (
        f"importer_parser_version: {parser_version}"
        " | source_type: web_auto_import"
        f"{bulk_suffix}"
        f" | source_priority_used: {parsed.get('_priority_used', UNKNOWN)}"
        f" | import_status: {parsed.get('_import_status', 'partial')}"
        f" | import_limitations: {'; '.join(limitations) if limitations else 'none noted'}"
        " | passive_scope_rule: combat passives active_combat_only; support passive support_slot_only"
        " | passive_res_requirement_rule: Res beside sin icon means owned-resource gate for passives; not damage resist rollup"
        " | skill_copy_vs_coin_rule: Amt. xN marks skill copies; Coin I+ lines and Coin.png row give coin count; x0 alt skills do not replace base copies"
        " | defense_icon_rule: shield-only or Guard text Guard; shield+sword or Counter Counter; circular arrow Evade; prefer explicit Clashable * label when present"
    )

    sinner = parsed.get("sinner") or UNKNOWN
    display_name = parsed.get("display_name") or UNKNOWN
    id_code = make_id_code(display_name, sinner)

    skills: list[dict[str, Any]] = parsed.get("skills") or [{}, {}, {}]
    ds: dict[str, Any] = parsed.get("defense_skill") or {}

    row: dict[str, str] = {c: "" for c in template_columns}
    row.update(
        {
            "id_code": id_code,
            "display_name": display_name,
            "sinner": sinner,
            "faction": parsed.get("faction") or UNKNOWN,
            "archetype": parsed.get("archetype") or UNKNOWN,
            "hp": parsed.get("hp") or "",
            "atk": parsed.get("atk") or "",
            "def": parsed.get("def") or "",
            "speed_min": parsed.get("speed_min") or "",
            "speed_max": parsed.get("speed_max") or "",
            "identity_level": parsed.get("identity_level") or UNKNOWN,
            "uptie_tier": parsed.get("uptie_tier") or UNKNOWN,
            "status_tags": parsed.get("status_tags") or UNKNOWN,
            "passive_tags": parsed.get("passive_tags") or UNKNOWN,
            "ego_focus": parsed.get("ego_focus") or UNKNOWN,
            "source_url": parsed.get("source_url") or UNKNOWN,
            "source_note": note,
            "is_verified": "False",
        }
    )

    for i in range(3):
        sk = skills[i] if i < len(skills) and isinstance(skills[i], dict) else {}
        p = i + 1
        row[f"skill_{p}_name"] = str(sk.get("name") or "")
        row[f"skill_{p}_attack_type"] = str(sk.get("attack_type") or UNKNOWN)
        row[f"skill_{p}_sin"] = str(sk.get("sin") or UNKNOWN)
        row[f"skill_{p}_base_power"] = str(sk.get("base_power") or UNKNOWN)
        row[f"skill_{p}_coin_power"] = str(sk.get("coin_power") or UNKNOWN)
        row[f"skill_{p}_coin_count"] = str(sk.get("coin_count") or UNKNOWN)
        row[f"skill_{p}_offense_level"] = str(sk.get("offense_level") or UNKNOWN)
        row[f"skill_{p}_attack_weight"] = str(sk.get("attack_weight") or UNKNOWN)
        row[f"skill_{p}_copies"] = str(sk.get("copies") or UNKNOWN)
        row[f"skill_{p}_unbreakable_coin_count"] = str(sk.get("unbreakable_coin_count") or "")
        row[f"skill_{p}_effect_tags"] = str(sk.get("effect_tags") or UNKNOWN)
        row[f"skill_{p}_effect_text_short"] = str(sk.get("effect_text_short") or UNKNOWN)

    row["defense_skill_name"] = str(ds.get("name") or "")
    row["defense_skill_type"] = str(ds.get("type") or UNKNOWN)
    row["defense_skill_base_power"] = str(ds.get("base_power") or UNKNOWN)
    row["defense_skill_coin_power"] = str(ds.get("coin_power") or UNKNOWN)
    row["defense_skill_level"] = str(ds.get("level") or UNKNOWN)
    row["defense_skill_attack_weight"] = str(ds.get("attack_weight") or UNKNOWN)
    row["defense_skill_effect_tags"] = str(ds.get("effect_tags") or UNKNOWN)
    row["defense_skill_effect_text_short"] = str(ds.get("effect_text_short") or UNKNOWN)

    # Ensure template column order only (already aligned)

    meta_cols = {"source_url", "source_note", "is_verified"}
    core_cols = [c for c in template_columns if c not in meta_cols]

    filled: list[str] = []
    missing: list[str] = []
    for col in core_cols:
        val = (row.get(col) or "").strip()
        if val and val != UNKNOWN:
            filled.append(col)
        else:
            missing.append(col)

    parsed["_filled_preview"] = filled
    parsed["_missing_preview"] = missing

    return row


def write_auto_seed(rows: list[dict[str, str]], template_columns: list[str]) -> None:
    AUTO_SEED_PATH.parent.mkdir(parents=True, exist_ok=True)
    with AUTO_SEED_PATH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=template_columns, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({c: row.get(c, "") for c in template_columns})


def _write_sources(rows_meta: list[dict[str, Any]]) -> None:
    SOURCES_PATH.parent.mkdir(parents=True, exist_ok=True)

    with SOURCES_PATH.open("w", encoding="utf-8", newline="") as f:
        fieldnames = [
            "id_code",
            "display_name",
            "source_url",
            "source_priority_used",
            "http_status",
            "parsed_fields_count",
            "missing_fields_count",
            "unknown_fields_count",
            "import_status",
            "limitations_summary",
        ]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        for meta in rows_meta:
            lim = "; ".join(meta.get("limitations", []))
            pf = meta.get("parsed_fields_count")
            mf = meta.get("missing_fields_count")
            uf = meta.get("unknown_fields_count")
            w.writerow(
                {
                    "id_code": meta.get("id_code", ""),
                    "display_name": meta.get("display_name", ""),
                    "source_url": meta.get("source_url", ""),
                    "source_priority_used": meta.get("source_priority_used", ""),
                    "http_status": meta.get("http_status", ""),
                    "parsed_fields_count": str(pf if pf is not None else ""),
                    "missing_fields_count": str(mf if mf is not None else ""),
                    "unknown_fields_count": str(uf if uf is not None else ""),
                    "import_status": meta.get("import_status", ""),
                    "limitations_summary": lim,
                }
            )


def _load_template_columns() -> list[str]:
    with TEMPLATE_PATH.open(encoding="utf-8", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
    return header


def _try_urls(target: dict[str, Any]) -> tuple[str | None, str | None, str | None, str | None]:
    last_status = None
    last_err = None
    for label, url in target["urls"]:
        logging.info("Fetching candidate url (%s): %s", label, url)
        hdr = HTTP_HEADERS_BROWSER if label == "fandom" else HTTP_HEADERS
        status, html, err = fetch_html_with_retry(url, headers=hdr)
        last_status = str(status)
        last_err = err
        if status == 200 and html:
            root = BeautifulSoup(html, "html.parser").find(id="mw-content-text")
            if root and root.get_text(strip=True):
                return url, label, last_status, None
            if label == "limbusdeck" and "database/identities" in url:
                logging.warning(
                    "Host %s returned 200 but is not a MediaWiki article for %s — trying next source.",
                    label,
                    target["display_name"],
                )
                continue
        logging.warning("Fetch failed for %s (%s): %s %s", target["display_name"], label, status, err or "")
    return None, None, last_status, last_err or "all_sources_failed"


def process_targets(
    targets: list[dict[str, Any]],
    template_columns: list[str],
    *,
    parser_version: str,
    bulk_import: bool,
    discovery_audit: list[dict[str, str]] | None,
) -> tuple[list[dict[str, str]], list[dict[str, Any]], dict[str, Any]]:
    out_rows: list[dict[str, str]] = []
    meta_rows: list[dict[str, Any]] = []

    for target in targets:
        name = target["display_name"]
        logging.info("Processing identity: %s", name)
        parsed: dict[str, Any] | None = None
        row: dict[str, str] | None = None
        page_fetch_ok = False
        try:
            url, label, http_status, err = _try_urls(target)
            page_fetch_ok = bool(url)
            if not url:
                parsed = {
                    "display_name": name,
                    "sinner": _infer_sinner(name),
                    "source_url": target["urls"][0][1],
                    "_limitations": [
                        f"no_usable_html_after_trying_sources:{err}",
                        "partial_row_written",
                    ],
                    "_import_status": "partial",
                    "_priority_used": target["urls"][0][0],
                    "_http_status": http_status or "",
                    "_fetch_error": err or "",
                    "skills": [{}, {}, {}],
                    "defense_skill": {},
                    "faction": UNKNOWN,
                    "archetype": UNKNOWN,
                    "hp": "",
                    "atk": "",
                    "def": "",
                    "speed_min": "",
                    "speed_max": "",
                    "identity_level": UNKNOWN,
                    "uptie_tier": UNKNOWN,
                    "status_tags": UNKNOWN,
                    "passive_tags": UNKNOWN,
                    "ego_focus": UNKNOWN,
                }
            else:
                parsed = parse_identity_page(url)
                parsed["_priority_used"] = label or parsed.get("_priority_used")
                if label:
                    parsed["_http_status"] = str(http_status)

            logging.info(
                "Using source_url=%s priority=%s", parsed.get("source_url"), parsed.get("_priority_used")
            )
            row = build_seed_row(parsed, template_columns, parser_version=parser_version, bulk_import=bulk_import)
        except Exception as exc:
            logging.exception("Failed to import identity=%s", name)
            parsed = {
                "display_name": name,
                "sinner": _infer_sinner(name),
                "source_url": target["urls"][0][1],
                "_limitations": [f"unexpected_exception:{exc!r}", "partial_row_written"],
                "_import_status": "partial",
                "_priority_used": target["urls"][0][0],
                "_http_status": "",
                "_fetch_error": repr(exc),
                "skills": [{}, {}, {}],
                "defense_skill": {},
                "faction": UNKNOWN,
                "archetype": UNKNOWN,
                "hp": "",
                "atk": "",
                "def": "",
                "speed_min": "",
                "speed_max": "",
                "identity_level": UNKNOWN,
                "uptie_tier": UNKNOWN,
                "status_tags": UNKNOWN,
                "passive_tags": UNKNOWN,
                "ego_focus": UNKNOWN,
            }
            row = build_seed_row(parsed, template_columns, parser_version=parser_version, bulk_import=bulk_import)

        assert parsed is not None and row is not None

        meta_cols = {"source_url", "source_note", "is_verified"}
        core_cols = [c for c in template_columns if c not in meta_cols]
        filled = [c for c in core_cols if (row.get(c) or "").strip() and (row.get(c) or "").strip() != UNKNOWN]
        missing = [c for c in core_cols if c not in filled]
        unknown_fields_count = sum(
            1 for c in core_cols if (row.get(c) or "").strip() == UNKNOWN
        )

        logging.info(
            "Parsed identity=%s filled_fields (%s): %s",
            row["id_code"],
            len(filled),
            ", ".join(filled[:25]) + ("..." if len(filled) > 25 else ""),
        )
        logging.info(
            "Parsed identity=%s missing_fields (%s): %s",
            row["id_code"],
            len(missing),
            ", ".join(missing[:25]) + ("..." if len(missing) > 25 else ""),
        )

        out_rows.append(row)
        lim_summary_parts = list(parsed.get("_limitations", []))
        if missing:
            lim_summary_parts.append("missing_or_unknown_fields:" + ",".join(missing))
        meta_rows.append(
            {
                "id_code": row["id_code"],
                "display_name": row["display_name"],
                "source_url": row["source_url"],
                "source_priority_used": str(parsed.get("_priority_used", "")),
                "http_status": str(parsed.get("_http_status", "")),
                "import_status": str(parsed.get("_import_status", "")),
                "parsed_fields_count": len(filled),
                "missing_fields_count": len(missing),
                "unknown_fields_count": unknown_fields_count,
                "limitations": lim_summary_parts,
                "page_fetch_ok": page_fetch_ok,
            }
        )

        if discovery_audit is not None:
            discovery_audit.append(
                {
                    "id_code_guess": row["id_code"],
                    "display_name_guess": row["display_name"],
                    "sinner_guess": row["sinner"],
                    "source_priority": str(parsed.get("_priority_used", "")),
                    "source_url": row["source_url"],
                    "discovery_source_url": str(target.get("_discovery_source_url", "")),
                    "discovery_status": str(parsed.get("_import_status", "")),
                    "notes": "; ".join(str(x) for x in parsed.get("_limitations", [])[:16]),
                }
            )

    out_rows, meta_rows, new_audit_rows, collapsed_dupes = dedupe_import_bundle(out_rows, meta_rows, discovery_audit)
    if discovery_audit is not None and new_audit_rows is not None:
        discovery_audit[:] = new_audit_rows

    counters = {
        "failed_fetch_pages": sum(1 for m in meta_rows if not m.get("page_fetch_ok")),
        "parsed_pages": sum(1 for m in meta_rows if m.get("import_status") == "parsed"),
        "collapsed_duplicate_id_rows": collapsed_dupes,
    }
    return out_rows, meta_rows, counters


def print_post_verify(out_rows: list[dict[str, str]], template_columns: list[str]) -> None:
    print("\nVerification:")
    print(f"  auto_seed_exists={AUTO_SEED_PATH.is_file()}")
    with AUTO_SEED_PATH.open(encoding="utf-8", newline="") as f:
        r = csv.reader(f)
        auto_header = next(r)
    print(f"  schema_matches_template={auto_header == template_columns}")
    verified_flags = {row["is_verified"].strip().lower() for row in out_rows}
    print(f"  all_rows_is_verified_false={verified_flags == {'false'}}")
    urls_ok = all((row.get("source_url") or "").startswith("http") for row in out_rows)
    print(f"  all_rows_have_http_source_url={urls_ok}")
    id_codes = [row["id_code"] for row in out_rows]
    dup_auto = len(id_codes) - len(set(id_codes))
    print(f"  duplicate_id_codes_in_output={dup_auto}")


def print_bulk_validation_summary(
    out_rows: list[dict[str, str]],
    meta_rows: list[dict[str, Any]],
    template_columns: list[str],
    discovery_stats: dict[str, Any],
) -> None:
    print_post_verify(out_rows, template_columns)
    print("\nBulk metrics:")
    print(f"  discovered_identity_urls_raw_wiki_gg={discovery_stats.get('wiki_gg_pairs_raw', discovery_stats.get('wiki_gg_pairs', 0))}")
    print(f"  discovered_identity_urls_wiki_gg_after_hub_filter={discovery_stats.get('wiki_gg_pairs', 0)}")
    print(f"  wiki_gg_hub_pages_filtered_out={discovery_stats.get('wiki_gg_pairs_filtered_out', 0)}")
    print(f"  discovered_identity_urls_raw_fandom={discovery_stats.get('fandom_pairs_raw', discovery_stats.get('fandom_pairs', 0))}")
    print(f"  discovered_identity_urls_fandom_after_hub_filter={discovery_stats.get('fandom_pairs', 0)}")
    print(f"  limbusdeck_slug_paths_seen={discovery_stats.get('limbusdeck_slugs', 0)}")
    print(f"  unique_targets_after_dedupe={discovery_stats.get('discovered_unique_targets', 0)}")
    print(f"  duplicate_primary_same_category_url={discovery_stats.get('duplicate_primary_same_category_url', 0)}")
    print(f"  duplicate_secondary_skipped={discovery_stats.get('duplicate_secondary_skipped', 0)}")
    print(f"  collapsed_duplicate_id_rows={discovery_stats.get('collapsed_duplicate_id_rows', 0)}")
    print(f"  total_auto_rows_written={len(out_rows)}")
    failed = sum(1 for m in meta_rows if not m.get("page_fetch_ok"))
    parsed_ok = sum(1 for m in meta_rows if m.get("import_status") == "parsed")
    print(f"  failed_fetch_any_usable_source={failed}")
    print(f"  parsed_import_status_ok={parsed_ok}")

    top_missing = sorted(meta_rows, key=lambda m: m.get("missing_fields_count", 0), reverse=True)[:20]
    print("\nTop 20 rows by missing_fields_count:")
    for m in top_missing:
        print(
            f"  {m['id_code']}\tmissing={m['missing_fields_count']}\tunknown={m['unknown_fields_count']}"
            f"\tparsed={m['parsed_fields_count']}\thttp={m['http_status']}"
        )

    sinners: dict[str, int] = {}
    for row in out_rows:
        s = (row.get("sinner") or "").strip()
        if s and s != UNKNOWN:
            sinners[s] = sinners.get(s, 0) + 1
    print("\nRows by parsed sinner (excluding UNKNOWN_FROM_SOURCE):")
    for sinner, cnt in sorted(sinners.items(), key=lambda kv: (-kv[1], kv[0])):
        print(f"  {sinner}: {cnt}")

    print("\nSummary (first column block):")
    print("id_code\tdisplay_name\tsource_url\tparsed_fields_count\tmissing_fields_count\tunknown_fields_count")
    for row, meta in zip(out_rows, meta_rows):
        print(
            f"{row['id_code']}\t{row['display_name']}\t{row['source_url']}\t"
            f"{meta['parsed_fields_count']}\t{meta['missing_fields_count']}\t{meta['unknown_fields_count']}"
        )


def run_mode_test() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    template_columns = _load_template_columns()
    out_rows, meta_rows, _counters = process_targets(
        DEFAULT_TARGETS,
        template_columns,
        parser_version=PARSER_VERSION_TEST,
        bulk_import=False,
        discovery_audit=None,
    )
    write_auto_seed(out_rows, template_columns)
    logging.info("Wrote %s", AUTO_SEED_PATH)
    _write_sources(meta_rows)
    logging.info("Wrote %s", SOURCES_PATH)

    print_post_verify(out_rows, template_columns)

    print("\nSummary:")
    print("id_code\tdisplay_name\tsource_url\tparsed_fields_count\tmissing_fields_count\tunknown_fields_count")
    for row, meta in zip(out_rows, meta_rows):
        print(
            f"{row['id_code']}\t{row['display_name']}\t{row['source_url']}\t"
            f"{meta['parsed_fields_count']}\t{meta['missing_fields_count']}\t{meta['unknown_fields_count']}"
        )


def run_mode_bulk() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    template_columns = _load_template_columns()

    backup_if_exists(AUTO_SEED_PATH, "identities_seed_auto_before_bulk")
    backup_if_exists(SOURCES_PATH, "identity_import_sources_before_bulk")

    bulk_targets, discovery_stats = discover_bulk_targets()
    audit_rows: list[dict[str, str]] = []

    out_rows, meta_rows, counters = process_targets(
        bulk_targets,
        template_columns,
        parser_version=PARSER_VERSION_BULK,
        bulk_import=True,
        discovery_audit=audit_rows,
    )
    discovery_stats["collapsed_duplicate_id_rows"] = counters.get("collapsed_duplicate_id_rows", 0)

    write_auto_seed(out_rows, template_columns)
    logging.info("Wrote %s", AUTO_SEED_PATH)
    _write_sources(meta_rows)
    logging.info("Wrote %s", SOURCES_PATH)

    write_discovered_sources_csv(audit_rows)
    logging.info("Wrote %s", DISCOVERED_SOURCES_PATH)

    print_bulk_validation_summary(out_rows, meta_rows, template_columns, discovery_stats)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Import unverified identity seed rows from fan wikis.")
    p.add_argument(
        "--mode",
        choices=("test", "bulk"),
        default="test",
        help='Discovery scope: "test" keeps three POC identities; "bulk" imports Category:Identities listings.',
    )
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if args.mode == "bulk":
        run_mode_bulk()
    else:
        run_mode_test()


if __name__ == "__main__":
    main(sys.argv[1:])
