"""
MVP 0.6.8 / 0.6.9 — Audit skill effects, defense effects, passives, and source_note quality.

Run from project root:

    python scripts/audit_identity_effects.py

Reads:
    data/interim/identities_seed.csv
    data/interim/identities_seed_template.csv

Writes (does not modify seed files):
    data/interim/identity_effects_audit_report.csv
    data/interim/identity_effects_audit_summary.csv

MVP 0.6.9: keyword/alias alignment with importer tag extraction; fewer false positives on
tag_without_text_support and passive/source_note checks (manual seed remains audited).

MVP 0.6.12.4: Love/Hate-family unique mechanics (and related wiki boilerplate) no longer force
generic ``charge`` / ``charge_count`` as missing_expected_tag unless standalone Charge wording
remains after masking; optional low hints for unique-mechanic tags (audit-only).

MVP 0.6.14: Effect tag taxonomy CSVs (manual overrides auto) drive alias hints, expected-tag
detection from text (alongside importer ``extract_effect_tags``), category-aware severities, and
``tag_missing_from_taxonomy`` for orphan seed tokens.

MVP 0.6.14.1: Taxonomy columns ``audit_strength`` / ``audit_expected_when`` / ``audit_notes``
gate ``missing_expected_tag`` noise (required / recommended / optional / context_only); stricter
taxonomy phrase matching (stopwords, masked wiki boilerplate parentheses).

MVP 0.6.14.2: ``tag_without_text_support`` searches a wider **support corpus** (field text,
field-specific ``source_note`` lines, ``status_tags`` / ``passive_tags``, adjacent skill/defense
summaries), adds substring/regex waivers, and skips or softens issues using taxonomy
``audit_strength``.
"""

from __future__ import annotations

import hashlib
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
TEMPLATE_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed_template.csv"
TAXONOMY_MANUAL_PATH = PROJECT_ROOT / "data" / "interim" / "effect_tag_taxonomy.csv"
TAXONOMY_AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "effect_tag_taxonomy_auto.csv"
REPORT_PATH = PROJECT_ROOT / "data" / "interim" / "identity_effects_audit_report.csv"
SUMMARY_PATH = PROJECT_ROOT / "data" / "interim" / "identity_effects_audit_summary.csv"

# MVP 0.6.12.4 baseline row count (for console comparison only).
LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_12_4 = 1049
# Post–MVP 0.6.14 taxonomy-aware audit (before 0.6.14.1 noise reduction).
LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_14 = 1843
# Post–MVP 0.6.14.1 (before tag_without_text_support corpus expansion).
LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_14_1 = 1683

REPORT_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "field",
    "issue_type",
    "severity",
    "current_value",
    "related_text",
    "expected_or_missing",
    "recommendation",
    "source_url",
]

SUMMARY_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "total_issues",
    "high_issues",
    "medium_issues",
    "low_issues",
    "missing_effect_text_count",
    "missing_effect_tags_count",
    "missing_expected_tag_count",
    "passive_coverage_issues",
    "support_passive_coverage_issues",
    "source_url_issues",
    "audit_priority",
    "recommended_action",
    "source_url",
]

REQUIRED_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "source_url",
    "source_note",
    "skill_1_effect_tags",
    "skill_1_effect_text_short",
    "skill_2_effect_tags",
    "skill_2_effect_text_short",
    "skill_3_effect_tags",
    "skill_3_effect_text_short",
    "defense_skill_effect_tags",
    "defense_skill_effect_text_short",
    "passive_tags",
    "status_tags",
]

UNKNOWN_MARKERS = frozenset(
    {
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)

GENERIC_SUBSTRINGS = [
    "unknown_from_source",
    "unknown_from_screenshot",
    "no additional listed effect",
    "source metadata only",
]

SKILL_TEXT_FIELDS = [
    "skill_1_effect_text_short",
    "skill_2_effect_text_short",
    "skill_3_effect_text_short",
]

DEFENSE_TEXT_FIELD = "defense_skill_effect_text_short"

# Populated from importer EFFECT_TAG_RULES on first use (keeps audit expectations aligned with extract_effect_tags).
TAG_TEXT_HINTS: dict[str, list[str]] = {}
TAG_SATISFACTION_ALIASES: dict[str, frozenset[str]] = {}

_IMPORTER_MODULE: Any = None

_OPTIONAL_AUDIT_TAGS_REGISTERED = False

# Optional mechanic tags (audit-only hints; not emitted by importer extract_effect_tags).
AUDIT_OPTIONAL_UNIQUE_MECHANIC_HINTS: dict[str, tuple[str, ...]] = {
    "love_hate": ("love/hate", "love-hate", "love and hate", "love/hate count"),
    "love_hate_count": ("love/hate count",),
    "hysteria": ("hysteria",),
    "magical_arcana": ("magical arcana",),
}

_LOVE_HATE_CHARGE_MASK_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"love/hate\s+count", re.I),
    re.compile(r"love/hate", re.I),
    re.compile(r"love-hate", re.I),
    re.compile(r"love\s+and\s+hate", re.I),
)


_EXTRA_ALIASES: dict[str, frozenset[str]] = {
    "atk_weight": frozenset({"atk_weight", "atk_weight_scaling"}),
    "atk_weight_scaling": frozenset({"atk_weight", "atk_weight_scaling"}),
    "hp_heal": frozenset({"hp_heal", "healing", "self_heal_on_hit"}),
    "healing": frozenset({"hp_heal", "healing", "self_heal_on_hit"}),
    "self_heal_on_hit": frozenset({"hp_heal", "healing", "self_heal_on_hit"}),
    "damage_up": frozenset({"damage_up", "damage_bonus"}),
    "damage_bonus": frozenset({"damage_up", "damage_bonus"}),
    "sp_heal": frozenset({"sp_heal"}),
    "sp_loss": frozenset({"sp_loss"}),
    "sp": frozenset({"sp", "sp_heal", "sp_loss"}),
}


