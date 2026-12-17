"""Link the existing SHA-256 video inventory to published LimbusDeck builds."""

import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import csv
from datetime import datetime, timezone
from difflib import SequenceMatcher
import gzip
import hashlib
import json
from pathlib import Path
import re
import shutil
import unicodedata
from urllib.parse import urlsplit
from uuid import uuid4

from bs4 import BeautifulSoup
import requests

from scripts.collect_limbusdeck_controls import (
    PARTIES_URL, STATE_CHUNK, _links, _page, _section, parse_party_detail,
)
from scripts.import_limbusdeck_sources import HTTP_HEADERS, sleep_rate_limit
from scripts.inventory_battle_videos import STATUSES, youtube_id
from src.recommender.team_mechanical_analysis import (
    IDENTITY_MAPPING, IDENTITY_SEED, PLAYABILITY, _IdentityUnavailable, _load_identity_catalog, sinner_name_key,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = Path("data/interim/build_examples")
CONTROL_ROOT = Path("data/interim/limbusdeck_control_evidence")
EGO_SEED = Path("data/interim/ego_seed.csv")
PARTY_PREFIX = urlsplit(PARTIES_URL).path + "/"
PARTY_RECORD = re.compile(r'\{\s*"id"\s*:\s*"[a-z0-9-]+"\s*,\s*"nameKo"\s*:')
COPY_SUFFIX = re.compile(r"\s*(?:\(\d+\)|[-_ ]copy(?:\s*\d+)?|\[(?:\d{3,4}p|4k)\])$", re.I)
DAMAGE = frozenset({"slash", "pierce", "blunt"})
EXPLICIT_ROLES = {"Active Members": "active", "Support Members": "support"}


def read_json(path):
    return json.loads(path.read_bytes())


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def normalized_title(title):
    value = unicodedata.normalize("NFKC", title).casefold()
    while suffix := COPY_SUFFIX.search(value):
        value = value[:suffix.start()].rstrip()
    value = "".join(c for c in unicodedata.normalize("NFKD", value) if not unicodedata.combining(c))
    value = unicodedata.normalize("NFC", value)
    value = re.sub(r"\be\.g\.o\b\.?", "ego", value)
    value = value.replace("&", " and ").replace("’", "").replace("'", "")
    return " ".join("".join(c if c.isalnum() else " " for c in value).split())


def index_records(raw):
    """Read the source index records, including versions hidden behind group cards."""
    doc = BeautifulSoup(raw, "html.parser")
    payload = "".join(
        json.loads(match[1])[1] for script in doc.find_all("script", string=True)
        if (match := STATE_CHUNK.search(script.string))
    )
    result = {}
    decoder = json.JSONDecoder()
    for match in PARTY_RECORD.finditer(payload):
        record, _ = decoder.raw_decode(payload[match.start():])
        if "targetKeywords" not in record or not (record.get("nameEn") or record.get("nameKo")):
            continue
        slug = record["id"]
        if slug in result and result[slug] != record:
            raise ValueError(f"Conflicting index records for {slug}")
        result[slug] = record
    if not result:
        raise ValueError("LimbusDeck index contains no structured party records")
    visible_slugs = {
        tag["href"][len(PARTY_PREFIX):].rstrip("/") for tag in doc.find_all("a", href=True)
        if tag["href"].startswith(PARTY_PREFIX) and re.fullmatch(r"[a-z0-9-]+/?", tag["href"][len(PARTY_PREFIX):])
    }
    if not visible_slugs <= result.keys():
        raise ValueError("The index payload is missing visible party records")
    return result


def source_id(value):
    if isinstance(value, str):
        return youtube_id(value)
    return None


def embed_id(value):
    parsed = urlsplit(value)
    if parsed.scheme == "https" and parsed.hostname in {
        "youtube-nocookie.com", "www.youtube-nocookie.com", "youtube.com", "www.youtube.com",
    }:
        if match := re.fullmatch(r"/embed/([A-Za-z0-9_-]{11})/?", parsed.path):
            return match[1]
    return source_id(value)


def detail_record(raw):
    doc = BeautifulSoup(raw, "html.parser")
    result = parse_party_detail(doc)
    related_urls = set()
    for heading in doc.find_all("h2"):
        label = heading.get_text(" ", strip=True)
        if label == "Related Video":
            for node in _section(heading):
                if getattr(node, "name", None) in {"iframe", "a"}:
                    value = node.get("src") or node.get("href", "")
                    if embed_id(value):
                        related_urls.add(value)
        if label in EXPLICIT_ROLES and label not in result["roles"]:
            # The control parser handles the site's historical role labels.
            result["roles"][label] = _links(_section(heading), "identities")
    result["related_urls"] = sorted(related_urls)
    heading = doc.h1
    description = heading.find_next_sibling("p")
    result["description"] = description.get_text(" ", strip=True) if description else None
    return result


def title_values(row):
    values = [row.get("nameEn"), row.get("nameKo")]
    return [value for value in values if value]


def candidate_matches(videos, parties):
    party_names = {slug: {normalized_title(title) for title in title_values(row)} - {""}
                   for slug, row in parties.items()}
    by_youtube = defaultdict(set)
    for slug, row in parties.items():
        if yt_id := source_id(row.get("youtubeUrl")):
            by_youtube[yt_id].add(slug)
    result = {}
    for video in videos:
        exact = defaultdict(set)
        close = {}
        aliases = sorted({copy["original_filename"] for copy in video["physical_paths"]})
        for alias in aliases:
            key = normalized_title(Path(alias).stem)
            if not key:
                continue
            matched = {slug for slug, values in party_names.items() if key in values}
            for slug in matched:
                exact[slug].add(alias)
            if matched:
                continue
            scores = [
                (max(SequenceMatcher(None, key, value, autojunk=False).ratio() for value in values), slug)
                for slug, values in party_names.items() if values
            ]
            for score, slug in sorted(scores, key=lambda item: (-item[0], item[1]))[:3]:
                if score >= .78:
                    rank = round(score, 4)
                    if rank > close.get(slug, {}).get("similarity", 0):
                        close[slug] = {"similarity": rank, "filename": alias}
        result[video["video_id"]] = {
            "exact": {slug: sorted(names) for slug, names in sorted(exact.items())},
            "close": {slug: close[slug] for slug in sorted(close.keys() - exact.keys())},
            "known_id": sorted(by_youtube.get(video["youtube_id"], ())),
        }
    return result, by_youtube


def detail_targets(candidates, parties, by_youtube):
    selected = set()
    for row in candidates.values():
        selected.update(row["known_id"])
        selected.update(row["close"])
        selected.update(row["exact"])
        for slug in row["exact"]:
            yt_id = source_id(parties[slug].get("youtubeUrl"))
            if yt_id:
                selected.update(by_youtube[yt_id])
    return selected


def read_detail(raw, party):
    detail = detail_record(raw)
    if normalized_title(detail["title"]) not in {normalized_title(name) for name in title_values(party)}:
        raise ValueError("Detail title differs from the index")
    return detail


def detail_youtube_ids(detail):
    return {embed_id(url) for url in detail["related_urls"]}


def archived_details(root):
    candidates = defaultdict(list)
    for path in sorted((root / CONTROL_ROOT).glob("run_*/control_builds.json"), reverse=True):
        document = read_json(path)
        for row in document["controls"]:
            slug = row["party_slug"]
            html = path.parent / "html" / f"{slug}.html.gz"
            if html.is_file():
                candidates[slug].append((html, row, document["collected_at"]))
    return candidates


def reusable_detail(root, archives, party):
    for path, row, collected_at in archives.get(party["id"], []):
        if row.get("updated_at") != party.get("updatedAt"):
            continue
        raw = gzip.decompress(path.read_bytes())
        digest = sha256(raw)
        if digest != row["source_html_sha256"]:
            continue
        try:
            detail = read_detail(raw, party)
        except ValueError:
            continue
        yt_id = source_id(party.get("youtubeUrl"))
        if detail_youtube_ids(detail) == ({yt_id} if yt_id else set()):
            return {"archive_path": path.relative_to(root).as_posix(), "sha256": digest,
                    "collected_at": collected_at}
    return None


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def publish_directory(staging, destination, manifest):
    try:
        staging.rename(destination)
        return destination, True
    except OSError:
        if (destination / manifest).is_file() and (
            (destination / manifest).read_bytes() == (staging / manifest).read_bytes()
        ):
            return destination, False
        raise


@contextmanager
def staging_directory(output, label):
    parent = output.resolve()
    staging = parent / f".{label}_{uuid4().hex}"
    staging.mkdir()
    try:
        yield staging
    finally:
        if staging.is_dir() and staging.resolve().parent == parent:
            shutil.rmtree(staging)


def capture_sources(root, videos):
    """Reuse archived candidate snapshots, then fetch missing candidate pages."""
    output = root / OUTPUT / "source_runs"
    output.mkdir(parents=True, exist_ok=True)
    archives = archived_details(root)
    with staging_directory(output, "sources") as temp, requests.Session() as session:
        (temp / "html").mkdir()
        session.headers.update(HTTP_HEADERS)
        raw_index, _ = _page(session, PARTIES_URL)
        (temp / "html/index.html.gz").write_bytes(gzip.compress(raw_index, mtime=0))
        parties = index_records(raw_index)
        candidates, by_youtube = candidate_matches(videos, parties)
        targets = detail_targets(candidates, parties, by_youtube)
        collected_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        manifest = {"source_url": PARTIES_URL, "collected_at": collected_at, "index_sha256": sha256(raw_index),
                    "index_parties": len(parties), "details": {}}
        print(f"Index contains {len(parties)} builds and variants. Checking {len(targets)} candidate pages.", flush=True)
        for position, slug in enumerate(sorted(targets), 1):
            if cached := reusable_detail(root, archives, parties[slug]):
                manifest["details"][slug] = cached
            else:
                url = f"{PARTIES_URL}/{slug}"
                sleep_rate_limit()
                try:
                    raw, _ = _page(session, url)
                    path = f"html/{slug}.html.gz"
                    (temp / path).write_bytes(gzip.compress(raw, mtime=0))
                    manifest["details"][slug] = {"path": path, "sha256": sha256(raw), "collected_at": collected_at}
                except (requests.RequestException, ValueError) as exc:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                    manifest["details"][slug] = {"error": f"HTTP {status}" if status else type(exc).__name__}
            if position % 15 == 0 or position == len(targets):
                print(f"Checked {position}/{len(targets)} candidate pages.", flush=True)
        write_json(temp / "sources.json", manifest)
        fingerprint = sha256((temp / "sources.json").read_bytes())[:16]
        destination, _ = publish_directory(temp, output / f"run_{fingerprint}", "sources.json")
    return destination


def verify_bytes(path, expected):
    raw = gzip.decompress(path.read_bytes())
    if sha256(raw) != expected:
        raise ValueError(f"Source SHA-256 mismatch: {path.name}")
    return raw


def verified_details(root, sources, manifest, parties):
    results = {}
    issues = {}
    for slug, entry in manifest["details"].items():
        if "error" in entry:
            issues[slug] = entry["error"]
            continue
        path = root / entry["archive_path"] if "archive_path" in entry else sources / entry["path"]
        raw = verify_bytes(path, entry["sha256"])
        try:
            detail = read_detail(raw, parties[slug])
        except ValueError as exc:
            issues[slug] = str(exc)
            continue
        yt_id = source_id(parties[slug].get("youtubeUrl"))
        if detail_youtube_ids(detail) != ({yt_id} if yt_id else set()):
            issues[slug] = "index_detail_related_video_mismatch"
            continue
        detail["provenance"] = {"snapshot": path.relative_to(root).as_posix(),
                                "sha256": entry["sha256"], "collected_at": entry["collected_at"]}
        results[slug] = detail
    return results, issues


def video_associations(videos, parties, details, candidates, by_youtube, issues):
    inferred = defaultdict(set)
    inferred_title_owners = defaultdict(set)
    for video in videos:
        current = candidates[video["video_id"]]
        if video["youtube_id"] is None:
            for slug in current["exact"]:
                if yt_id := source_id(parties[slug].get("youtubeUrl")):
                    inferred[yt_id].add(video["video_id"])
                    inferred_title_owners[slug].add(video["video_id"])

    links = []
    review = []
    for video in videos:
        video_id = video["video_id"]
        current = candidates[video_id]
        exact = current["exact"]
        ids_from_names = {source_id(parties[slug].get("youtubeUrl")) for slug in exact}
        known_id = video["youtube_id"]
        selected_id = known_id
        permitted_slugs = None
        reasons = []
        if known_id:
            if ids_from_names - {None, known_id}:
                reasons.append("filename_and_known_youtube_conflict")
        elif len(ids_from_names - {None}) > 1:
            reasons.append("exact_filenames_point_to_different_youtube_ids")
        elif len(ids_from_names) == 1 and None not in ids_from_names:
            [only_id] = ids_from_names
            if len(inferred[only_id]) > 1:
                # A publication can supply different local cuts. Keep links to the
                # exact titles unique to this SHA and leave the broader group for review.
                reasons.append("shared_youtube_id_for_distinct_local_hashes")
                permitted_slugs = {slug for slug in exact if len(inferred_title_owners[slug]) == 1}
            if any(slug in details for slug in exact):
                selected_id = only_id
        elif None in ids_from_names:
            reasons.append("exact_title_with_missing_related_video")

        available = by_youtube[selected_id] & details.keys() if selected_id else set()
        confirmed = sorted(available if permitted_slugs is None else available & permitted_slugs)
        for slug in confirmed:
            links.append({
                "build_id": f"limbusdeck:{slug}", "video_id": video_id,
                "segment_start": None, "segment_end": None, "relation_status": "source_related",
                "association_status": "youtube_id_matched" if known_id else "inferred_from_manual_filename",
                "confidence": "strong" if known_id else "supported",
                "related_youtube_id": selected_id, "related_video_url": parties[slug]["youtubeUrl"],
                "shared_youtube_id_for_distinct_inferred_hashes": permitted_slugs is not None,
                "provenance": {
                    "source_detail": details[slug]["provenance"],
                    "observed_related_urls": details[slug]["related_urls"],
                    "local_youtube_evidence": video.get("source_evidence", []),
                    "exact_filename_matches": exact.get(slug, []),
                    "filename_anchor_builds": sorted(
                        key for key in exact
                        if key in details and source_id(parties[key].get("youtubeUrl")) == selected_id
                    ),
                },
            })
        relevant = set(exact) | set(current["known_id"])
        for possible_id in (ids_from_names | {known_id}) - {None}:
            relevant.update(by_youtube[possible_id])
        source_issues = {slug: issues.get(slug, "detail_not_available")
                         for slug in sorted(relevant - details.keys())}
        if source_issues:
            reasons.append("candidate_detail_unverified")
        if not confirmed:
            if known_id and known_id not in by_youtube:
                reasons.append("known_youtube_id_absent_from_index")
            if not exact and not known_id:
                reasons.append("only_close_titles" if current["close"] else "no_candidate")
            if not reasons:
                reasons.append("no_verified_candidate_detail")
        if reasons:
            candidate_slugs = sorted(set(exact) | set(current["close"]) | set(current["known_id"]))
            review.append({
                "video_id": video_id, "known_youtube_id": known_id, "reasons": reasons,
                "physical_paths": [copy["path"] for copy in video["physical_paths"]],
                "exact": exact, "close": current["close"], "detail_issues": source_issues,
                "linked_build_ids": [f"limbusdeck:{slug}" for slug in confirmed],
                "candidate_pages": [{
                    "build_id": f"limbusdeck:{slug}", "source_url": f"{PARTIES_URL}/{slug}",
                    "title": title_values(parties[slug])[0],
                    "related_youtube_id": source_id(parties[slug].get("youtubeUrl")),
                    "detail_status": "verified" if slug in details else issues.get(slug, "detail_not_available"),
                } for slug in candidate_slugs],
            })
    return links, review


def game_mode(title, description):
    text = f"{title} {description or ''}".casefold().replace("-", " ")
    if match := re.search(r"refraction railway(?:\s+line\s+(\d+))?", text):
        return f"refraction_railway_line_{match[1]}" if match[1] else "refraction_railway"
    if re.search(r"\b(?:normal mirror|mirror (?:dungeon\s+)?normal)\b", text):
        return "mirror_dungeon_normal"
    if re.search(r"\b(?:hard mirror|mirror (?:dungeon\s+)?hard)\b", text):
        return "mirror_dungeon_hard"
    if re.search(r"\bmirror dungeon\b", text):
        return "mirror_dungeon"
    return None


def build_record(party, detail):
    targets = list(dict.fromkeys(key for key in party["targetKeywords"] if key in STATUSES))
    title = detail["title"]
    desc = party.get("descriptionEn") or party.get("descriptionKo") or detail["description"]
    tags = party.get("tags", [])
    tags = tags if isinstance(tags, list) else []
    damage = DAMAGE & set(normalized_title(" ".join([title, *tags])).split())
    return {
        "build_id": f"limbusdeck:{party['id']}", "title": title, "source_platform": "limbusdeck",
        "source_url": f"{PARTIES_URL}/{party['id']}", "source_version": detail["updated_at"] or party.get("updatedAt"),
        "author": party.get("author") or None, "video_channel_name": party.get("youtubeChannelName") or None,
        "primary_mechanics": targets if len(targets) == 1 else None,
        "secondary_mechanics": None, "target_mechanics": targets or None,
        "combination_key": "_".join(sorted(targets)) if len(targets) > 1 else None,
        "source_target_keywords": party["targetKeywords"], "source_tags": tags,
        "damage_tags": sorted(damage), "game_mode": game_mode(title, desc), "description": desc,
        "roster_section_counts": {section: len(entries) for section, entries in detail["roles"].items()},
        "review_status": "source_page_verified", "provenance": detail["provenance"],
    }


def ego_index(root):
    with (root / EGO_SEED).open(encoding="utf-8-sig", newline="") as stream:
        rows = defaultdict(list)
        for row in csv.DictReader(stream):
            rows[row["ego_id_code"]].append(row)
    return rows


def build_members(build_id, detail, catalog, egos):
    members = []
    review = []
    egos_by_owner = defaultdict(list)
    for ego in detail["ego"]:
        ego_id = ego["source_slug"].replace("-", "_")
        matches = egos.get(ego_id, [])
        if len(matches) == 1 and matches[0]["sinner"]:
            egos_by_owner[sinner_name_key(matches[0]["sinner"]).replace(" ", "_")].append((ego_id, ego))
        else:
            review.append({"build_id": build_id, "source_slug": ego["source_slug"],
                           "reason": "unresolved_ego_catalog_mapping", "source_url": ego["source_url"]})
    for section, entries in detail["roles"].items():
        for position, entry in enumerate(entries, 1):
            slug = entry["source_slug"]
            identity_id = sinner_id = None
            try:
                _, row = catalog.resolve(slug)
                identity_id = row["id_code"]
                sinner_id = sinner_name_key(row["sinner"]).replace(" ", "_")
            except _IdentityUnavailable as exc:
                review.append({"build_id": build_id, "source_slug": slug,
                               "reason": exc.reason, "source_url": entry["source_url"], "source_role": section})
            listed_egos = egos_by_owner.get(sinner_id, [])
            members.append({
                "build_id": build_id, "sinner_id": sinner_id, "identity_id": identity_id,
                "role": EXPLICIT_ROLES.get(section, "unknown"), "source_role": section,
                "slot_order": None, "source_list_order": position,
                "ego_ids": [pair[0] for pair in listed_egos] or None, "uptie": None, "level": None,
                "verification_status": "source_roster_catalog_mapped" if identity_id else "source_roster_unmapped",
                "provenance": {
                    **detail["provenance"], "identity_source": entry,
                    "mapping_registry": IDENTITY_MAPPING.as_posix() if identity_id else None,
                    "identity_catalog": IDENTITY_SEED.as_posix() if identity_id else None,
                    "ego_sources": [pair[1] for pair in listed_egos],
                    "ego_catalog": EGO_SEED.as_posix() if listed_egos else None,
                },
            })
    return members, review


def build_dataset(root, inventory_path, sources):
    inventory_raw = inventory_path.read_bytes()
    inventory = json.loads(inventory_raw)
    videos = inventory["videos"]
    if len(videos) != len({video["sha256"] for video in videos}):
        raise ValueError("The inventory must have one row per SHA-256")
    manifest = read_json(sources / "sources.json")
    parties = index_records(verify_bytes(sources / "html/index.html.gz", manifest["index_sha256"]))
    candidates, by_youtube = candidate_matches(videos, parties)
    details, issues = verified_details(root, sources, manifest, parties)
    links, review = video_associations(videos, parties, details, candidates, by_youtube, issues)
    catalog = _load_identity_catalog(root)
    egos = ego_index(root)
    builds = []
    members = []
    member_review = []
    for slug in sorted({link["build_id"].removeprefix("limbusdeck:") for link in links}):
        build = build_record(parties[slug], details[slug])
        builds.append(build)
        rows, unresolved = build_members(build["build_id"], details[slug], catalog, egos)
        members.extend(rows)
        member_review.extend(unresolved)
    link_counts = Counter(row["video_id"] for row in links)
    link_levels = Counter(row["association_status"] for row in links)
    return {
        "schema_version": 1, "inventory_path": inventory_path.relative_to(root).as_posix(),
        "inventory_sha256": sha256(inventory_raw), "source_manifest": (sources / "sources.json").relative_to(root).as_posix(),
        "source_index_sha256": manifest["index_sha256"],
        "catalog_inputs_sha256": {
            path.as_posix(): sha256((root / path).read_bytes())
            for path in (IDENTITY_MAPPING, IDENTITY_SEED, PLAYABILITY, EGO_SEED)
        },
        "summary": {
            "videos_processed": len(videos), "videos_linked": len(link_counts),
            "videos_with_known_youtube_matches": len({row["video_id"] for row in links
                                                     if row["association_status"] == "youtube_id_matched"}),
            "builds": len(builds), "build_video_links": len(links), "link_levels": dict(link_levels),
            "build_members": len(members), "mapped_member_rows": sum(bool(row["identity_id"]) for row in members),
            "distinct_mapped_identities": len({row["identity_id"] for row in members if row["identity_id"]}),
            "videos_with_multiple_builds": sum(count > 1 for count in link_counts.values()),
            "videos_in_review_queue": len(review), "unmatched_videos": len(videos) - len(link_counts),
            "member_review_rows": len(member_review), "index_builds_and_variants": len(parties),
            "detail_pages_checked": len(manifest["details"]), "detail_pages_verified": len(details),
            "detail_pages_reused": sum("archive_path" in row for row in manifest["details"].values()),
        },
        "builds": builds, "build_video_links": links, "build_members": members,
        "review_queue": review, "member_review_queue": member_review,
    }


def publish_dataset(root, dataset):
    output = root / OUTPUT
    output.mkdir(parents=True, exist_ok=True)
    with staging_directory(output, "builds") as temp:
        write_json(temp / "dataset.json", dataset)
        fingerprint = sha256((temp / "dataset.json").read_bytes())[:16]
        return publish_directory(temp, output / f"run_{fingerprint}", "dataset.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument("--sources", type=Path, help="Reuse an immutable source capture")
    sources.add_argument("--collect", action="store_true", help="Check candidate LimbusDeck pages and archive their sources")
    args = parser.parse_args()
    inventory = (ROOT / args.inventory).resolve()
    if args.collect:
        captured = capture_sources(ROOT, read_json(inventory)["videos"])
        print(f"Sources {captured.relative_to(ROOT).as_posix()}")
        return
    captured = (ROOT / args.sources).resolve()
    dataset = build_dataset(ROOT, inventory, captured)
    output, created = publish_dataset(ROOT, dataset)
    print(f"{'Created' if created else 'Reused'} {output.relative_to(ROOT).as_posix()}")
    print(json.dumps(dataset["summary"], indent=2))


if __name__ == "__main__":
    main()
