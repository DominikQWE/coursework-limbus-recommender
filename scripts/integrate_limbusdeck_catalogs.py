"""Integrate identity metadata and E.G.O observations from the pinned local snapshots."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import tempfile
import unicodedata
from pathlib import Path

from src.recommender.ego_recommender import SINNER_KEYS
from src.recommender.sin_resource_estimator import SINS
from src.recommender.team_mechanical_analysis import (
    EGO_CATALOG, EGO_EVIDENCE, IDENTITY_EVIDENCE, IDENTITY_MAPPING, IDENTITY_SEED, INTERIM, PLAYABILITY, ROOT,
)
from src.recommender.team_sin_profile import sinner_name_key


EGO_SEED = INTERIM / "ego_seed.csv"
EGO_AUTO = INTERIM / "ego_seed_auto.csv"
PENDING = "UNKNOWN_FROM_SOURCE"
SINNERS = {key: key.title() for key in SINNER_KEYS}


def _table(path):
    original = path.read_bytes()
    reader = csv.DictReader(io.StringIO(original.decode("utf-8-sig"), newline=""))
    rows = list(reader)
    if not reader.fieldnames or any(None in row or None in row.values() for row in rows):
        raise ValueError(f"Invalid CSV shape: {path}")
    return original, reader.fieldnames, rows


def _csv_bytes(original, fields, rows):
    output = io.StringIO(newline="")
    writer = csv.DictWriter(output, fields, lineterminator="\r\n" if b"\r\n" in original else "\n")
    writer.writeheader()
    writer.writerows(rows)
    return output.getvalue().encode("utf-8-sig" if original.startswith(b"\xef\xbb\xbf") else "utf-8")


def _append(original, fields, rows):
    if not rows:
        return original
    header_size = _csv_bytes(original, fields, []).index(b"\n") + 1
    separator = b"" if original.endswith(b"\n") else b"\n"
    return original + separator + _csv_bytes(original, fields, rows)[header_size:]


def _name_key(value):
    value = unicodedata.normalize("NFKD", value.casefold().replace("&", " and "))
    return "".join(character for character in value if character.isalnum())


def _index(rows, field):
    indexed = {row[field]: row for row in rows}
    if len(indexed) != len(rows) or "" in indexed:
        raise ValueError(f"Expected unique, nonempty {field}")
    return indexed


def _identity_additions(root, fields, seed, mappings):
    additions, audit_rows, rejected = [], [], {}
    ids = set(_index(seed, "id_code"))
    names = {_name_key(row["display_name"]) for row in seed}
    urls = {row["source_url"] for row in seed}
    _index(mappings, "source_slug")
    for entry in mappings:
        if entry["mapping_status"] != "unmatched_review":
            continue
        slug = entry["source_slug"]
        path = INTERIM / "limbusdeck_batch" / f"{slug}.json"
        try:
            source = (root / path).read_bytes()
            snapshot = json.loads(source)
            provenance = snapshot["source_snapshot"]
            html = (root / provenance["html_file"]).read_bytes()
            if hashlib.sha256(html).hexdigest() != provenance["sha256"]:
                raise ValueError("snapshot hash mismatch")
            if snapshot["source_url"] != entry["source_url"] or provenance["url"] != entry["source_url"]:
                raise ValueError("snapshot URL mismatch")
            name = entry["identity_name"]
            if snapshot["identity_name"] != name or not re.fullmatch(r"[a-z0-9-]+", slug):
                raise ValueError("snapshot identity mismatch")
            owner = re.match(r"(.+?) is an?\s+(?:★+\s+)?(.+?) identity\b", snapshot["meta_description"])
            titles = re.split(r"\s+\(|\)$", owner[1]) if owner else []
            key = sinner_name_key(owner[2]) if owner and _name_key(name) in {_name_key(title) for title in titles} else ""
            if key not in SINNERS or not _name_key(name).endswith(_name_key(key)):
                raise ValueError("owner not corroborated by the title and metadata")
            identity_id = slug.replace("-", "_")
            if identity_id in ids or _name_key(name) in names or entry["source_url"] in urls:
                raise ValueError("possible duplicate of an existing Identity")
        except (FileNotFoundError, KeyError, ValueError) as error:
            rejected[slug] = str(error)
            continue

        row = dict.fromkeys(fields, PENDING)
        row.update(id_code=identity_id, display_name=name, sinner=SINNERS[key], source_url=entry["source_url"],
                   source_note=f"LimbusDeck local snapshot {path.as_posix()}; candidate skills; level and Uptie unverified",
                   is_verified="False")
        for skill in snapshot["skills"]:
            prefix = f"skill_{skill['slot']}_"
            for attr in ("name", "sin", "attack_type"):
                if skill.get(attr):
                    row[prefix + attr] = skill[attr]
        additions.append(row)
        ids.add(identity_id)
        names.add(_name_key(name))
        urls.add(entry["source_url"])
        entry.update(local_id_code=identity_id, mapping_basis="pinned_canonical_snapshot", mapping_status="mapped")
        audit_rows.append({"id_code": identity_id, "display_name": name, "sinner": SINNERS[key], "suspected_special": "no",
                           "playability_status": "unverified", "verification_notes": "Identity listing; playability unverified",
                           "source_url": entry["source_url"]})
    return additions, audit_rows, rejected


def _review_values(root, rows):
    by_id = _index(rows, "id_code")
    review = json.loads((root / IDENTITY_EVIDENCE).read_bytes())
    updates = 0
    for record in review["records"].values():
        row = by_id[record["local_id_code"]]
        staging = root / INTERIM / "limbusdeck_batch" / f"{record['source_slug']}.json"
        if hashlib.sha256(staging.read_bytes()).hexdigest() != record["staging_sha256"]:
            raise ValueError(f"Identity review source changed: {staging}")
        for key, field in record["fields"].items():
            slot = re.fullmatch(r"skills\.([012])\.(name|sin|attack_type|copies|base_power|coin_power|coin_count)", key)
            column = f"skill_{int(slot[1]) + 1}_{slot[2]}" if slot else {
                "hp": "hp", "defense_level": "def", "speed_min": "speed_min", "speed_max": "speed_max",
            }.get(key)
            if column is None or row[column] not in ("", PENDING) or field["status"] != "verified_target":
                continue
            value = field["target_value"]
            standard_key, standard = ("identity_uptie", 4) if field["scope"] == "uptie" else ("identity_level", 65)
            observations = [item["value"] for item in field["evidence"] if item.get(standard_key) == standard]
            if value is not None and observations and all(observed == value for observed in observations):
                row[column] = str(value)
                updates += 1
    return updates


def _ego_additions(root, fields, seed, auto):
    registry = root / EGO_EVIDENCE
    run = registry.parent / json.loads(registry.read_bytes())["staging_run"]
    _, _, catalog = _table(root / EGO_CATALOG)
    ids = set(_index(seed, "ego_id_code"))
    known = {(sinner_name_key(row["sinner"]), row["ego_slot"], _name_key(row["ego_name"])): row for row in seed}
    legacy = {}
    for row in auto:
        legacy.setdefault((sinner_name_key(row["sinner"]), row["ego_slot"], _name_key(row["ego_name"])), []).append(row)
    additions = []
    fields_filled = 0
    for slug, entry in _index(catalog, "source_slug").items():
        path = run / "json" / f"{slug}.json"
        snapshot = json.loads(path.read_bytes())
        parsed = snapshot["parsed"]
        html = (run / "html" / f"{slug}.html").read_bytes()
        if snapshot["source_slug"] != slug or parsed["source_url"] != entry["source_url"] or (
            hashlib.sha256(html).hexdigest() != parsed["source_html_sha256"]
        ):
            raise ValueError(f"E.G.O. snapshot mismatch: {slug}")
        key = sinner_name_key(entry["sinner"]), entry["grade"], _name_key(entry["display_name"])
        if key[0] not in SINNERS or key[1] not in {"ZAYIN", "TETH", "HE", "WAW", "ALEPH"} or not key[2]:
            raise ValueError(f"Invalid E.G.O. metadata: {slug}")
        awakening = parsed["awakening"]
        label = awakening.get("name") or ""
        raw = awakening.get("description_raw") or ""
        header = raw.partition(" Base Power ")[0]
        signature = re.search(rf"{re.escape(label)}\s+({'|'.join(SINS)})\s+(Slash|Pierce|Blunt)$", header) if label else None
        observed = {"sin_affinity": signature[1], "attack_type": signature[2]} if signature else {}
        if key in known:
            existing = known[key]
            if existing["is_verified"].casefold() in {"true", "1", "yes"}:
                continue
            if existing["source_url"] == entry["source_url"]:
                if existing["source_note"].startswith("LimbusDeck candidate "):
                    for column, value in observed.items():
                        if existing[column] in {PENDING, ""}:
                            existing[column] = value
                            fields_filled += 1
                continue
            raise ValueError(f"Ambiguous E.G.O. owner/slot/name: {slug}")
        matches = legacy.get(key, [])
        if len(matches) > 1:
            raise ValueError(f"Ambiguous legacy E.G.O.: {slug}")
        ego_id = matches[0]["ego_id_code"] if matches else slug.replace("-", "_")
        if ego_id in ids:
            raise ValueError(f"Duplicate E.G.O. ID: {ego_id}")
        cost = parsed.get("resource_cost")
        cost = ";".join(f"{sin}:{count}" for sin, count in sorted(cost.items())) if cost else None
        if "resource_cost_index_mismatch" in snapshot["collection_issues"]:
            cost = None
        row = dict.fromkeys(fields, PENDING)
        row.update(ego_id_code=ego_id, sinner=entry["sinner"], ego_name=entry["display_name"],
                   ego_risk_level=entry["grade"], ego_slot=entry["grade"], source_url=entry["source_url"],
                   source_note=f"LimbusDeck candidate {path.resolve().relative_to(root).as_posix()}; Threadspin IV unverified; "
                               f"Corrosion {parsed['corrosion']['extraction_status']}",
                   is_verified="False", sin_resource_cost=cost or PENDING)
        row.update(observed)
        fields_filled += len(observed)
        for part, text_key in (("awakening", "awakening_effect_text"), ("corrosion", "corrosion_effect_text"), ("passive", "passive_text")):
            row[part + "_name"] = parsed[part].get("name") or PENDING
            row[text_key] = parsed[part].get("description_raw") or PENDING
        known[key] = row
        ids.add(ego_id)
        additions.append(row)
    return additions, fields_filled


def prepare(root, additional_slugs=()):
    identity, mapping, audit, ego = [_table(root / path) for path in (IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY, EGO_SEED)]
    original, fields, identities = identity
    mapped_slugs = {row["source_slug"] for row in mapping[2]}
    for slug in dict.fromkeys(additional_slugs):
        if slug in mapped_slugs:
            continue
        if not re.fullmatch(r"[a-z0-9-]+", slug):
            raise ValueError(f"Invalid Identity slug: {slug}")
        path = root / INTERIM / "limbusdeck_batch" / f"{slug}.json"
        snapshot = json.loads(path.read_bytes())
        if snapshot["status"] == "needs_review" or snapshot["source_url"] != f"https://limbusdeck.com/en/database/identities/{slug}":
            raise ValueError(f"Unusable Identity snapshot: {slug}")
        mapping[2].append(dict.fromkeys(mapping[1], "") | {
            "source_slug": slug, "source_url": snapshot["source_url"], "identity_name": snapshot["identity_name"],
            "target_standard_verified_by_page": "False", "mapping_status": "unmatched_review",
        })
    additions, audits, rejected = _identity_additions(root, fields, identities, mapping[2])
    reviewed_fields = _review_values(root, identities)
    if set(_index(identities + additions, "id_code")) != set(_index(audit[2] + audits, "id_code")):
        raise ValueError("Identity catalog and playability audit differ")
    egos, ego_candidate_fields = _ego_additions(root, ego[1], ego[2], _table(root / EGO_AUTO)[2])
    identity_base = _csv_bytes(original, fields, identities) if reviewed_fields else original
    ego_base = _csv_bytes(*ego) if ego_candidate_fields and ego[2] else ego[0]
    changes = {
        IDENTITY_SEED: (original, _append(identity_base, fields, additions)),
        IDENTITY_MAPPING: (mapping[0], _csv_bytes(*mapping) if additions else mapping[0]),
        PLAYABILITY: (audit[0], _append(audit[0], audit[1], audits)),
        EGO_SEED: (ego[0], _append(ego_base, ego[1], egos)),
    }
    summary = {"identity_additions": len(additions), "reviewed_identity_fields_filled": reviewed_fields,
               "ego_additions": len(egos), "ego_candidate_fields_filled": ego_candidate_fields,
               "identity_blockers": rejected}
    return changes, summary


def apply(root, changes):
    changes = {root / path: (old, new) for path, (old, new) in changes.items() if old != new}
    if any(path.read_bytes() != old for path, (old, _) in changes.items()):
        raise ValueError("Catalogs changed while preparing import")
    pending, committed = {}, []
    try:
        for path, (_, new) in changes.items():
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                pending[path] = Path(stream.name)
                stream.write(new)
        for path, temp in pending.items():
            os.replace(temp, path)
            committed.append(path)
    except OSError:
        for path in reversed(committed):
            path.write_bytes(changes[path][0])
        raise
    finally:
        for temp in pending.values():
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Write the validated changes to the current catalogs")
    parser.add_argument("--include-identity", action="append", default=[], help="Link a newly saved canonical Identity snapshot")
    options = parser.parse_args()
    changes, summary = prepare(ROOT, options.include_identity)
    if options.apply:
        apply(ROOT, changes)
    print(json.dumps(summary, indent=2, ensure_ascii=True))
