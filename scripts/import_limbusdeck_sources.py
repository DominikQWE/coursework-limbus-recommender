"""
Import public LimbusDeck fan-resource listings for source-based weak supervision.

Run from project root:
    python scripts/import_limbusdeck_sources.py

Does NOT modify identities_seed.csv.
Does NOT copy site design, page text dumps, or images.
"""

from __future__ import annotations

import csv
import json
import logging
import random
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXTERNAL_DIR = PROJECT_ROOT / "data" / "external" / "limbusdeck"
INTERIM = PROJECT_ROOT / "data" / "interim"

RAW_COMPS = EXTERNAL_DIR / "limbusdeck_recommended_comps_raw.csv"
RAW_IDENTITIES = EXTERNAL_DIR / "limbusdeck_identities_raw.csv"
RAW_EGO = EXTERNAL_DIR / "limbusdeck_ego_raw.csv"
RAW_SOURCES = EXTERNAL_DIR / "limbusdeck_sources.csv"

NORM_TEAMS = INTERIM / "source_based_recommended_teams.csv"
NORM_ID_REF = INTERIM / "source_based_identity_external_reference.csv"
NORM_EGO_REF = INTERIM / "source_based_ego_external_reference.csv"
TEAM_SOURCES = INTERIM / "source_based_team_sources.csv"

WARN_LOG = EXTERNAL_DIR / "import_warnings.log"

BASE = "https://limbusdeck.com"
SOURCE_NAME = "LimbusDeck"
SOURCE_TYPE_FAN = "fan_resource_external"

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}

URL_INDEX_PARTIES = f"{BASE}/en/recommended-parties"
URL_INDEX_IDENTITIES = f"{BASE}/en/database/identities"
URL_INDEX_EGOS = f"{BASE}/en/database/egos"

PROFILE_KEYWORDS = (
    "bleed",
    "burn",
    "charge",
    "poise",
    "rupture",
    "sinking",
    "tremor",
)