def _get_importer():
    global _IMPORTER_MODULE
    if _IMPORTER_MODULE is None:
        import importlib.util

        path = PROJECT_ROOT / "scripts" / "import_identities_from_web.py"
        spec = importlib.util.spec_from_file_location("_lc_identity_importer_wiring", path)
        if spec is None or spec.loader is None:
            raise RuntimeError(f"Cannot load importer module from {path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _IMPORTER_MODULE = mod
    return _IMPORTER_MODULE


def _ensure_importer_effect_vocab() -> None:
    if TAG_TEXT_HINTS:
        return
    mod = _get_importer()
    for phrase, tag in mod.EFFECT_TAG_RULES:
        TAG_TEXT_HINTS.setdefault(tag, []).append(phrase.lower())
        TAG_SATISFACTION_ALIASES.setdefault(tag, frozenset({tag}))
    for k, v in _EXTRA_ALIASES.items():
        TAG_SATISFACTION_ALIASES[k] = v


def _register_optional_unique_mechanic_hints() -> None:
    """Extend TAG_TEXT_HINTS with optional wiki mechanic tokens (audit classification only)."""
    global _OPTIONAL_AUDIT_TAGS_REGISTERED
    _ensure_importer_effect_vocab()
    if _OPTIONAL_AUDIT_TAGS_REGISTERED:
        return
    for tag, phrases in AUDIT_OPTIONAL_UNIQUE_MECHANIC_HINTS.items():
        TAG_SATISFACTION_ALIASES.setdefault(tag, frozenset({tag}))
        for ph in phrases:
            TAG_TEXT_HINTS.setdefault(tag, []).append(ph.lower())
    _OPTIONAL_AUDIT_TAGS_REGISTERED = True


def unique_mechanic_audit_context_present(effect_plain: str) -> bool:
    """
    True when effect copy mentions Love/Hate-family or related unique-mechanic headings.
    Used to relax generic Charge expectations that come from wiki boilerplate.
    """
    tl = effect_plain.lower()
    if "love/hate" in tl or "love-hate" in tl or "love and hate" in tl or "love/hate count" in tl:
        return True
    if re.search(r"\bhysteria\b", tl):
        return True
    if "magical arcana" in tl:
        return True
    return False


_INTERACTS_NORMAL_CHARGE_BOILERPLATE = re.compile(
    # Wiki copies Love/Hate text even when the closing ")" is truncated in seed excerpts.
    r"\(\s*Interacts\s+the\s+same\s+way\s+as\s+normal\s+Charge\b[^\)]*(?:\)|\Z)",
    re.I,
)


def probe_plaintext_for_generic_charge(effect_plain: str) -> str:
    """
    Strip spans tied to Love/Hate resource boilerplate so leftover ``Charge`` counts as generic.
    """
    s = effect_plain
    s = _INTERACTS_NORMAL_CHARGE_BOILERPLATE.sub(" ", s)
    s = re.sub(r"\([^)]*\bnormal\s+charge\b[^)]*\)", " ", s, flags=re.I)
    s = re.sub(r"\([^)]*\bcharge\s+potency\b[^)]*\)", " ", s, flags=re.I)
    for pat in _LOVE_HATE_CHARGE_MASK_PATTERNS:
        s = pat.sub(" ", s)
    if unique_mechanic_audit_context_present(effect_plain):
        s = re.sub(r"\bunique\s+charge\b", " ", s, flags=re.I)
    return s


def generic_charge_word_present_after_masks(effect_plain: str) -> bool:
    probed = probe_plaintext_for_generic_charge(effect_plain).lower()
    if re.search(r"\bcharge\s+count\b", probed):
        return True
    if re.search(r"(?<![a-z])charge(?![a-z])", probed):
        return True
    return False


def filter_expected_tags_for_unique_mechanic_charge_false_positives(
    effect_plain: str, expected_from_text: set[str]
) -> set[str]:
    if not unique_mechanic_audit_context_present(effect_plain):
        return set(expected_from_text)
    if generic_charge_word_present_after_masks(effect_plain):
        return set(expected_from_text)
    out = set(expected_from_text)
    out.discard("charge")
    out.discard("charge_count")
    return out


# Extra regex waivers for tag_without_text_support (broad mechanistic tags vs terse wiki text).
TAG_TEXT_WAIVER_REGEX: dict[str, tuple[re.Pattern[str], ...]] = {
    "damage_bonus": (
        re.compile(r"\bdeal\s+\+\d+%\s+damage\b", re.I),
        re.compile(r"\bdeal\s+(?:\+\s*)?\d+%\s+more\s+damage\b", re.I),
        re.compile(r"\b%\s+more\s+damage\b", re.I),
        re.compile(r"\bdamage\s+bonus\b", re.I),
        re.compile(r"\bdeal\s*\+", re.I),
        re.compile(r"\bdeal\s+more\s+damage\b", re.I),
        re.compile(r"%\s*damage\b", re.I),
        re.compile(r"\bdamage\s+by\b", re.I),
        re.compile(r"\bdamage\s+for\s+every\b", re.I),
    ),
    "damage_up": (
        re.compile(r"\bdamage\s+up\b", re.I),
        re.compile(r"\bdeal\s+\+\d+%\s+damage\b", re.I),
        re.compile(r"\b%\s+more\s+damage\b", re.I),
    ),
    "speed_scaling_damage": (
        re.compile(r"\bspeed\s+difference\b", re.I),
        re.compile(r"\bspeed\s+faster\b", re.I),
        re.compile(r"\bfaster\s+than\b[^\n]{0,120}\bspeed\b", re.I),
        re.compile(r"\bfaster\s+than\s+target\b", re.I),
        re.compile(r"\bif\s+speed\s+faster\b", re.I),
        re.compile(r"\bspeed\s+is\s+faster\b", re.I),
        re.compile(r"\bspeed\s+scaling\b", re.I),
    ),
    "atk_weight_scaling": (
        re.compile(r"\batk\s+weight\b", re.I),
        re.compile(r"\battack\s+weight\b", re.I),
        re.compile(r"\bweight\s*\+", re.I),
    ),
    "atk_weight": (
        re.compile(r"\batk\s+weight\b", re.I),
        re.compile(r"\battack\s+weight\b", re.I),
        re.compile(r"\bweight\s*\+", re.I),
    ),
    "self_heal_on_hit": (
        re.compile(r"\bself[\s-]?heal\s+on\s+hit\b", re.I),
        re.compile(r"\bheal\s+on\s+hit\b", re.I),
        re.compile(r"\bheal[s]?[^\n]{0,40}\bhp\b", re.I),
        re.compile(r"\bheal[s]?[^\n]{0,40}%\s+of\s+[^\n]{0,40}damage\s+dealt\b", re.I),
    ),
    "hp_heal": (
        re.compile(r"\bheal[s]?[^\n]{0,40}\bhp\b", re.I),
        re.compile(r"\bheal\s+hp\b", re.I),
        re.compile(r"\brecover[s]?[^\n]{0,30}\bhp\b", re.I),
        re.compile(r"\bheals?\b", re.I),
        re.compile(r"\bhp\s+damage\s+dealt\b", re.I),
    ),
    "healing": (
        re.compile(r"\bheal[s]?[^\n]{0,40}\bhp\b", re.I),
        re.compile(r"\bheal\s+hp\b", re.I),
        re.compile(r"\bheals?\b", re.I),
    ),
    "coin_reuse": (
        re.compile(r"\breuse\s+coin\b", re.I),
        re.compile(r"\breuse\s+the\s+coin\b", re.I),
        re.compile(r"\breuse\s+-\s*on\s+hit\b", re.I),
    ),
    "coin_power": (
        re.compile(r"\bcoin\s+power\b", re.I),
        re.compile(r"\bcoin\s+power\s*\+", re.I),
        re.compile(r"\bgain\s+coin\s+power\b", re.I),
    ),
    "clash_power": (
        re.compile(r"\bclash\s+power\b", re.I),
        re.compile(r"\bclash\s+power\s*\+", re.I),
    ),
    "base_power": (
        re.compile(r"\bbase\s+power\b", re.I),
        re.compile(r"\bbase\s+power\s*\+", re.I),
    ),
    "final_power": (
        re.compile(r"\bfinal\s+power\b", re.I),
        re.compile(r"\bfinal\s+power\s*\+", re.I),
    ),
    "sp_heal": (
        re.compile(r"\bheal\s+sp\b", re.I),
        re.compile(r"\bheals\s+sp\b", re.I),
        re.compile(r"\brestore\s+sp\b", re.I),
    ),
    "sp_loss": (
        re.compile(r"\blose\s+sp\b", re.I),
        re.compile(r"\bloses\s+sp\b", re.I),
        re.compile(r"\btarget\s+loses\b", re.I),
        re.compile(r"\bsp\s+loss\b", re.I),
    ),
    "unbreakable_coin": (
        re.compile(r"\bunbreakable\s+coin\b", re.I),
        re.compile(r"\bunbreakable\b", re.I),
    ),
    "shield": (re.compile(r"\bshield\b", re.I),),
    "speed": (
        re.compile(r"\bspeed\b", re.I),
        re.compile(r"\bfaster\b", re.I),
        re.compile(r"\bslower\b", re.I),
    ),
    "assist_defense": (re.compile(r"\bassist\s+defense\b", re.I),),
    "bloodfiend": (
        re.compile(r"\bbloodfiend\b", re.I),
        re.compile(r"<bloodfiend>", re.I),
    ),
    "shimmering_bloodfiend": (
        re.compile(r"\bshimmering\b", re.I),
        re.compile(r"shimmering\[bloodfiend\]", re.I),
        re.compile(r"shimmering\s*\[\s*bloodfiend\s*\]", re.I),
    ),
    "random_negative_effect": (
        re.compile(r"\brandom\s+count\b", re.I),
        re.compile(r"\brandom\s+potency\b", re.I),
        re.compile(r"\brandom\s+count\s+among\b", re.I),
    ),
    "negative_effect_synergy": (
        re.compile(r"\bnegative\s+effect\b", re.I),
        re.compile(r"\bsynergy\b", re.I),
    ),
}

# Regex patterns matching lines in ``source_note`` that belong to a given tag field (MVP 0.6.14.2).
SOURCE_NOTE_FIELD_LINE_PATTERNS: dict[str, tuple[str, ...]] = {
    "skill_1_effect_tags": (
        r"skill_?1\b",
        r"\bskill\s*1\b",
        r"\bs1\b",
        r"first\s+skill",
        r"x1\b.*effect",
    ),
    "skill_2_effect_tags": (
        r"skill_?2\b",
        r"\bskill\s*2\b",
        r"\bs2\b",
        r"second\s+skill",
        r"x2\b.*effect",
    ),
    "skill_3_effect_tags": (
        r"skill_?3\b",
        r"\bskill\s*3\b",
        r"\bs3\b",
        r"third\s+skill",
        r"skill_?3_alt\b",
        r"skill\s*3\s*\(?alt",
        r"alt(?:ernate)?\s+skill\s*3",
        r"empowered\s+skill\s*3",
        r"x3\b.*effect",
    ),
    "defense_skill_effect_tags": (
        r"defense_?skill\b",
        r"defensive\s+skill",
        r"defense_?skill_alt\b",
        r"defensive\s+skill\s*\(?alt",
        r"\bcounter\b.*skill",
        r"\bguard\b.*skill",
    ),
}

# When no ``source_note`` line matches, take one bounded excerpt after a field keyword.
NOTE_SEGMENT_FALLBACK_SEARCH: dict[str, str] = {
    "skill_1_effect_tags": r"(?:skill[_\s]?1|skill\s*i\b)[^\n]{0,1200}",
    "skill_2_effect_tags": r"(?:skill[_\s]?2|skill\s*ii\b)[^\n]{0,1200}",
    "skill_3_effect_tags": r"(?:skill[_\s]?3(?:_alt)?|skill\s*iii\b|skill\s*3\s*\(?alt)[^\n]{0,1600}",
    "defense_skill_effect_tags": r"(?:defense[_\s]?skill(?:_alt)?|defensive\s+skill)[^\n]{0,1200}",
}

MINOR_MEDIUM_DOWNGRADE_TYPES = frozenset(
    {
        "text_too_short",
        "tag_without_text_support",
        "suspicious_generic_text",
        "passive_source_note_weak",
        "support_passive_documentation_gap",
        "source_note_missing_web_import_marker",
        "optional_unique_mechanic_tag_missing",
    }
)

TAG_WAIVER_ALIAS_GROUP: dict[str, tuple[str, ...]] = {
    "damage_bonus": ("damage_bonus", "damage_up"),
    "damage_up": ("damage_bonus", "damage_up"),
    "atk_weight": ("atk_weight", "atk_weight_scaling"),
    "atk_weight_scaling": ("atk_weight", "atk_weight_scaling"),
    "hp_heal": ("hp_heal", "healing", "self_heal_on_hit"),
    "healing": ("hp_heal", "healing", "self_heal_on_hit"),
    "self_heal_on_hit": ("hp_heal", "healing", "self_heal_on_hit"),
    "unbreakable": ("unbreakable_coin", "unbreakable"),
    "unbreakable_coin": ("unbreakable_coin", "unbreakable"),
}

# Broad skill modifiers: missing_expected_tag should not dominate triage (low severity).
BROAD_SKILL_MODIFIER_TAGS: frozenset[str] = frozenset(
    {
        "damage_bonus",
        "damage_up",
        "speed",
        "speed_difference",
        "speed_scaling_damage",
        "hp_heal",
        "healing",
        "self_heal_on_hit",
        "sp_heal",
        "sp_loss",
    }
)

# Aliases / display fragments this short are ignored unless they contain space or '/'.
MIN_TAXONOMY_ALIAS_CHARS = 4

# Substrings too generic for taxonomy-only phrase hits (avoid overmatching).
TAXONOMY_ALIAS_STOPWORDS: frozenset[str] = frozenset(
    {
        "damage",
        "power",
        "level",
        "count",
        "turn",
        "skill",
        "gain",
        "lose",
        "deal",
        "self",
        "ally",
        "foe",
        "speed",
        "heal",
    }
)

ALLOWED_AUDIT_STRENGTH = frozenset({"required", "recommended", "optional", "context_only"})
AUDIT_EXPECTED_WHEN_ALLOWED = frozenset({"explicit_count"})

COUNT_TAG_BASE_OVERRIDES: dict[str, str] = {"love_hate_count": "love_hate"}

_BOILERPLATE_INNER_SUBSTRINGS: tuple[str, ...] = (
    "interacts the same way",
    "normal charge",
    "charge potency",
    "see also",
    "compare to",
    "tooltip",
    "footnote",
)

_TAXONOMY_STATE: dict[str, Any] = {}


def parse_taxonomy_bool(val: Any) -> bool:
    s = cell_str(val).lower()
    return s in {"true", "1", "yes"}


def mask_parentheticals_for_taxonomy(effect_plain: str) -> str:
    """Remove likely wiki boilerplate in parentheses before taxonomy phrase scans."""

    if not effect_plain:
        return effect_plain

    def repl(m: re.Match[str]) -> str:
        inner = m.group(1)
        il = inner.lower()
        if len(inner) > 140:
            return " "
        if any(s in il for s in _BOILERPLATE_INNER_SUBSTRINGS):
            return " "
        return m.group(0)

    return re.sub(r"\(([^()]*)\)", repl, effect_plain)


def infer_audit_strength_from_taxonomy_row(row: pd.Series) -> str:
    """Defaults when ``audit_strength`` empty (MVP 0.6.14.1)."""
    tag = cell_str(row.get("tag")).strip().lower()
    cat = cell_str(row.get("category")).strip().lower()
    if parse_taxonomy_bool(row.get("is_unique_mechanic")) or cat == "unique_mechanic":
        return "optional"
    if cat in ("ego_mechanic", "faction_mechanic"):
        return "optional"
    if parse_taxonomy_bool(row.get("is_core_status")) or cat == "status":
        return "required"
    if cat in ("buff", "debuff", "resource"):
        return "required"
    if cat == "skill_modifier":
        return "recommended"
    if cat == "unknown":
        # Auto-mined stubs without editor classification — soften noise vs ``required``,
        # but do not promote everything to optional (would spam optional_unique_mechanic issues).
        return "recommended"
    return "recommended"


def effective_audit_strength_for_taxonomy_row(row: pd.Series) -> str:
    raw = cell_str(row.get("audit_strength")).strip().lower()
    if raw in ALLOWED_AUDIT_STRENGTH:
        return raw
    return infer_audit_strength_from_taxonomy_row(row)


def infer_audit_strength_importer_only(tag: str) -> str:
    """Fallback for tags produced by ``extract_effect_tags`` but absent from taxonomy union."""
    if tag.endswith("_count"):
        return "required"
    if tag in BROAD_SKILL_MODIFIER_TAGS:
        return "context_only"
    if tag in {"speed", "speed_difference", "damage_bonus", "shield", "speed_scaling_damage"}:
        return "context_only"
    if "_dmg_up" in tag or tag.endswith("_scaling"):
        return "recommended"
    return "recommended"


def resolve_effective_audit_strength(tag: str) -> str:
    sm = _TAXONOMY_STATE.get("audit_strength_map") or {}
    if tag in sm:
        return sm[tag]
    return infer_audit_strength_importer_only(tag)


def resolve_audit_expected_when(tag: str) -> str:
    wm = _TAXONOMY_STATE.get("audit_expected_when_map") or {}
    w = cell_str(wm.get(tag, "")).strip().lower()
    if w in AUDIT_EXPECTED_WHEN_ALLOWED:
        return w
    if tag.endswith("_count"):
        st = resolve_effective_audit_strength(tag)
        if st != "context_only":
            return "explicit_count"
    return ""


def count_tag_status_base(tag: str) -> str | None:
    if not tag.endswith("_count"):
        return None
    return COUNT_TAG_BASE_OVERRIDES.get(tag, tag[: -len("_count")])


def downgrade_severity_one(severity: str) -> str:
    return {"high": "medium", "medium": "low", "low": "low"}.get(severity, "low")


def explicit_status_count_in_text(effect_plain: str, base: str) -> bool:
    tl = effect_plain.lower()
    if base == "charge":
        pl = probe_plaintext_for_generic_charge(effect_plain).lower()
        return bool(
            re.search(r"\bcharge\s+count\b", pl)
            or re.search(r"\d+\+\s*charge\b", pl)
            or re.search(r"\bcharge\s+(?:potency|battery)\b", pl)
        )
    if base == "love_hate":
        return bool(re.search(r"love\s*/\s*hate\s+count\b", tl))
    bw = base.replace("_", " ")
    if re.search(rf"\b{re.escape(bw)}\s+count\b", tl):
        return True
    if re.search(rf"\bcount\b[^\n]{{0,160}}\b{re.escape(bw)}\b", tl):
        return True
    if re.search(rf"\d+\+\s*{re.escape(bw)}\b", tl):
        return True
    return False


def filter_expected_tags_with_audit_controls(effect_plain: str, tags: set[str]) -> set[str]:
    """Drop context_only expectations and count tags without explicit Count context."""
    out: set[str] = set()
    for tag in tags:
        st = resolve_effective_audit_strength(tag)
        if st == "context_only":
            continue
        when = resolve_audit_expected_when(tag)
        if when == "explicit_count":
            cb = count_tag_status_base(tag)
            if cb and not explicit_status_count_in_text(effect_plain, cb):
                continue
        out.add(tag)
    return out


def build_audit_control_maps(taxonomy_df: pd.DataFrame) -> tuple[dict[str, str], dict[str, str]]:
    strength_map: dict[str, str] = {}
    when_map: dict[str, str] = {}
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return strength_map, when_map
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        ast = effective_audit_strength_for_taxonomy_row(row)
        strength_map[tag] = ast
        aw = cell_str(row.get("audit_expected_when")).strip().lower()
        if aw not in AUDIT_EXPECTED_WHEN_ALLOWED:
            aw = ""
        if not aw and tag.endswith("_count") and ast != "context_only":
            aw = "explicit_count"
        when_map[tag] = aw
    return strength_map, when_map


def load_effect_tag_taxonomy() -> pd.DataFrame:
    """Load manual taxonomy first, then auto; manual rows win on duplicate ``tag``."""
    frames: list[pd.DataFrame] = []
    for path in (TAXONOMY_MANUAL_PATH, TAXONOMY_AUTO_PATH):
        if not path.is_file() or path.stat().st_size == 0:
            continue
        try:
            part = pd.read_csv(path, dtype=str).fillna("")
        except pd.errors.EmptyDataError:
            continue
        if "tag" not in part.columns:
            continue
        frames.append(part)
    if not frames:
        return pd.DataFrame()
    merged = pd.concat(frames, ignore_index=True)
    merged["_tag_k"] = merged["tag"].astype(str).str.strip().str.lower()
    merged = merged[merged["_tag_k"] != ""]
    merged = merged.drop_duplicates(subset="_tag_k", keep="first")
    return merged.drop(columns=["_tag_k"], errors="ignore")


def build_tag_category_map(taxonomy_df: pd.DataFrame) -> dict[str, str]:
    out: dict[str, str] = {}
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return out
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        out[tag] = cell_str(row.get("category")).strip().lower() or "unknown"
    return out


def build_unique_mechanic_set(taxonomy_df: pd.DataFrame) -> frozenset[str]:
    tags: set[str] = set()
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return frozenset()
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        cat = cell_str(row.get("category")).strip().lower()
        if parse_taxonomy_bool(row.get("is_unique_mechanic")) or cat == "unique_mechanic":
            tags.add(tag)
    return frozenset(tags)


def build_tag_alias_map(taxonomy_df: pd.DataFrame) -> dict[str, frozenset[str]]:
    """Canonical tag -> normalized helper tokens (tag + related_tags split)."""
    out: dict[str, set[str]] = defaultdict(set)
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return {}
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        out[tag].add(tag)
        for part in re.split(r"[;]", cell_str(row.get("related_tags"))):
            t = part.strip().lower().replace(" ", "_")
            if t:
                out[tag].add(t)
    return {k: frozenset(v) for k, v in out.items()}


def _taxonomy_phrase_usable(phrase: str) -> bool:
    p = phrase.strip().lower()
    if not p:
        return False
    if " " in p or "/" in p:
        return len(p) >= 3
    if len(p) < MIN_TAXONOMY_ALIAS_CHARS:
        return False
    if p in TAXONOMY_ALIAS_STOPWORDS:
        return False
    return True


def build_taxonomy_phrase_index(taxonomy_df: pd.DataFrame) -> list[tuple[int, str, tuple[str, ...]]]:
    """
    Rows sorted so longer phrases match first (reduces accidental short-token hits).
    Each item: (max_phrase_len, canonical_tag, phrase_tuple).
    Skips ``audit_strength=context_only`` rows so aliases do not invent expectations.
    """
    rows: list[tuple[int, str, tuple[str, ...]]] = []
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return rows
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        if effective_audit_strength_for_taxonomy_row(row) == "context_only":
            continue
        phrases: set[str] = set()
        dn = cell_str(row.get("display_name")).strip().lower()
        if _taxonomy_phrase_usable(dn):
            phrases.add(dn)
        for part in re.split(r"[;]", cell_str(row.get("aliases"))):
            p = part.strip().lower()
            if _taxonomy_phrase_usable(p):
                phrases.add(p)
        phrases.add(tag.replace("_", " "))
        phrases.add(tag.replace("_", "/"))
        ph_list = sorted(phrases, key=len, reverse=True)
        maxlen = len(ph_list[0]) if ph_list else 0
        rows.append((maxlen, tag, tuple(ph_list)))
    rows.sort(key=lambda x: -x[0])
    return rows


def taxonomy_phrase_matches(text_lower: str, phrase: str) -> bool:
    """Case-insensitive match; word boundaries for short single-token phrases."""
    ph = phrase.strip().lower()
    if not ph:
        return False
    if " " in ph or "/" in ph or len(ph) >= 8:
        return ph in text_lower
    return re.search(rf"\b{re.escape(ph)}\b", text_lower) is not None


def collect_expected_tags_from_taxonomy_text(
    effect_plain: str, phrase_index: list[tuple[int, str, tuple[str, ...]]]
) -> set[str]:
    if not effect_plain or not phrase_index:
        return set()
    tl = effect_plain.lower()
    found: set[str] = set()
    for _mlen, tag, phrases in phrase_index:
        for ph in phrases:
            if taxonomy_phrase_matches(tl, ph):
                found.add(tag)
                break
    return found


def merge_taxonomy_into_audit_vocab(taxonomy_df: pd.DataFrame) -> None:
    """Augment TAG_TEXT_HINTS / TAG_SATISFACTION_ALIASES / waiver groups from taxonomy rows."""
    _ensure_importer_effect_vocab()
    if taxonomy_df is None or len(taxonomy_df) == 0:
        return
    hint_seen: dict[str, set[str]] = defaultdict(set)
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).strip().lower()
        if not tag:
            continue
        dn = cell_str(row.get("display_name")).strip().lower()
        cand: list[str] = []
        if dn:
            cand.append(dn)
        for part in re.split(r"[;]", cell_str(row.get("aliases"))):
            p = part.strip().lower()
            if p:
                cand.append(p)
        cand.append(tag.replace("_", " "))
        cand.append(tag.replace("_", "/"))
        for ph in cand:
            if not ph:
                continue
            if ph not in hint_seen[tag]:
                hint_seen[tag].add(ph)
                TAG_TEXT_HINTS.setdefault(tag, []).append(ph.lower())

        sat = set(TAG_SATISFACTION_ALIASES.get(tag, frozenset({tag})))
        sat.add(tag)
        for part in re.split(r"[;]", cell_str(row.get("related_tags"))):
            rt = part.strip().lower().replace(" ", "_")
            if rt:
                sat.add(rt)
        TAG_SATISFACTION_ALIASES[tag] = frozenset(sat)


