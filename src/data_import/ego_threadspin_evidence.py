"""Read field-level Threadspin IV values against pinned LimbusDeck snapshots."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from copy import deepcopy
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlsplit

from src.data_import.limbusdeck_ego_parser import SINS, parse_ego_html


TARGET_THREADSPIN = 4
EXTERNAL_SOURCE_TYPES = {"official", "game_client", "independent"}
SKILL_FIELDS = (
    "description_raw", "numeric.base_power", "numeric.coin_power", "numeric.coin_count",
    "numeric.max_power_displayed", "attack_weight", "offense_level", "target_count",
    "sin_affinity", "attack_type",
)


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Ambiguous JSON key: {key!r}")
        result[key] = value
    return result


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_json_object)


def _snapshot_field(parsed: dict[str, Any], path: str, *, missing_ok: bool = False) -> Any:
    value = parsed
    for key in path.split("."):
        if value is None:
            return None
        if isinstance(value, list):
            value = value[int(key)]
        else:
            value = value.get(key) if missing_ok else value[key]
    return value


def _local_field(parsed: dict[str, Any], field_path: str, review: dict, *, missing_ok: bool) -> dict:
    path = review.get("local_path", field_path)
    value = _snapshot_field(parsed, path, missing_ok=missing_ok)
    excerpt = review.get("local_excerpt")

    # A manually reviewed value in flattened text is tied to its exact clause.
    # Structured fields use the parser's value directly.
    if excerpt is not None:
        if not excerpt or not isinstance(value, str) or excerpt not in value:
            raise ValueError(f"{field_path}: local evidence excerpt not found at {path}")
        value = review["local_value"]
    return {"type": "local_candidate", "path": path, "value": value, "excerpt": excerpt}


def _source_evidence(observation: dict, sources: dict) -> dict:
    source_id = observation["source_id"]
    source = sources[source_id]
    kind = source["type"]
    if kind not in EXTERNAL_SOURCE_TYPES and kind != "local_candidate":
        raise ValueError(f"{source_id}: unrecognized evidence type")
    if not observation["locator"] or not (source.get("url") or source.get("version")):
        raise ValueError(f"{source_id}: evidence requires a locator and source URL or version")
    return {
        "source_id": source_id,
        "source": source,
        "threadspin": observation["threadspin"],
        "value": observation["value"],
        "locator": observation["locator"],
    }


def _same_value(first: Any, second: Any) -> bool:
    return json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def _match_iv(local_value: Any, evidence: list[dict]) -> tuple[str, str, Any]:
    iv_values = [
        item["value"]
        for item in evidence
        if type(item["threadspin"]) is int and item["threadspin"] == TARGET_THREADSPIN
        and item["source"]["type"] in EXTERNAL_SOURCE_TYPES
        and item["value"] is not None
    ]
    if not iv_values:
        status = "unknown" if local_value is None else "candidate"
        return status, "no_external_iv_value", None

    iv_value = iv_values[0]
    if any(not _same_value(iv_value, value) for value in iv_values[1:]):
        return "conflict", "iv_evidence_disagrees", None
    if local_value is None:
        return "verified_iv", "external_iv_without_local_value", iv_value
    if not _same_value(local_value, iv_value):
        return "conflict", "local_value_differs_from_iv", iv_value
    return "verified_iv", "local_value_matches_iv", iv_value


def _review_field(parsed: dict, field_path: str, review: dict, sources: dict, *, missing_ok: bool) -> dict:
    local = _local_field(parsed, field_path, review, missing_ok=missing_ok)
    evidence = [_source_evidence(item, sources) for item in review.get("evidence", [])]
    status, reason, iv_value = _match_iv(local["value"], evidence)
    return {
        "local": local,
        "evidence": evidence,
        "status": status,
        "reason": reason,
        "iv_value": iv_value,
        "open_questions": review.get("open_questions", []),
    }


def _critical_paths(stored: dict) -> set[str]:
    skills = ["awakening", "corrosion"]
    skills.extend(f"alternative_skills.{index}" for index in range(len(stored["alternative_skills"])))
    return {f"{skill}.{field}" for skill in skills for field in SKILL_FIELDS} | {
        "passive.description_raw",
        "sanity_display.first_value", "sanity_display.second_value",
        "sanity_cost.awakening", "sanity_cost.corrosion", "sanity_cost.overclock",
        *(f"{group}.{sin.lower()}" for group in ("resource_cost", "resistance_display") for sin in SINS),
    }


def _validate_source_identity(slug: str, source_url: str) -> None:
    url = urlsplit(source_url)
    prefix = "/en/database/egos/"
    if (
        not slug or slug in {".", ".."} or any(char in slug for char in "/\\:")
        or url.scheme != "https" or url.netloc != "limbusdeck.com"
        or not url.path.startswith(prefix) or unquote(url.path[len(prefix):]) != slug
        or url.query or url.fragment
    ):
        raise ValueError(f"{slug!r}: invalid E.G.O source slug or URL: {source_url!r}")


def _read_catalog(path: Path) -> dict[str, str]:
    catalog = {}
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            slug, url = row["source_slug"], row["source_url"]
            _validate_source_identity(slug, url)
            if slug.casefold() in seen:
                raise ValueError(f"{slug}: ambiguous catalog source_slug")
            catalog[slug] = url
            seen.add(slug.casefold())
    return catalog


def _review_snapshot(
    run: Path, slug: str, review: dict | None, sources: dict, *,
    catalog_url: str | None, verified_only: bool,
) -> dict:
    if not slug or slug in {".", ".."} or any(char in slug for char in "/\\:"):
        raise ValueError(f"Invalid E.G.O source_slug: {slug!r}")
    html_path = Path("html") / f"{slug}.html"
    json_path = Path("json") / f"{slug}.json"
    snapshot = _read_json(run / json_path)
    stored = snapshot["parsed"]
    source_url = stored["source_url"]
    if snapshot["source_slug"] != slug:
        raise ValueError(f"{slug}: staging record identifies a different E.G.O")
    _validate_source_identity(slug, source_url)
    if catalog_url is not None and source_url != catalog_url:
        raise ValueError(f"{slug}: staging source URL differs from the catalog URL")

    html = (run / html_path).read_bytes()
    actual_sha = hashlib.sha256(html).hexdigest()
    if actual_sha != stored["source_html_sha256"]:
        raise ValueError(f"{slug}: snapshot SHA-256 does not match staging")

    critical_paths = _critical_paths(stored)
    fields = {}
    if review is not None:
        if actual_sha != review["source_html_sha256"]:
            raise ValueError(f"{slug}: snapshot SHA-256 does not match the evidence")
        parsed = parse_ego_html(html, source_url=source_url)
        if not _same_value(parsed, stored):
            raise ValueError(f"{slug}: parsed staging differs from the pinned HTML")
        for path, field in review["fields"].items():
            local_path = field.get("local_path", path)
            fields[path] = _review_field(
                parsed, path, field, sources, missing_ok=local_path in critical_paths,
            )

    record = {
        "source_slug": slug,
        "ego_id": f"limbusdeck:{slug}",
        "target_threadspin": TARGET_THREADSPIN,
        "display_name": stored["display_name"],
        "verified_iv_fields": {
            path: field["iv_value"] for path, field in fields.items()
            if field["status"] == "verified_iv"
        },
        "is_verified": False,
    }
    if verified_only:
        return deepcopy(record)

    # A direct alias (e.g. the reviewed name of a staged alternative skill)
    # supplies the status for its local path. An excerpt covers only a clause.
    covered_paths = {
        field["local"]["path"] for field in fields.values() if field["local"]["excerpt"] is None
    }
    for path in sorted(critical_paths.difference(fields, covered_paths)):
        field = _review_field(stored, path, {}, sources, missing_ok=True)
        field["reason"] = "not_extracted" if field["status"] == "unknown" else "no_field_review"
        fields[path] = field

    record.update({
        "staging": snapshot,
        "snapshot": {
            "html_path": html_path.as_posix(),
            "json_path": json_path.as_posix(),
            "source_url": source_url,
            "collected_at_utc": snapshot["collected_at_utc"],
            "source_html_sha256": actual_sha,
            "source_standard": stored["source_standard"],
        },
        "fields": fields,
    })
    return deepcopy(record)


def build_threadspin_iv_review(
    registry: dict, run: Path, *, catalog_path: Path | None = None,
    source_slug: str | None = None, verified_only: bool = False,
) -> dict:
    """Build the reviewed IV view without writing either the inputs or report.

    Each field retains the local candidate alongside all source observations.
    A conflict with the local snapshot can still have an independently
    supported IV value in the diagnostics. Only ``verified_iv`` fields are
    exported in ``verified_iv_fields``, including in the ``verified_only`` mode.
    Pass the catalog to include records without evidence. A slug selects one
    record by exact identity. A linkage or snapshot mismatch aborts the read.
    """
    reviews = registry["records"]
    catalog = _read_catalog(catalog_path) if catalog_path is not None else None
    if catalog is not None and (orphans := sorted(reviews.keys() - catalog.keys())):
        raise ValueError(f"Evidence source_slug missing from catalog: {', '.join(orphans)}")
    available_slugs = catalog if catalog is not None else reviews
    if source_slug is not None and source_slug not in available_slugs:
        raise ValueError(f"Unknown E.G.O source_slug: {source_slug!r}")
    slugs = (source_slug,) if source_slug is not None else available_slugs
    return {
        "target_threadspin": TARGET_THREADSPIN,
        "staging_run": run.name,
        "records": {
            slug: _review_snapshot(
                run, slug, reviews.get(slug), registry["sources"],
                catalog_url=catalog[slug] if catalog is not None else None,
                verified_only=verified_only,
            )
            for slug in slugs
        },
    }


def load_threadspin_iv_review(
    evidence_path: Path, *, catalog_path: Path | None = None,
    source_slug: str | None = None, verified_only: bool = False,
) -> dict:
    """Read a registry whose staging directory is relative to the registry file."""
    registry = _read_json(evidence_path)
    return build_threadspin_iv_review(
        registry, evidence_path.parent / registry["staging_run"],
        catalog_path=catalog_path, source_slug=source_slug, verified_only=verified_only,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence_path", type=Path)
    parser.add_argument("--catalog", type=Path, help="Include catalog entries without evidence")
    parser.add_argument("--source-slug", help="Select a single E.G.O by exact source_slug")
    parser.add_argument("--verified-only", action="store_true", help="Return only verified IV values and identity")
    args = parser.parse_args()
    review = load_threadspin_iv_review(
        args.evidence_path, catalog_path=args.catalog,
        source_slug=args.source_slug, verified_only=args.verified_only,
    )
    print(json.dumps(review, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