SLEEP_MIN = 0.8
SLEEP_MAX = 1.6


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def setup_logging() -> None:
    EXTERNAL_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.FileHandler(WARN_LOG, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def sleep_rate_limit() -> None:
    time.sleep(random.uniform(SLEEP_MIN, SLEEP_MAX))


def fetch_html(url: str) -> tuple[int, str | None, str | None]:
    sleep_rate_limit()
    try:
        r = requests.get(url, headers=HTTP_HEADERS, timeout=40)
        if r.status_code == 200:
            return 200, r.text, None
        return r.status_code, None, f"HTTP {r.status_code}"
    except requests.RequestException as exc:
        return -1, None, str(exc)


def slug_from_href(href: str, prefix: str) -> str:
    m = re.search(rf"{re.escape(prefix)}/([a-z0-9%-]+)", href, flags=re.I)
    return m.group(1).lower() if m else ""


def parse_star_count(text: str) -> int:
    return text.count("★")


def infer_profile(keywords: str, title: str) -> str:
    for part in keywords.split(";"):
        p = part.strip().lower()
        if p in PROFILE_KEYWORDS:
            return p
    low = f"{keywords} {title}".lower()
    hits = [k for k in PROFILE_KEYWORDS if k in low]
    if not hits:
        return "mixed"
    return hits[0]


def parse_keywords_blob(blob: str) -> str:
    """Split concatenated keywords like BleedCharge -> bleed;charge."""
    if not blob:
        return ""
    parts: list[str] = []
    rest = blob.strip()
    while rest:
        matched = False
        for kw in sorted(PROFILE_KEYWORDS, key=len, reverse=True):
            if rest.lower().startswith(kw):
                parts.append(kw)
                rest = rest[len(kw) :]
                matched = True
                break
        if not matched:
            parts.append(rest.lower())
            break
    return ";".join(dict.fromkeys(parts))


def parse_identities_index(html: str, collected_at: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/en/database/identities/" not in href:
            continue
        slug = slug_from_href(href, "/en/database/identities")
        if not slug or slug in seen:
            continue
        lines = [ln.strip() for ln in a.get_text("\n", strip=True).splitlines() if ln.strip()]
        if not lines:
            continue
        seen.add(slug)
        rarity = ""
        if lines[0].startswith("★"):
            m_r = re.match(r"^(★+)(.*)$", lines[0])
            if m_r:
                rarity = str(len(m_r.group(1)))
                rest = m_r.group(2).strip()
                if rest:
                    lines = [rest] + lines[1:]
                else:
                    lines = lines[1:]
        sinner = lines[0] if lines else ""
        sinner = sinner.replace("Ryōshū", "Ryoshu")
        display = lines[1] if len(lines) > 1 else slug.replace("-", " ").title()
        keywords = parse_keywords_blob(lines[2]) if len(lines) > 2 else ""
        rows.append(
            {
                "external_slug": slug,
                "display_name": display,
                "sinner": sinner,
                "rarity_stars": rarity,
                "keyword_tags": keywords,
                "community_rating_score": "",
                "source_name": SOURCE_NAME,
                "source_type": SOURCE_TYPE_FAN,
                "collected_at": collected_at,
                "source_page": "identities_index",
            }
        )
    return rows


def parse_egos_index(html: str, collected_at: str) -> list[dict[str, str]]:
    soup = BeautifulSoup(html, "html.parser")
    rows: list[dict[str, str]] = []
    seen: set[str] = set()
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if "/en/database/egos/" not in href:
            continue
        slug = slug_from_href(href, "/en/database/egos")
        if not slug or slug in seen:
            continue
        lines = [ln.strip() for ln in a.get_text("\n", strip=True).splitlines() if ln.strip()]
        if not lines:
            continue
        seen.add(slug)
        grade = ""
        if re.match(r"^(ZAYIN|TETH|HE|WAW|ALEPH)$", lines[0], flags=re.I):
            grade = lines[0].upper()
            lines = lines[1:]
        sinner = lines[0].replace("Ryōshū", "Ryoshu") if lines else ""
        display = lines[1] if len(lines) > 1 else slug.replace("-", " ").title()
        sin_affinity = lines[2] if len(lines) > 2 else ""
        rows.append(
            {
                "external_slug": slug,
                "display_name": display,
                "sinner": sinner,
                "grade": grade,
                "sin_affinity": sin_affinity,
                "source_name": SOURCE_NAME,
                "source_type": SOURCE_TYPE_FAN,
                "collected_at": collected_at,
                "source_page": "egos_index",
            }
        )
    return rows


def parse_parties_index(html: str) -> list[dict[str, str]]:
    """Parse recommended parties listing cards."""
    cards: list[dict[str, str]] = []
    pattern = re.compile(
        r"\[([\s\S]*?)\]\((https://limbusdeck\.com/en/recommended-parties/[a-z0-9-]+)\)",
        flags=re.I,
    )
    for block, url in pattern.findall(html):
        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        if not lines:
            continue
        keywords_line = lines[0] if lines else ""
        title = ""
        sinners: list[str] = []
        has_bench = False
        for ln in lines[1:]:
            if ln.startswith("###"):
                title = ln.lstrip("#").strip()
            elif ln in {"+1", "+2", "+3", "Advanced"}:
                has_bench = ln.startswith("+")
            elif re.match(r"^[A-Za-z]", ln) and len(ln.split()) <= 3:
                sinners.append(ln.replace("Ryōshū", "Ryoshu"))
        slug = url.rstrip("/").split("/")[-1]
        if not title:
            title = slug.replace("-", " ").title()
        cards.append(
            {
                "party_slug": slug,
                "build_name": title,
                "keyword_tags": parse_keywords_blob(keywords_line),
                "listing_sinners": ";".join(sinners),
                "has_bench_marker": "yes" if has_bench else "no",
                "source_url": url,
            }
        )

    if cards:
        return cards

    soup = BeautifulSoup(html, "html.parser")
    known_sinners = (
        "Yi Sang",
        "Don Quixote",
        "Ryoshu",
        "Ryōshū",
        "Meursault",
        "Hong Lu",
        "Heathcliff",
        "Ishmael",
        "Rodion",
        "Sinclair",
        "Outis",
        "Gregor",
        "Faust",
    )
    for a in soup.find_all("a", href=True):
        href = a.get("href", "")
        if "/en/recommended-parties/" not in href or href.rstrip("/").endswith("recommended-parties"):
            continue
        slug = slug_from_href(href, "/en/recommended-parties")
        if not slug:
            continue
        lines = [ln.strip() for ln in a.get_text("\n", strip=True).splitlines() if ln.strip()]
        keywords_line = lines[0] if lines else ""
        sinners: list[str] = []
        has_bench = False
        title_candidates: list[str] = []
        for ln in lines[1:]:
            if ln in {"+1", "+2", "+3", "Advanced"}:
                has_bench = ln.startswith("+")
            elif any(ln.endswith(s) for s in known_sinners):
                sinners.append(ln.replace("Ryōshū", "Ryoshu"))
            elif len(ln) > 12 and not all(
                part in PROFILE_KEYWORDS for part in parse_keywords_blob(ln).split(";") if part
            ):
                title_candidates.append(ln)
        title = max(title_candidates, key=len) if title_candidates else slug.replace("-", " ").title()
        cards.append(
            {
                "party_slug": slug,
                "build_name": title,
                "keyword_tags": parse_keywords_blob(keywords_line),
                "listing_sinners": ";".join(sinners),
                "has_bench_marker": "yes" if has_bench else "no",
                "source_url": urljoin(BASE, href),
            }
        )
    dedup: dict[str, dict[str, str]] = {c["party_slug"]: c for c in cards}
    return list(dedup.values())


def fetch_party_identity_slugs(url: str) -> tuple[list[str], str | None]:
    status, html, err = fetch_html(url)
    if status != 200 or not html:
        return [], err or f"status={status}"
    if "Performing security verification" in html or "cf-browser-verification" in html.lower():
        return [], "cloudflare_challenge"
    slugs: list[str] = []
    seen: set[str] = set()
    for m in re.finditer(r"/en/database/identities/([a-z0-9%-]+)", html, flags=re.I):
        slug = m.group(1).lower()
        if slug in seen:
            continue
        seen.add(slug)
        slugs.append(slug)
    return slugs, None


def enrich_identity_ratings(
    rows: list[dict[str, str]], slug_to_rating: dict[str, float]
) -> None:
    for row in rows:
        slug = row.get("external_slug", "")
        if slug in slug_to_rating:
            row["community_rating_score"] = str(slug_to_rating[slug])


def fetch_identity_community_rating(slug: str) -> float | None:
    url = f"{BASE}/en/database/identities/{slug}"
    status, html, err = fetch_html(url)
    if status != 200 or not html:
        logging.warning("identity detail %s: %s", slug, err)
        return None
    for pattern in (
        r'"communityRating"\s*:\s*(\d+(?:\.\d+)?)',
        r'"rating"\s*:\s*(\d+(?:\.\d+)?)',
        r'"tierRating"\s*:\s*(\d+(?:\.\d+)?)',
        r"Rating:\s*([★]+)",
    ):
        m = re.search(pattern, html)
        if not m:
            continue
        val = m.group(1)
        if val.startswith("★"):
            return float(len(val))
        try:
            score = float(val)
            if 1 <= score <= 5:
                return score
        except ValueError:
            continue
    return None


def slug_to_display_name(slug: str, catalog: dict[str, dict[str, str]]) -> str:
    if slug in catalog:
        return catalog[slug].get("display_name", slug)
    return slug.replace("-", " ").title()


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for row in rows:
            w.writerow({k: row.get(k, "") for k in fieldnames})


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    setup_logging()
    collected_at = utc_now()
    source_rows: list[dict[str, str]] = []

    def add_source(name: str, url: str, stype: str, notes: str = "") -> None:
        source_rows.append(
            {
                "source_name": name,
                "source_url": url,
                "source_type": stype,
                "collected_at": collected_at,
                "notes": notes,
            }
        )

    add_source(
        SOURCE_NAME,
        f"{BASE}/",
        SOURCE_TYPE_FAN,
        "Fan-resource team builder; weak supervision / expert prior only — not official ground truth.",
    )
    add_source(SOURCE_NAME, URL_INDEX_PARTIES, "recommended_comps_index", "Public recommended party listings.")
    add_source(SOURCE_NAME, URL_INDEX_IDENTITIES, "identities_database_index", "Public identity catalog listing.")
    add_source(SOURCE_NAME, URL_INDEX_EGOS, "ego_database_index", "Public E.G.O catalog listing.")

    warnings: list[str] = []

    # Identities index
    st, id_html, id_err = fetch_html(URL_INDEX_IDENTITIES)
    identity_rows: list[dict[str, str]] = []
    if st == 200 and id_html:
        identity_rows = parse_identities_index(id_html, collected_at)
        logging.info("Identities index: %s entries", len(identity_rows))
    else:
        warnings.append(f"identities_index_failed: {id_err}")
        logging.warning("Identities index failed: %s", id_err)

    # E.G.O index
    st, ego_html, ego_err = fetch_html(URL_INDEX_EGOS)
    ego_rows: list[dict[str, str]] = []
    if st == 200 and ego_html:
        ego_rows = parse_egos_index(ego_html, collected_at)
        logging.info("E.G.O index: %s entries", len(ego_rows))
    else:
        warnings.append(f"egos_index_failed: {ego_err}")
        logging.warning("E.G.O index failed: %s", ego_err)

    # Recommended parties index
    st, party_html, party_err = fetch_html(URL_INDEX_PARTIES)
    party_cards: list[dict[str, str]] = []
    if st == 200 and party_html:
        party_cards = parse_parties_index(party_html)
        logging.info("Recommended parties index: %s comps", len(party_cards))
    else:
        warnings.append(f"parties_index_failed: {party_err}")
        logging.warning("Parties index failed: %s", party_err)

    id_catalog = {r["external_slug"]: r for r in identity_rows}

    party_slug_cache: dict[str, tuple[list[str], str | None]] = {}
    slug_to_rating: dict[str, float] = {}
    rating_cap = 8
    rated = 0
    for card in party_cards:
        url = card["source_url"]
        slugs, perr = fetch_party_identity_slugs(url)
        party_slug_cache[card["party_slug"]] = (slugs, perr)
        if perr:
            warnings.append(f"party_detail_{card['party_slug']}: {perr}")
        for slug in slugs[:7]:
            if slug in slug_to_rating or rated >= rating_cap:
                continue
            val = fetch_identity_community_rating(slug)
            if val is not None:
                slug_to_rating[slug] = val
                rated += 1
    enrich_identity_ratings(identity_rows, slug_to_rating)

    # Build raw + normalized comps
    raw_comp_rows: list[dict[str, str]] = []
    norm_team_rows: list[dict[str, str]] = []
    team_source_rows: list[dict[str, str]] = []

    for card in party_cards:
        team_id = f"ld_comp_{card['party_slug']}"
        url = card["source_url"]
        add_source(
            f"{SOURCE_NAME}:{card['party_slug']}",
            url,
            "recommended_comp_detail",
            card["build_name"],
        )

        slugs, perr = party_slug_cache.get(card["party_slug"], ([], "missing_cache"))
        if perr:
            warnings.append(f"party_slugs_{card['party_slug']}: {perr}")

        members = [slug_to_display_name(s, id_catalog) for s in slugs[:7]]
        while len(members) < 7:
            members.append("")

        profile = infer_profile(card.get("keyword_tags", ""), card.get("build_name", ""))
        tier_scores: list[float] = []
        for slug in slugs[:6]:
            if slug in slug_to_rating:
                tier_scores.append(slug_to_rating[slug])
            elif slug in id_catalog and id_catalog[slug].get("rarity_stars"):
                try:
                    # Weak proxy: gacha rarity stars -> 1–5 scale (not community ground truth)
                    tier_scores.append(float(id_catalog[slug]["rarity_stars"]) + 1.5)
                except ValueError:
                    pass
        agg_tier = ""
        if tier_scores:
            agg_tier = str(round(sum(tier_scores) / len(tier_scores), 2))

        raw_comp_rows.append(
            {
                "party_slug": card["party_slug"],
                "build_name": card["build_name"],
                "keyword_tags": card.get("keyword_tags", ""),
                "listing_sinners": card.get("listing_sinners", ""),
                "identity_slugs": ";".join(slugs[:7]),
                "fetch_warning": perr or "",
                "source_url": url,
                "collected_at": collected_at,
            }
        )

        norm_team_rows.append(
            {
                "team_id": team_id,
                "profile": profile,
                "build_name": card["build_name"],
                "source_name": SOURCE_NAME,
                "source_type": SOURCE_TYPE_FAN,
                "member_1_full_identity": members[0],
                "member_2_full_identity": members[1],
                "member_3_full_identity": members[2],
                "member_4_full_identity": members[3],
                "member_5_full_identity": members[4],
                "member_6_optional": members[5],
                "member_7_bench": members[6],
                "synergy_notes": card.get("keyword_tags", ""),
                "source_confidence": "medium" if slugs else "low",
                "aggregated_external_tier_score": agg_tier,
                "expert_rating_1_5": "",
                "expert_is_relevant": "",
                "expert_comment": "",
                "keep_for_ml": "yes",
            }
        )
        team_source_rows.append(
            {
                "team_id": team_id,
                "source_name": SOURCE_NAME,
                "source_url": url,
                "collected_at": collected_at,
            }
        )

    # Raw exports
    write_csv(
        RAW_IDENTITIES,
        [
            "external_slug",
            "display_name",
            "sinner",
            "rarity_stars",
            "keyword_tags",
            "community_rating_score",
            "source_name",
            "source_type",
            "collected_at",
            "source_page",
        ],
        identity_rows,
    )
    write_csv(
        RAW_EGO,
        [
            "external_slug",
            "display_name",
            "sinner",
            "grade",
            "sin_affinity",
            "source_name",
            "source_type",
            "collected_at",
            "source_page",
        ],
        ego_rows,
    )
    write_csv(
        RAW_COMPS,
        [
            "party_slug",
            "build_name",
            "keyword_tags",
            "listing_sinners",
            "identity_slugs",
            "fetch_warning",
            "source_url",
            "collected_at",
        ],
        raw_comp_rows,
    )
    write_csv(
        RAW_SOURCES,
        ["source_name", "source_url", "source_type", "collected_at", "notes"],
        source_rows,
    )

    write_csv(
        NORM_ID_REF,
        [
            "external_slug",
            "display_name",
            "sinner",
            "rarity_stars",
            "keyword_tags",
            "community_rating_score",
            "source_name",
            "source_type",
            "collected_at",
        ],
        [
            {
                "external_slug": r["external_slug"],
                "display_name": r["display_name"],
                "sinner": r["sinner"],
                "rarity_stars": r["rarity_stars"],
                "keyword_tags": r["keyword_tags"],
                "community_rating_score": r.get("community_rating_score", ""),
                "source_name": r["source_name"],
                "source_type": r["source_type"],
                "collected_at": r["collected_at"],
            }
            for r in identity_rows
        ],
    )
    write_csv(
        NORM_EGO_REF,
        [
            "external_slug",
            "display_name",
            "sinner",
            "grade",
            "sin_affinity",
            "source_name",
            "source_type",
            "collected_at",
        ],
        ego_rows,
    )
    manual_teams_path = INTERIM / "source_based_recommended_teams.csv"
    human_teams_path = INTERIM / "human_annotated_teams.csv"
    skip_team_csv = False
    manual_labeled = 0

    def count_labeled(path: Path) -> int:
        if not path.is_file():
            return 0
        mdf = pd.read_csv(path, dtype=str)
        for col in ("expert_rating_1_5", "human_score"):
            if col in mdf.columns:
                n = pd.to_numeric(mdf[col], errors="coerce").between(1, 5).sum()
                if n:
                    return int(n)
        return 0

    try:
        manual_labeled = max(count_labeled(manual_teams_path), count_labeled(human_teams_path))
        if manual_labeled >= 20:
            skip_team_csv = True
            logging.info(
                "Preserving manual labeled teams (%s labels); LimbusDeck comps stay raw-only.",
                manual_labeled,
            )
            warnings.append(f"skipped_team_csv_overwrite: manual_labeled={manual_labeled}")
            if human_teams_path.is_file():
                human_df = pd.read_csv(human_teams_path, dtype=str)
                human_df.to_csv(manual_teams_path, index=False, encoding="utf-8-sig")
    except Exception as exc:
        warnings.append(f"manual_teams_check_failed: {exc}")

    if not skip_team_csv:
        write_csv(
            NORM_TEAMS,
            [
                "team_id",
                "profile",
                "build_name",
                "source_name",
                "source_type",
                "member_1_full_identity",
                "member_2_full_identity",
                "member_3_full_identity",
                "member_4_full_identity",
                "member_5_full_identity",
                "member_6_optional",
                "member_7_bench",
                "synergy_notes",
                "source_confidence",
                "aggregated_external_tier_score",
                "expert_rating_1_5",
                "expert_is_relevant",
                "expert_comment",
                "keep_for_ml",
            ],
            norm_team_rows,
        )
        write_csv(
            TEAM_SOURCES,
            ["team_id", "source_name", "source_url", "collected_at"],
            team_source_rows,
        )
    else:
        # Append LimbusDeck lineage URLs without replacing manual labeling table.
        if TEAM_SOURCES.is_file():
            existing = pd.read_csv(TEAM_SOURCES, dtype=str).fillna("")
            combined = pd.concat([existing, pd.DataFrame(team_source_rows)], ignore_index=True)
            combined = combined.drop_duplicates(subset=["team_id", "source_url"], keep="first")
        else:
            combined = pd.DataFrame(team_source_rows)
        write_csv(
            TEAM_SOURCES,
            ["team_id", "source_name", "source_url", "collected_at"],
            combined.to_dict(orient="records"),
        )

    summary = {
        "collected_at": collected_at,
        "recommended_comps": len(norm_team_rows),
        "identities": len(identity_rows),
        "egos": len(ego_rows),
        "warnings": warnings,
    }
    (EXTERNAL_DIR / "import_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    print("\n=== LimbusDeck import summary ===")
    print(f"Recommended comps: {len(norm_team_rows)}")
    print(f"Identities: {len(identity_rows)}")
    print(f"E.G.O: {len(ego_rows)}")
    print(f"Source lineage rows: {len(source_rows)} + {len(team_source_rows)} team URLs")
    print(f"Labeling table (no URLs): {NORM_TEAMS}")
    print(f"Source URLs: {TEAM_SOURCES} and {RAW_SOURCES}")
    if warnings:
        print(f"Warnings: {len(warnings)} (see {WARN_LOG})")

    # Canonical manual queue wins over raw LimbusDeck comp export.
    if human_teams_path.is_file() and count_labeled(human_teams_path) >= 20:
        human_df = pd.read_csv(human_teams_path, dtype=str)
        human_df.to_csv(manual_teams_path, index=False, encoding="utf-8-sig")
        logging.info("Synced %s labeled teams from human_annotated_teams.csv", len(human_df))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