def bootstrap_taxonomy_audit_state(taxonomy_df: pd.DataFrame) -> None:
    global _TAXONOMY_STATE
    tag_set: set[str] = set()
    if len(taxonomy_df):
        tag_set = {cell_str(x).strip().lower() for x in taxonomy_df["tag"].tolist() if cell_str(x)}
        tag_set.discard("")
    audit_sm, audit_wm = build_audit_control_maps(taxonomy_df)
    _TAXONOMY_STATE = {
        "df": taxonomy_df,
        "tag_set": tag_set,
        "category_map": build_tag_category_map(taxonomy_df),
        "unique_mechanic_set": build_unique_mechanic_set(taxonomy_df),
        "alias_map": build_tag_alias_map(taxonomy_df),
        "audit_strength_map": audit_sm,
        "audit_expected_when_map": audit_wm,
        "phrase_index": build_taxonomy_phrase_index(taxonomy_df),
    }
    _register_optional_unique_mechanic_hints()
    merge_taxonomy_into_audit_vocab(taxonomy_df)


def severity_missing_expected_tag(canonical_tag: str) -> str:
    cat = _TAXONOMY_STATE.get("category_map", {}).get(canonical_tag, "unknown")
    ums = _TAXONOMY_STATE.get("unique_mechanic_set", frozenset())
    if canonical_tag in ums or cat == "unique_mechanic":
        return "low"
    if cat == "status":
        return "medium"
    if cat == "skill_modifier":
        if canonical_tag in BROAD_SKILL_MODIFIER_TAGS:
            return "low"
        return "medium"
    if cat in ("buff", "debuff"):
        return "medium"
    if cat == "resource":
        return "medium"
    if cat in ("ego_mechanic", "faction_mechanic"):
        return "low"
    return "medium"


