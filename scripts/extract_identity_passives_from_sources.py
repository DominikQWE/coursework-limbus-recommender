"""
MVP 0.6.16 — Extract passive / support passive text from identities_seed and wiki sources.

Run from project root:

    python scripts/extract_identity_passives_from_sources.py

Reads (does not modify):
    data/interim/identities_seed.csv
    data/interim/effect_tag_taxonomy.csv
    data/interim/effect_tag_taxonomy_auto.csv

Writes:
    data/interim/identity_passives_extracted.csv
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
TAXONOMY_MANUAL_PATH = PROJECT_ROOT / "data" / "interim" / "effect_tag_taxonomy.csv"
TAXONOMY_AUTO_PATH = PROJECT_ROOT / "data" / "interim" / "effect_tag_taxonomy_auto.csv"
OUT_PATH = PROJECT_ROOT / "data" / "interim" / "identity_passives_extracted.csv"

UNKNOWN_SCOPE = "UNKNOWN_FROM_SOURCE"

OUTPUT_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "archetype",
    "is_verified",
    "source_url",
    "current_passive_tags",
    "combat_passive_names",
    "combat_passive_requirements",
    "combat_passive_effect_text",
    "support_passive_name",
    "support_passive_requirement",
    "support_passive_effect_text",
    "passive_scope_detected",
    "support_scope_detected",
    "extracted_unique_mechanics",
    "extracted_team_synergy_tags",
    "extraction_source",
    "extraction_confidence",
    "extraction_notes",
]

COMBAT_HEADER = frozenset({"combat passives", "combat passive"})
SUPPORT_HEADER = frozenset({"support passives", "support passive"})
EFFECT_LINE_MARKERS = (
    "combat start",
    "turn start",
    "turn end",
    "on hit",
    "on use",
    "clash win",
    "when ",
    "if ",
    "gain ",
    "inflict ",
    "apply ",
    "heal ",
    "at the start",
    "before use",
    "after ",
    "coin ",
    "requires ",
    "owned",
    "resonance",
)

_PASSIVE_KV_RE = re.compile(
    r"(passive_\d+_(?:name|original_name|owned_requirement|requirement|effects|notes)"
    r"|support_passive_(?:name|requirement|effects|notes|owned_requirement))"
    r"\s*:\s*",
    re.I,
)

_UNIQUE_MECHANIC_EXTRA_PHRASES: tuple[tuple[str, str], ...] = (
    ("tianjiu star's blade", "tianjiu_stars_blade"),
    ("tianjiu stars blade", "tianjiu_stars_blade"),
    ("strider[wu]", "strider_wu"),
    ("strider[mao]", "strider_mao"),
    ("shimmering[bloodfiend]", "shimmering_bloodfiend"),
    ("n corp. fanatic", "n_corp_fanatic"),
    ("n corp fanatic", "n_corp_fanatic"),
    ("la manchaland", "la_manchaland"),
    ("heishou bolus contamination", "heishou_bolus_contamination"),
    ("mark of decay", "mark_of_decay"),
    ("commanding cry", "commanding_cry"),
    ("borrowed time", "borrowed_time"),
    ("magical arcana", "magical_arcana"),
    ("love/hate count", "love_hate_count"),
    ("love/hate", "love_hate"),
    ("love and hate", "love_hate"),
)

_TEAM_SYNERGY_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"\bheal\s+\d+\s+all(?:y|ies)\b", re.I), "team_sp_heal"),
    (re.compile(r"\bheal\s+all\s+allies\b", re.I), "team_sp_heal"),
    (re.compile(r"\ball\s+other\s+allies\b", re.I), "team_synergy"),
    (re.compile(r"\b\d+\s+all(?:y|ies)\s+with\b", re.I), "team_synergy"),
    (re.compile(r"\bally\s+with\s+the\b", re.I), "team_synergy"),
    (re.compile(r"\baffected\s+unit\b", re.I), "team_synergy"),
    (re.compile(r"\bw\s+corp\.?\s+allies\b", re.I), "team_synergy"),
    (re.compile(r"\bn\s+corp\.?\s+fanatic\b", re.I), "n_corp_fanatic"),
    (re.compile(r"\bfanatic\s+support\b", re.I), "fanatic_support"),
    (re.compile(r"\bleast\s+sp\b", re.I), "least_sp_ally_support"),
)

_IMPORTER: Any = None
_AUDIT_EFFECTS: Any = None


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load module from {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def get_importer() -> Any:
    global _IMPORTER
    if _IMPORTER is None:
        _IMPORTER = _load_module("_lc_passive_importer", PROJECT_ROOT / "scripts" / "import_identities_from_web.py")
    return _IMPORTER


def get_audit_effects() -> Any:
    global _AUDIT_EFFECTS
    if _AUDIT_EFFECTS is None:
        _AUDIT_EFFECTS = _load_module("_lc_passive_audit", PROJECT_ROOT / "scripts" / "audit_identity_effects.py")
    return _AUDIT_EFFECTS


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def load_taxonomy() -> pd.DataFrame:
    return get_audit_effects().load_effect_tag_taxonomy()


def parse_note_kv_segments(source_note: str) -> dict[str, str]:
    """Parse ``key: value`` segments from pipe-delimited ``source_note``."""
    out: dict[str, str] = {}
    if not source_note:
        return out
    for chunk in re.split(r"\s*\|\s*", source_note):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = _PASSIVE_KV_RE.search(chunk)
        if not m:
            continue
        key = m.group(1).lower()
        val = chunk[m.end() :].strip()
        if val:
            out[key] = val
    return out


def collect_structured_passives(source_note: str) -> dict[str, Any]:
    kv = parse_note_kv_segments(source_note)
    combat_names: list[str] = []
    combat_reqs: list[str] = []
    combat_effects: list[str] = []
    combat_scopes: list[str] = []

    for key, val in kv.items():
        m = re.match(r"passive_(\d+)_(name|original_name)$", key)
        if m:
            combat_names.append(val)
            continue
        m = re.match(r"passive_(\d+)_(owned_requirement|requirement)$", key)
        if m:
            combat_reqs.append(val)
            continue
        m = re.match(r"passive_(\d+)_(effects|notes)$", key)
        if m:
            combat_effects.append(val)
            continue
        if re.match(r"passive_\d+_scope$", key):
            combat_scopes.append(val.lower())

    support_name = kv.get("support_passive_name", "")
    support_req = kv.get("support_passive_requirement", "") or kv.get(
        "support_passive_owned_requirement", ""
    )
    support_effects = kv.get("support_passive_effects", "") or kv.get("support_passive_notes", "")
    support_scope = kv.get("support_passive_scope", "").lower()

    # Block-style segments: "| Passive 1 | passive_1_name: Foo | passive_1_effects: ..."
    for block in re.split(r"\|\s*Passive\s+\d+\s*\|", source_note, flags=re.I):
        sub_kv = parse_note_kv_segments(block)
        for key, val in sub_kv.items():
            if key.endswith("_name") or key.endswith("_original_name"):
                if "passive_" in key and val not in combat_names:
                    combat_names.append(val)
            elif "owned_requirement" in key or key.endswith("_requirement"):
                if "passive_" in key and val not in combat_reqs:
                    combat_reqs.append(val)
            elif key.endswith("_effects") or key.endswith("_notes"):
                if "passive_" in key and val not in combat_effects:
                    combat_effects.append(val)

    if re.search(r"passive_1_scope:\s*active_combat_only", source_note, re.I):
        combat_scopes.append("active_combat_only")
    if re.search(r"support_passive_scope:\s*support_slot_only", source_note, re.I):
        support_scope = support_scope or "support_slot_only"

    return {
        "combat_names": combat_names,
        "combat_reqs": combat_reqs,
        "combat_effects": combat_effects,
        "combat_scopes": combat_scopes,
        "support_name": support_name,
        "support_req": support_req,
        "support_effects": support_effects,
        "support_scope": support_scope,
    }


def _line_index(lines: list[str], headers: frozenset[str]) -> int | None:
    for i, ln in enumerate(lines):
        if ln.strip().lower() in headers:
            return i
    return None


def slice_wiki_passive_sections(lines: list[str]) -> tuple[str, str]:
    """Return (combat_blob, support_blob) from wiki plain-text lines."""
    combat_i = _line_index(lines, COMBAT_HEADER)
    support_i = _line_index(lines, SUPPORT_HEADER)
    uptie_i = _line_index(lines, frozenset({"uptie"}))

    if combat_i is not None:
        end = support_i if support_i is not None else (uptie_i if uptie_i is not None else len(lines))
        combat = "\n".join(lines[combat_i + 1 : end]).strip()
    else:
        combat = ""

    if support_i is not None:
        end = uptie_i if uptie_i is not None and uptie_i > support_i else len(lines)
        support = "\n".join(lines[support_i + 1 : end]).strip()
    else:
        support = ""
    return combat, support


def _looks_like_effect_line(line: str) -> bool:
    ll = line.lower()
    return any(m in ll for m in EFFECT_LINE_MARKERS)


def parse_wiki_passive_names(combat_blob: str) -> list[str]:
    """Heuristic passive titles from wiki combat passive plain text."""
    names: list[str] = []
    if not combat_blob:
        return names
    for raw in combat_blob.splitlines():
        line = raw.strip()
        if not line or _looks_like_effect_line(line):
            continue
        if len(line) > 72:
            continue
        if re.match(r"^\d+\s", line):
            continue
        if re.fullmatch(r"(?:Lust|Gluttony|Wrath|Sloth|Envy|Pride|Gloom)\s*(?:owned|Resonance)?", line, re.I):
            continue
        if line.lower() in ("combat passive", "combat passives"):
            continue
        if any(ch in line for ch in ("[", "]", "(", ")")) and len(line) > 40:
            continue
        names.append(line)
        if len(names) >= 6:
            break
    return names


def fetch_wiki_lines(url: str, cache: dict[str, tuple[str, str]]) -> tuple[str, str, str]:
    """
    Returns (combat_blob, support_blob, error_or_empty).
    Uses per-URL cache.
    """
    if url in cache:
        combat, support = cache[url]
        return combat, support, ""

    imp = get_importer()
    status, html, err = imp.fetch_html_with_retry(url)
    if err or not html or status != 200:
        cache[url] = ("", "")
        return "", "", err or f"HTTP {status}"

    soup = BeautifulSoup(html, "html.parser")
    root = soup.find(id="mw-content-text")
    if root is None:
        cache[url] = ("", "")
        return "", "", "missing_mw-content-text"

    lines = [ln.strip() for ln in root.get_text("\n", strip=True).splitlines()]
    combat, support = slice_wiki_passive_sections(lines)
    cache[url] = (combat, support)
    return combat, support, ""


def join_multi(values: list[str], sep: str = ";") -> str:
    out: list[str] = []
    seen: set[str] = set()
    for v in values:
        t = cell_str(v)
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t)
    return sep.join(out)


def detect_scopes(
    combat_present: bool,
    support_present: bool,
    structured: dict[str, Any],
    source_note: str,
) -> tuple[str, str]:
    note_l = source_note.lower()
    combat_scope = UNKNOWN_SCOPE
    support_scope = UNKNOWN_SCOPE

    scopes = [s.lower() for s in structured.get("combat_scopes", []) if s]
    if "active_combat_only" in scopes or "passive_1_scope: active_combat_only" in note_l:
        combat_scope = "active_combat_only"
    elif combat_present and ("active_combat_only" in note_l or "passive_scope" in note_l):
        combat_scope = "active_combat_only"
    elif combat_present:
        combat_scope = "active_combat_only"

    sup_s = cell_str(structured.get("support_scope", "")).lower()
    if sup_s == "support_slot_only" or "support_passive_scope: support_slot_only" in note_l:
        support_scope = "support_slot_only"
    elif support_present and ("support_slot_only" in note_l or "support passive" in note_l):
        support_scope = "support_slot_only"
    elif support_present:
        support_scope = "support_slot_only"

    if not combat_present:
        combat_scope = UNKNOWN_SCOPE
    if not support_present:
        support_scope = UNKNOWN_SCOPE
    return combat_scope, support_scope


def detect_unique_mechanics(text: str, taxonomy_df: pd.DataFrame) -> list[str]:
    audit = get_audit_effects()
    audit.bootstrap_taxonomy_audit_state(taxonomy_df)
    tags = audit.collect_expected_tags_from_text(text or "")
    tags = audit.filter_expected_tags_for_unique_mechanic_charge_false_positives(text or "", tags)

    found: set[str] = set(t.lower() for t in tags)
    tl = (text or "").lower()
    ums = audit.build_unique_mechanic_set(taxonomy_df)
    for phrase, tag in _UNIQUE_MECHANIC_EXTRA_PHRASES:
        if phrase in tl:
            found.add(tag)
    found &= ums | {t for _, t in _UNIQUE_MECHANIC_EXTRA_PHRASES}
    # Keep explicitly listed mechanics even if taxonomy flag missing
    for phrase, tag in _UNIQUE_MECHANIC_EXTRA_PHRASES:
        if phrase in tl:
            found.add(tag)
    return sorted(found, key=str.casefold)


def detect_team_synergy_tags(text: str, taxonomy_df: pd.DataFrame) -> list[str]:
    tl = text or ""
    tags: set[str] = set()
    for rx, tag in _TEAM_SYNERGY_PATTERNS:
        if rx.search(tl):
            tags.add(tag)
    if not tags:
        return []
    # Add taxonomy tags that look like support/ally mechanics and appear in text
    for _, row in taxonomy_df.iterrows():
        tag = cell_str(row.get("tag")).lower()
        if not tag:
            continue
        if "support" not in tag and tag not in {"team_sp_heal", "team_synergy", "n_corp_fanatic"}:
            continue
        dn = cell_str(row.get("display_name"))
        phrases = [tag.replace("_", " "), dn] if dn else [tag.replace("_", " ")]
        for al in cell_str(row.get("aliases")).split(";"):
            if al.strip():
                phrases.append(al.strip())
        for ph in phrases:
            if ph and len(ph) >= 4 and ph.lower() in tl.lower():
                tags.add(tag)
                break
    return sorted(tags, key=str.casefold)


def passive_text_present(structured: dict[str, Any]) -> bool:
    return bool(
        structured.get("combat_names")
        or structured.get("combat_effects")
        or structured.get("support_name")
        or structured.get("support_effects")
    )


def extract_row(row: pd.Series, taxonomy_df: pd.DataFrame, wiki_cache: dict[str, tuple[str, str]]) -> dict[str, str]:
    source_note = cell_str(row.get("source_note"))
    source_url = cell_str(row.get("source_url"))
    structured = collect_structured_passives(source_note)

    combat_names = list(structured["combat_names"])
    combat_reqs = list(structured["combat_reqs"])
    combat_effects = list(structured["combat_effects"])
    support_name = structured["support_name"]
    support_req = structured["support_req"]
    support_effects = structured["support_effects"]

    sources: list[str] = []
    notes: list[str] = []
    confidence = "low"

    if passive_text_present(structured):
        sources.append("source_note")
        confidence = "high"

    wiki_combat = ""
    wiki_support = ""
    wiki_err = ""
    if source_url.lower().startswith("http") and "wiki.gg" in source_url.lower():
        wiki_combat, wiki_support, wiki_err = fetch_wiki_lines(source_url, wiki_cache)
        if wiki_combat or wiki_support:
            if "wiki.gg" not in sources:
                sources.append("wiki.gg")
            if not passive_text_present(structured):
                confidence = "medium" if (wiki_combat or wiki_support) else confidence
            else:
                confidence = "high"
            if not combat_names and wiki_combat:
                combat_names = parse_wiki_passive_names(wiki_combat)
            if not combat_effects and wiki_combat:
                combat_effects = [wiki_combat]
            if not support_name and wiki_support:
                sp_lines = [ln.strip() for ln in wiki_support.splitlines() if ln.strip()]
                if sp_lines and not _looks_like_effect_line(sp_lines[0]):
                    support_name = sp_lines[0]
                if not support_effects:
                    support_effects = wiki_support
        if wiki_err:
            notes.append(f"wiki_fetch:{wiki_err}")

    if not sources and source_note:
        sources.append("source_note")
        notes.append("no_structured_passive_fields")

    combat_present = bool(combat_names or combat_effects)
    support_present = bool(support_name or support_effects)
    combat_scope, support_scope = detect_scopes(
        combat_present, support_present, structured, source_note
    )

    combined_text = "\n".join(
        x
        for x in [
            "\n".join(combat_effects),
            support_effects,
            wiki_combat,
            wiki_support,
        ]
        if x
    )
    unique_mech = detect_unique_mechanics(combined_text, taxonomy_df)
    team_tags = detect_team_synergy_tags(
        (support_effects or "") + "\n" + (wiki_support or ""), taxonomy_df
    )

    if not combined_text.strip():
        confidence = "low"
    elif "love/hate" in combined_text.lower() or "hysteria" in combined_text.lower():
        if confidence == "high":
            confidence = "medium"

    return {
        "id_code": cell_str(row.get("id_code")),
        "display_name": cell_str(row.get("display_name")),
        "sinner": cell_str(row.get("sinner")),
        "archetype": cell_str(row.get("archetype")),
        "is_verified": cell_str(row.get("is_verified")),
        "source_url": source_url,
        "current_passive_tags": cell_str(row.get("passive_tags")),
        "combat_passive_names": join_multi(combat_names),
        "combat_passive_requirements": join_multi(combat_reqs),
        "combat_passive_effect_text": join_multi(combat_effects, sep=" || "),
        "support_passive_name": support_name,
        "support_passive_requirement": support_req,
        "support_passive_effect_text": support_effects,
        "passive_scope_detected": combat_scope,
        "support_scope_detected": support_scope,
        "extracted_unique_mechanics": ";".join(unique_mech),
        "extracted_team_synergy_tags": ";".join(team_tags),
        "extraction_source": "+".join(sources) if sources else "none",
        "extraction_confidence": confidence,
        "extraction_notes": "; ".join(notes),
    }


def seed_sha256() -> str:
    return hashlib.sha256(SEED_PATH.read_bytes()).hexdigest()


def verified_distribution(df: pd.DataFrame) -> dict[str, int]:
    return {str(k): int(v) for k, v in df["is_verified"].value_counts().items()}


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    if not SEED_PATH.is_file():
        print(f"Відсутній файл: {SEED_PATH}", file=sys.stderr)
        return 1

    sha_before = seed_sha256()
    seed_df = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    verified_before = verified_distribution(seed_df)

    if len(seed_df) != 175:
        print(f"ПОПЕРЕДЖЕННЯ: очікувалось 175 рядків, отримано {len(seed_df)}", file=sys.stderr)

    taxonomy_df = load_taxonomy()
    wiki_cache: dict[str, tuple[str, str]] = {}
    rows: list[dict[str, str]] = []
    failures = 0
    for _, row in seed_df.iterrows():
        try:
            rows.append(extract_row(row, taxonomy_df, wiki_cache))
        except Exception as exc:
            failures += 1
            rows.append(
                {
                    "id_code": cell_str(row.get("id_code")),
                    "display_name": cell_str(row.get("display_name")),
                    "sinner": cell_str(row.get("sinner")),
                    "archetype": cell_str(row.get("archetype")),
                    "is_verified": cell_str(row.get("is_verified")),
                    "source_url": cell_str(row.get("source_url")),
                    "current_passive_tags": cell_str(row.get("passive_tags")),
                    "combat_passive_names": "",
                    "combat_passive_requirements": "",
                    "combat_passive_effect_text": "",
                    "support_passive_name": "",
                    "support_passive_requirement": "",
                    "support_passive_effect_text": "",
                    "passive_scope_detected": UNKNOWN_SCOPE,
                    "support_scope_detected": UNKNOWN_SCOPE,
                    "extracted_unique_mechanics": "",
                    "extracted_team_synergy_tags": "",
                    "extraction_source": "error",
                    "extraction_confidence": "low",
                    "extraction_notes": f"extract_exception:{exc}",
                }
            )

    out_df = pd.DataFrame(rows, columns=OUTPUT_COLUMNS)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(OUT_PATH, index=False, encoding="utf-8")

    sha_after = seed_sha256()
    verified_after = verified_distribution(seed_df)

    combat_nonempty = out_df["combat_passive_effect_text"].astype(str).str.strip() != ""
    support_nonempty = out_df["support_passive_effect_text"].astype(str).str.strip() != ""
    extracted_text = int((combat_nonempty | support_nonempty).sum())
    support_extracted = int((out_df["support_passive_effect_text"].astype(str).str.strip() != "").sum())
    unknown_passive = int(
        seed_df["passive_tags"].str.upper().eq("UNKNOWN_FROM_SOURCE").sum()
    )

    print("=== MVP 0.6.16 — витяг пасивів ===")
    print(f"Створено/оновлено: {OUT_PATH}")
    print(f"SHA256 identities_seed.csv (до):  {sha_before}")
    print(f"SHA256 identities_seed.csv (після): {sha_after}")
    print(f"Seed без змін: {'так' if sha_before == sha_after else 'НІ — ПОМИЛКА'}")
    print(f"Рядків seed: {len(seed_df)}; is_verified: {verified_before} → {verified_after}")
    print(f"passive_tags UNKNOWN_FROM_SOURCE: {unknown_passive}")
    print(f"Ідентичностей з витягнутим текстом пасива: {extracted_text}")
    print(f"Ідентичностей з support passive: {support_extracted}")
    if failures:
        print(f"Помилок обробки окремих id_code: {failures}")
    return 0 if sha_before == sha_after and verified_before == verified_after else 1


if __name__ == "__main__":
    raise SystemExit(main())