def parse_seed_tags_filtered(tag_str: str) -> set[str]:
    """Tag tokens from seed fields suitable for taxonomy-unknown checks."""
    out: set[str] = set()
    if not tag_str or not str(tag_str).strip():
        return out
    parts = re.split(r"[;,]", str(tag_str))
    for p in parts:
        t = p.strip().lower().replace(" ", "_")
        if not t or t.upper() in UNKNOWN_MARKERS:
            continue
        out.add(t)
    return out


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def is_missing_value(val: Any) -> bool:
    s = cell_str(val)
    if not s:
        return True
    return s.upper() in UNKNOWN_MARKERS


def parse_bool_verified(val: Any) -> bool:
    s = cell_str(val).lower()
    return s in {"true", "1", "yes"}


def parse_tags(tag_str: str) -> set[str]:
    if not tag_str:
        return set()
    parts = re.split(r"[;,]", tag_str)
    out: set[str] = set()
    for p in parts:
        t = p.strip().lower().replace(" ", "_")
        if t:
            out.add(t)
    return out


def phrase_in_effect_text(text_lower: str, phrase: str) -> bool:
    """Match phrase in lowercased effect text; word boundaries for single-token phrases."""
    if " " in phrase:
        return phrase in text_lower
    return re.search(rf"\b{re.escape(phrase)}\b", text_lower) is not None


def collect_expected_tags_from_text(effect_plain: str) -> set[str]:
    """Expected tags from effect short text — uses the same rules as extract_effect_tags (importer)."""
    _ensure_importer_effect_vocab()
    raw = _get_importer().extract_effect_tags(effect_plain or "")
    return parse_tags(raw)


def collect_expected_tags_union(effect_plain: str) -> set[str]:
    """Importer extraction ∪ taxonomy phrase hits (masked boilerplate parens)."""
    imp = collect_expected_tags_from_text(effect_plain)
    phrase_index = _TAXONOMY_STATE.get("phrase_index") or []
    masked = mask_parentheticals_for_taxonomy(effect_plain)
    tax = collect_expected_tags_from_taxonomy_text(masked, phrase_index)
    return imp | tax


def tag_expectation_satisfied(expected_tag: str, tags_set: set[str]) -> bool:
    acceptable = TAG_SATISFACTION_ALIASES.get(expected_tag, frozenset({expected_tag}))
    return bool(tags_set & acceptable)


def tag_has_text_support(tag: str, text_lower: str) -> bool:
    """True if short effect text supports this tag via hints or importer-style regex waivers."""
    group = TAG_WAIVER_ALIAS_GROUP.get(tag, (tag,))
    for at in group:
        for h in TAG_TEXT_HINTS.get(at, []):
            if phrase_in_effect_text(text_lower, h):
                return True
        for rx in TAG_TEXT_WAIVER_REGEX.get(at, ()):
            if rx.search(text_lower):
                return True
    return False


def extract_source_note_segments_for_field(tags_field: str, source_note: str) -> str:
    """Lines from ``source_note`` that mention the skill/defense slice for this tag column."""
    pats = SOURCE_NOTE_FIELD_LINE_PATTERNS.get(tags_field)
    if not pats or not cell_str(source_note):
        return ""
    kept: list[str] = []
    for line in source_note.splitlines():
        ls = line.strip()
        if not ls:
            continue
        ll = ls.lower()
        if any(re.search(p, ll) for p in pats):
            kept.append(ls)
    if kept:
        return "\n".join(kept)
    fallback_pat = NOTE_SEGMENT_FALLBACK_SEARCH.get(tags_field)
    if fallback_pat:
        m = re.search(fallback_pat, source_note, flags=re.I | re.S)
        if m:
            return m.group(0).strip()
    return ""


def adjacent_skill_defense_summaries(row: pd.Series, primary_text_key: str) -> list[str]:
    keys = [
        "skill_1_effect_text_short",
        "skill_2_effect_text_short",
        "skill_3_effect_text_short",
        DEFENSE_TEXT_FIELD,
    ]
    out: list[str] = []
    for k in keys:
        if k == primary_text_key:
            continue
        v = cell_str(row.get(k))
        if v and not is_missing_value(v):
            out.append(v)
    return out


def build_support_corpus_lower(
    row: pd.Series,
    tags_field: str,
    primary_text_key: str,
    source_note: str,
) -> str:
    chunks: list[str] = []
    primary = cell_str(row.get(primary_text_key))
    if primary:
        chunks.append(primary)
    seg = extract_source_note_segments_for_field(tags_field, source_note)
    if seg:
        chunks.append(seg)
    st = cell_str(row.get("status_tags"))
    if st:
        chunks.append(st)
    pt = cell_str(row.get("passive_tags"))
    if pt:
        chunks.append(pt)
    chunks.extend(adjacent_skill_defense_summaries(row, primary_text_key))
    return "\n".join(chunks).lower()


def taxonomy_row_for_tag(tag: str) -> pd.Series | None:
    df = _TAXONOMY_STATE.get("df")
    if df is None or len(df) == 0:
        return None
    m = df[df["tag"].astype(str).str.strip().str.lower() == tag]
    if len(m) == 0:
        return None
    return m.iloc[0]


def is_core_status_tag(tag: str) -> bool:
    r = taxonomy_row_for_tag(tag)
    if r is None:
        return False
    return parse_taxonomy_bool(r.get("is_core_status"))


def severity_for_tag_without_text_support(tag: str) -> str:
    """``tag_without_text_support`` never uses ``high`` (MVP 0.6.14.2)."""
    st = resolve_effective_audit_strength(tag)
    if st == "recommended":
        return "low"
    if st == "required" and is_core_status_tag(tag):
        return "medium"
    return "low"


def effect_text_looks_generic(low_val: str) -> bool:
    if any(g in low_val for g in GENERIC_SUBSTRINGS):
        return True
    return re.search(r"\bparsed\b", low_val) is not None


def adjust_severity(severity: str, verified: bool, issue_type: str) -> str:
    if not verified or severity != "medium":
        return severity
    if issue_type in MINOR_MEDIUM_DOWNGRADE_TYPES:
        return "low"
    return severity


def append_issue(
    rows: list[dict[str, Any]],
    *,
    id_code: str,
    display_name: str,
    sinner: str,
    archetype: str,
    is_verified: bool,
    field: str,
    issue_type: str,
    severity: str,
    current_value: str,
    related_text: str,
    expected_or_missing: str,
    recommendation: str,
    source_url: str,
) -> None:
    sev = adjust_severity(severity, is_verified, issue_type)
    rows.append(
        {
            "id_code": id_code,
            "display_name": display_name,
            "sinner": sinner,
            "archetype": archetype,
            "is_verified": is_verified,
            "field": field,
            "issue_type": issue_type,
            "severity": sev,
            "current_value": current_value[:2000] if current_value else "",
            "related_text": related_text[:2000] if related_text else "",
            "expected_or_missing": expected_or_missing[:2000] if expected_or_missing else "",
            "recommendation": recommendation,
            "source_url": source_url[:2000] if source_url else "",
        }
    )


def audit_row(row: pd.Series) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    id_code = cell_str(row.get("id_code"))
    display_name = cell_str(row.get("display_name"))
    sinner = cell_str(row.get("sinner"))
    archetype = cell_str(row.get("archetype"))
    verified = parse_bool_verified(row.get("is_verified"))
    source_url = cell_str(row.get("source_url"))
    source_note = cell_str(row.get("source_note"))
    note_lower = source_note.lower()

    meta = dict(
        id_code=id_code,
        display_name=display_name,
        sinner=sinner,
        archetype=archetype,
        is_verified=verified,
        source_url=source_url,
    )

    # --- 9. Source URL ---
    url_missing = is_missing_value(source_url)
    url_bad_scheme = not url_missing and not re.match(r"^https?://", source_url, re.I)
    if url_missing or url_bad_scheme:
        append_issue(
            issues,
            **meta,
            field="source_url",
            issue_type="source_url_invalid",
            severity="high",
            current_value=source_url,
            related_text="",
            expected_or_missing="http(s) URL",
            recommendation="review source page manually",
        )

    # --- 10. Parser markers for unverified rows ---
    if not verified:
        has_marker = ("web_auto_import" in note_lower) or ("importer_parser_version" in note_lower)
        if not has_marker:
            append_issue(
                issues,
                **meta,
                field="source_note",
                issue_type="source_note_missing_web_import_marker",
                severity="low",
                current_value=source_note[:500],
                related_text="",
                expected_or_missing="web_auto_import or importer_parser_version",
                recommendation="improve importer passive parser",
            )

    # --- Missing effect text (skills + defense) ---
    for field in SKILL_TEXT_FIELDS:
        val = cell_str(row.get(field))
        if is_missing_value(val):
            append_issue(
                issues,
                **meta,
                field=field,
                issue_type="missing_effect_text",
                severity="high",
                current_value=val,
                related_text="",
                expected_or_missing="non-empty skill effect summary",
                recommendation="compare with in-game screenshot",
            )
        elif val.upper() in UNKNOWN_MARKERS or val.upper().startswith("UNKNOWN"):
            append_issue(
                issues,
                **meta,
                field=field,
                issue_type="unknown_effect_text",
                severity="medium",
                current_value=val,
                related_text="",
                expected_or_missing="parsed effect text",
                recommendation="review source page manually",
            )

    def_text = cell_str(row.get(DEFENSE_TEXT_FIELD))
    if is_missing_value(def_text):
        append_issue(
            issues,
            **meta,
            field=DEFENSE_TEXT_FIELD,
            issue_type="missing_effect_text",
            severity="low",
            current_value=def_text,
            related_text="",
            expected_or_missing="defense effect summary",
            recommendation="compare with in-game screenshot",
        )
    elif def_text.upper() in UNKNOWN_MARKERS or def_text.upper().startswith("UNKNOWN"):
        append_issue(
            issues,
            **meta,
            field=DEFENSE_TEXT_FIELD,
            issue_type="unknown_effect_text",
            severity="medium",
            current_value=def_text,
            related_text="",
            expected_or_missing="parsed defense effect text",
            recommendation="review source page manually",
        )

    # --- Missing effect tags ---
    tag_pairs = [
        ("skill_1_effect_tags", "skill_1_effect_text_short"),
        ("skill_2_effect_tags", "skill_2_effect_text_short"),
        ("skill_3_effect_tags", "skill_3_effect_text_short"),
        ("defense_skill_effect_tags", DEFENSE_TEXT_FIELD),
        ("passive_tags", "passive_tags"),
        ("status_tags", "status_tags"),
    ]
    for tag_field, related_field in tag_pairs:
        tval = cell_str(row.get(tag_field))
        if is_missing_value(tval):
            passive_note_hints = (
                "passive" in note_lower
                or "passives" in note_lower
                or "passive_" in note_lower
                or "support passive" in note_lower
                or "support_passive" in note_lower
                or "support_slot_only" in note_lower
                or "passive_scope_rule" in note_lower
            )
            if tag_field == "passive_tags":
                sev = "medium" if verified and passive_note_hints else "high"
            else:
                sev = "medium"
            append_issue(
                issues,
                **meta,
                field=tag_field,
                issue_type="missing_effect_tags",
                severity=sev,
                current_value=tval,
                related_text=cell_str(row.get(related_field)) if related_field != tag_field else "",
                expected_or_missing="effect tags",
                recommendation="improve extract_effect_tags mapping",
            )

    # --- Suspicious / short text for skill + defense texts ---
    text_audit_fields = SKILL_TEXT_FIELDS + [DEFENSE_TEXT_FIELD]
    for field in text_audit_fields:
        val = cell_str(row.get(field))
        if not val or is_missing_value(val):
            continue
        low_val = val.lower()
        if effect_text_looks_generic(low_val):
            append_issue(
                issues,
                **meta,
                field=field,
                issue_type="suspicious_generic_text",
                severity="low",
                current_value=val[:800],
                related_text="",
                expected_or_missing="substantive effect description",
                recommendation="review source page manually",
            )
        if len(val) < 30:
            append_issue(
                issues,
                **meta,
                field=field,
                issue_type="text_too_short",
                severity="low",
                current_value=val,
                related_text="",
                expected_or_missing=">= 30 characters",
                recommendation="compare with in-game screenshot",
            )

    # --- Keyword vs tags (skills + defense) ---
    skill_pairs = [
        ("skill_1_effect_tags", "skill_1_effect_text_short"),
        ("skill_2_effect_tags", "skill_2_effect_text_short"),
        ("skill_3_effect_tags", "skill_3_effect_text_short"),
        ("defense_skill_effect_tags", DEFENSE_TEXT_FIELD),
    ]
    for tags_field, text_field in skill_pairs:
        text_raw = cell_str(row.get(text_field))
        text_val = text_raw.lower()
        tags_set = parse_tags(cell_str(row.get(tags_field)))
        if not text_val or is_missing_value(text_raw):
            continue
        expected_from_text = collect_expected_tags_union(text_raw)
        expected_from_text = filter_expected_tags_for_unique_mechanic_charge_false_positives(
            text_raw, expected_from_text
        )
        expected_from_text = filter_expected_tags_with_audit_controls(text_raw, expected_from_text)
        emitted_missing_tags: set[str] = set()
        emitted_optional_tags: set[str] = set()
        for tag in sorted(expected_from_text):
            if tag_expectation_satisfied(tag, tags_set):
                continue
            strength = resolve_effective_audit_strength(tag)
            if strength == "context_only":
                continue
            base_sev = severity_missing_expected_tag(tag)
            if strength == "optional":
                if tag in emitted_optional_tags:
                    continue
                cats = _TAXONOMY_STATE.get("category_map") or {}
                ums = _TAXONOMY_STATE.get("unique_mechanic_set") or frozenset()
                cat = cell_str(cats.get(tag, "")).strip().lower()
                if cat == "unique_mechanic" or tag in ums:
                    issue_optional = "optional_unique_mechanic_tag_missing"
                    rec_opt = "consider adding unique mechanic tag after manual review"
                else:
                    issue_optional = "missing_expected_tag"
                    rec_opt = "optional taxonomy expectation — confirm tag after manual review"
                append_issue(
                    issues,
                    **meta,
                    field=tags_field,
                    issue_type=issue_optional,
                    severity="low",
                    current_value=cell_str(row.get(tags_field)),
                    related_text=cell_str(row.get(text_field)),
                    expected_or_missing=tag,
                    recommendation=rec_opt,
                )
                emitted_optional_tags.add(tag)
                continue
            if strength == "recommended":
                sev_rec = downgrade_severity_one(base_sev)
                append_issue(
                    issues,
                    **meta,
                    field=tags_field,
                    issue_type="missing_expected_tag",
                    severity=sev_rec,
                    current_value=cell_str(row.get(tags_field)),
                    related_text=cell_str(row.get(text_field)),
                    expected_or_missing=tag,
                    recommendation="align tags with taxonomy / importer expectations after manual review",
                )
                emitted_missing_tags.add(tag)
                continue
            append_issue(
                issues,
                **meta,
                field=tags_field,
                issue_type="missing_expected_tag",
                severity=base_sev,
                current_value=cell_str(row.get(tags_field)),
                related_text=cell_str(row.get(text_field)),
                expected_or_missing=tag,
                recommendation="align tags with taxonomy / importer expectations after manual review",
            )
            emitted_missing_tags.add(tag)
        tl_nf = text_raw.lower()
        love_hate_like = (
            "love/hate" in tl_nf
            or "love-hate" in tl_nf
            or "love and hate" in tl_nf
            or "love/hate count" in tl_nf
        )
        if (
            love_hate_like
            and not (tags_set & frozenset({"love_hate", "love_hate_count"}))
            and not (emitted_missing_tags & frozenset({"love_hate", "love_hate_count"}))
            and not (emitted_optional_tags & frozenset({"love_hate", "love_hate_count"}))
        ):
            append_issue(
                issues,
                **meta,
                field=tags_field,
                issue_type="optional_unique_mechanic_tag_missing",
                severity="low",
                current_value=cell_str(row.get(tags_field)),
                related_text=cell_str(row.get(text_field)),
                expected_or_missing="love_hate",
                recommendation="consider adding unique mechanic tag after manual review",
            )
        if (
            re.search(r"\bhysteria\b", text_raw, re.I)
            and "hysteria" not in tags_set
            and "hysteria" not in emitted_missing_tags
            and "hysteria" not in emitted_optional_tags
        ):
            append_issue(
                issues,
                **meta,
                field=tags_field,
                issue_type="optional_unique_mechanic_tag_missing",
                severity="low",
                current_value=cell_str(row.get(tags_field)),
                related_text=cell_str(row.get(text_field)),
                expected_or_missing="hysteria",
                recommendation="consider adding unique mechanic tag after manual review",
            )
        if (
            "magical arcana" in tl_nf
            and "magical_arcana" not in tags_set
            and "magical_arcana" not in emitted_missing_tags
            and "magical_arcana" not in emitted_optional_tags
        ):
            append_issue(
                issues,
                **meta,
                field=tags_field,
                issue_type="optional_unique_mechanic_tag_missing",
                severity="low",
                current_value=cell_str(row.get(tags_field)),
                related_text=cell_str(row.get(text_field)),
                expected_or_missing="magical_arcana",
                recommendation="consider adding unique mechanic tag after manual review",
            )
        corpus_lower = build_support_corpus_lower(row, tags_field, text_field, source_note)
        for tag in tags_set:
            astrength = resolve_effective_audit_strength(tag)
            if astrength in ("optional", "context_only"):
                continue
            alias_tags = TAG_WAIVER_ALIAS_GROUP.get(tag, (tag,))
            has_hints = any(TAG_TEXT_HINTS.get(at) for at in alias_tags)
            has_waiver = any(at in TAG_TEXT_WAIVER_REGEX for at in alias_tags)
            if not has_hints and not has_waiver:
                continue
            if tag_has_text_support(tag, corpus_lower):
                continue
            append_issue(
                issues,
                **meta,
                field=tags_field,
                issue_type="tag_without_text_support",
                severity=severity_for_tag_without_text_support(tag),
                current_value=cell_str(row.get(tags_field)),
                related_text=cell_str(row.get(text_field)),
                expected_or_missing=tag,
                recommendation="no automatic fix",
            )

    # --- Passive / support passive documentation (seed rows only; low severity when tags exist) ---
    passive_tags_val = cell_str(row.get("passive_tags"))
    passive_tags_ok = not is_missing_value(passive_tags_val)

    if passive_tags_ok:
        boilerplate_ok = (
            "passive_scope_rule" in note_lower
            or "active_combat_only" in note_lower
            or "support_slot_only" in note_lower
            or "passive" in note_lower
            or "passives" in note_lower
            or "passive_" in note_lower
        )
        if not boilerplate_ok:
            append_issue(
                issues,
                **meta,
                field="source_note",
                issue_type="passive_source_note_weak",
                severity="low",
                current_value=source_note[:800],
                related_text=passive_tags_val,
                expected_or_missing="passive documentation markers in source_note",
                recommendation="improve importer passive parser",
            )

        note_support_ok = (
            "support passive" in note_lower
            or "support_passive" in note_lower
            or "support_slot_only" in note_lower
        )
        passive_blob = passive_tags_val.lower()
        support_hint_in_tags = "support" in passive_blob
        if support_hint_in_tags and not note_support_ok:
            append_issue(
                issues,
                **meta,
                field="source_note",
                issue_type="support_passive_documentation_gap",
                severity="low",
                current_value=source_note[:800],
                related_text=passive_tags_val,
                expected_or_missing="support passive documentation when passive_tags mention support",
                recommendation="review source page manually",
            )

    # --- Seed tags absent from taxonomy union (manual overrides auto) ---
    known_tax_tags = _TAXONOMY_STATE.get("tag_set", set())
    if known_tax_tags:
        tf_check = [
            "skill_1_effect_tags",
            "skill_2_effect_tags",
            "skill_3_effect_tags",
            "defense_skill_effect_tags",
            "passive_tags",
            "status_tags",
        ]
        if "ego_focus" in row.index:
            tf_check.append("ego_focus")
        for tf in tf_check:
            for tok in parse_seed_tags_filtered(cell_str(row.get(tf))):
                if tok not in known_tax_tags:
                    append_issue(
                        issues,
                        **meta,
                        field=tf,
                        issue_type="tag_missing_from_taxonomy",
                        severity="medium",
                        current_value=cell_str(row.get(tf)),
                        related_text="",
                        expected_or_missing=tok,
                        recommendation=(
                            "add tag to effect_tag_taxonomy.csv or effect_tag_taxonomy_auto.csv after review"
                        ),
                    )

    return issues


def build_summary(report_df: pd.DataFrame, identities_df: pd.DataFrame) -> pd.DataFrame:
    rows_out: list[dict[str, Any]] = []

    all_ids = identities_df["id_code"].astype(str).tolist()
    report_by = {gid: g for gid, g in report_df.groupby("id_code")} if len(report_df) else {}

    for id_code in all_ids:
        g = report_by.get(id_code, pd.DataFrame())
        meta_row = identities_df.loc[identities_df["id_code"].astype(str) == id_code].iloc[0]
        display_name = cell_str(meta_row.get("display_name"))
        sinner = cell_str(meta_row.get("sinner"))
        archetype = cell_str(meta_row.get("archetype"))
        verified = parse_bool_verified(meta_row.get("is_verified"))
        source_url = cell_str(meta_row.get("source_url"))

        if len(g) == 0:
            rows_out.append(
                {
                    "id_code": id_code,
                    "display_name": display_name,
                    "sinner": sinner,
                    "archetype": archetype,
                    "is_verified": verified,
                    "total_issues": 0,
                    "high_issues": 0,
                    "medium_issues": 0,
                    "low_issues": 0,
                    "missing_effect_text_count": 0,
                    "missing_effect_tags_count": 0,
                    "missing_expected_tag_count": 0,
                    "passive_coverage_issues": 0,
                    "support_passive_coverage_issues": 0,
                    "source_url_issues": 0,
                    "audit_priority": "ok",
                    "recommended_action": "no_action",
                    "source_url": source_url,
                }
            )
            continue

        sev_counts = g["severity"].value_counts()
        high_issues = int(sev_counts.get("high", 0))
        medium_issues = int(sev_counts.get("medium", 0))
        low_issues = int(sev_counts.get("low", 0))
        total_issues = len(g)

        missing_effect_text_count = int((g["issue_type"] == "missing_effect_text").sum())
        missing_effect_tags_count = int((g["issue_type"] == "missing_effect_tags").sum())
        missing_expected_tag_count = int((g["issue_type"] == "missing_expected_tag").sum())

        passive_types = frozenset({"passive_source_note_weak"})
        passive_coverage_issues = int(g["issue_type"].isin(passive_types).sum())
        support_passive_coverage_issues = int((g["issue_type"] == "support_passive_documentation_gap").sum())
        source_url_issues = int((g["issue_type"] == "source_url_invalid").sum())

        if high_issues > 0:
            audit_priority = "high"
            recommended_action = "manual_review_required"
        elif medium_issues > 0:
            audit_priority = "medium"
            recommended_action = "parser_or_manual_review"
        elif low_issues > 0:
            audit_priority = "low"
            recommended_action = "optional_cleanup"
        else:
            audit_priority = "ok"
            recommended_action = "no_action"

        rows_out.append(
            {
                "id_code": id_code,
                "display_name": display_name,
                "sinner": sinner,
                "archetype": archetype,
                "is_verified": verified,
                "total_issues": total_issues,
                "high_issues": high_issues,
                "medium_issues": medium_issues,
                "low_issues": low_issues,
                "missing_effect_text_count": missing_effect_text_count,
                "missing_effect_tags_count": missing_effect_tags_count,
                "missing_expected_tag_count": missing_expected_tag_count,
                "passive_coverage_issues": passive_coverage_issues,
                "support_passive_coverage_issues": support_passive_coverage_issues,
                "source_url_issues": source_url_issues,
                "audit_priority": audit_priority,
                "recommended_action": recommended_action,
                "source_url": source_url,
            }
        )

    return pd.DataFrame(rows_out)


def print_console_report(report_df: pd.DataFrame, summary_df: pd.DataFrame) -> None:
    verified_ids = {
        "the_ring_pointillist_student_yi_sang",
        "heishou_pack_wu_branch_adept_yi_sang",
        "heishou_pack_mao_branch_adept_faust",
        "the_one_who_grips_faust",
        "the_manager_of_la_manchaland_don_quixote",
    }

    n_id = len(summary_df)
    n_issues = len(report_df)
    print(f"Total identities audited: {n_id}")
    print(f"Total issues: {n_issues}")
    print("\nIssue count by severity:")
    if len(report_df):
        print(report_df["severity"].value_counts().to_string())
    else:
        print("  (none)")

    print("\nTop 20 identities by high_issues then total_issues:")
    top = summary_df.sort_values(
        by=["high_issues", "total_issues"], ascending=[False, False]
    ).head(20)
    print(top[["id_code", "high_issues", "medium_issues", "low_issues", "total_issues"]].to_string(index=False))

    print("\nIssue count by field:")
    if len(report_df):
        print(report_df["field"].value_counts().head(40).to_string())
    else:
        print("  (none)")

    print("\nIssue count by issue_type:")
    if len(report_df):
        print(report_df["issue_type"].value_counts().to_string())
    else:
        print("  (none)")

    print("\nVerified vs unverified issue counts:")
    if len(report_df):
        vf = report_df["is_verified"].map({True: "verified", False: "unverified"})
        print(vf.value_counts().to_string())
    else:
        print("  (none)")

    print("\nIdentities by audit_priority:")
    print(summary_df["audit_priority"].value_counts().to_string())

    print("\n--- Manually verified identities (compact) ---")
    sub = summary_df[summary_df["id_code"].isin(verified_ids)].sort_values("id_code")
    cols = [
        "id_code",
        "total_issues",
        "high_issues",
        "medium_issues",
        "low_issues",
        "audit_priority",
        "recommended_action",
    ]
    print(sub[cols].to_string(index=False))


def main() -> int:
    if not SEED_PATH.is_file():
        print(f"Missing seed file: {SEED_PATH}", file=sys.stderr)
        return 1
    if not TEMPLATE_PATH.is_file():
        print(f"Missing template file: {TEMPLATE_PATH}", file=sys.stderr)
        return 1

    seed_digest_before = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()

    manual_df = pd.read_csv(SEED_PATH, dtype=object, encoding="utf-8")
    template_cols = list(pd.read_csv(TEMPLATE_PATH, nrows=0, encoding="utf-8").columns)
    man_cols = list(manual_df.columns)
    if man_cols != template_cols:
        print("ERROR: identities_seed.csv columns do not match template order/set.", file=sys.stderr)
        print(f"  seed cols ({len(man_cols)}): {man_cols[:8]} ...", file=sys.stderr)
        print(f"  tmpl cols ({len(template_cols)}): {template_cols[:8]} ...", file=sys.stderr)
        return 1

    missing_req = [c for c in REQUIRED_COLUMNS if c not in manual_df.columns]
    if missing_req:
        print(f"ERROR: missing required columns: {missing_req}", file=sys.stderr)
        return 1

    if len(manual_df) != 175:
        print(f"WARNING: expected 175 identities, got {len(manual_df)}", file=sys.stderr)

    tax_df = load_effect_tag_taxonomy()
    bootstrap_taxonomy_audit_state(tax_df)
    print(
        f"MVP 0.6.14.2 taxonomy rows loaded (manual∪auto, manual wins on dup tag): {len(tax_df)}",
        file=sys.stderr,
    )

    all_issues: list[dict[str, Any]] = []
    for _, row in manual_df.iterrows():
        all_issues.extend(audit_row(row))

    report_df = pd.DataFrame(all_issues)
    if len(report_df) == 0:
        report_df = pd.DataFrame(columns=REPORT_COLUMNS)

    summary_df = build_summary(report_df, manual_df)
    if len(summary_df) == 0:
        summary_df = pd.DataFrame(columns=SUMMARY_COLUMNS)

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    report_df.to_csv(REPORT_PATH, index=False, encoding="utf-8")
    summary_df.to_csv(SUMMARY_PATH, index=False, encoding="utf-8")

    print_console_report(report_df, summary_df)
    print(f"\nWrote {REPORT_PATH}")
    print(f"Wrote {SUMMARY_PATH}")

    seed_digest_after = hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()
    print("\n--- Seed integrity (audit does not modify seed) ---")
    print(f"SHA256 identities_seed.csv before audit: {seed_digest_before}")
    print(f"SHA256 identities_seed.csv after audit:  {seed_digest_after}")
    print(f"Seed unchanged: {seed_digest_before == seed_digest_after}")

    print("\n--- MVP 0.6.14.2 taxonomy audit metrics (compare to prior baselines) ---")
    print(f"baseline_audit_issue_rows_mvp_0_6_12_4: {LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_12_4}")
    print(f"baseline_audit_issue_rows_mvp_0_6_14: {LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_14}")
    print(f"baseline_audit_issue_rows_mvp_0_6_14_1: {LEGACY_AUDIT_ISSUE_ROWS_MVP_0_6_14_1}")
    print(f"current_audit_issue_rows: {len(report_df)}")
    if len(report_df):
        print(report_df["severity"].value_counts().rename_axis("severity").to_string())
        print(
            "missing_expected_tag:",
            int((report_df["issue_type"] == "missing_expected_tag").sum()),
        )
        print(
            "optional_unique_mechanic_tag_missing:",
            int((report_df["issue_type"] == "optional_unique_mechanic_tag_missing").sum()),
        )
        print(
            "tag_without_text_support:",
            int((report_df["issue_type"] == "tag_without_text_support").sum()),
        )
        print(
            "missing_effect_tags:",
            int((report_df["issue_type"] == "missing_effect_tags").sum()),
        )
        print(
            "tag_missing_from_taxonomy:",
            int((report_df["issue_type"] == "tag_missing_from_taxonomy").sum()),
        )
    lob = "lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote"
    sub = report_df[report_df["id_code"].astype(str) == lob] if len(report_df) else report_df
    ch = sub[
        (sub["issue_type"] == "missing_expected_tag")
        & (sub["expected_or_missing"].astype(str).isin(["charge", "charge_count"]))
    ]
    print(f"Lobotomy Don Quixote false charge missing_expected_tag rows: {len(ch)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
