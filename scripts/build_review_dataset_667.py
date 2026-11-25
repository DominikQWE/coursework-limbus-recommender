"""Build a frozen, unlabeled 7+5+E.G.O reviewer packet from local evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from uuid import uuid4

from scripts.audit_ml_readiness import _similarity
from src.data_import.ego_threadspin_evidence import TARGET_THREADSPIN, load_threadspin_iv_review
from src.recommender.ego_recommender import EGO_GRADES
from src.recommender.ml_status_features import STATUSES
from src.recommender.team_candidate_pilot import REPORT_DIRECTORY, _source
from src.recommender.team_mechanical_analysis import (
    EGO_CATALOG, EGO_EVIDENCE, IDENTITY_EVIDENCE, IDENTITY_MAPPING, IDENTITY_SEED, IDENTITY_TARGET,
    PILOT_REPLACEMENT, PLAYABILITY, ROOT, SUPPORT_IMPORT, _catalog_sin_team, _csv_rows, _IdentityUnavailable,
    _load_identity_catalog, analyze_team,
)
from src.recommender.team_sin_profile import sinner_name_key


PILOT_665 = REPORT_DIRECTORY / "pilot_665.json"
OUTPUT = Path("data/evaluation/team_review_667/v1")
FROZEN_IDENTITY_INPUTS = OUTPUT.with_name("v1_inputs")
SEED = 42
FAMILIES = 10
EGO_PER_TEAM = 3
ACTIVE_SIMILARITY = 5
ROSTER_SIMILARITY = 10
MAX_FAMILY_ATTEMPTS = 200


def _json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def _identity_pools(catalog) -> dict:
    pools = defaultdict(list)
    for slug in sorted(catalog.mapping):
        try:
            _, identity = catalog.resolve(slug)
        except _IdentityUnavailable:
            continue
        if catalog.mapped_ids[identity["id_code"]] == 1:
            pools[sinner_name_key(identity["sinner"])].append(slug)
    return pools


def _ego_pools() -> dict:
    pools = defaultdict(list)
    for row in sorted(_csv_rows(ROOT / EGO_CATALOG), key=lambda row: row["source_slug"]):
        if row["grade"] in EGO_GRADES:
            pools[sinner_name_key(row["sinner"])].append({
                "sinner": row["sinner"], "source_slug": row["source_slug"], "slot": row["grade"],
            })
    return pools


def _replace_one(rng: random.Random, slots: dict, pools: dict) -> dict:
    sinner = rng.choice([key for key in slots if len(pools[key]) > 1])
    return slots | {sinner: rng.choice([slug for slug in pools[sinner] if slug != slots[sinner]])}


def _canon(analysis: dict) -> dict:
    return {
        "active_ids": sorted(row["id_code"] for row in analysis["roster"]["active"]),
        "support_ids": sorted(row["id_code"] for row in analysis["roster"]["support"]),
        "ego_assignments": sorted(
            (sinner_name_key(row["assigned_sinner"]), row["slot"], row["ego_id"])
            for row in analysis["ego"]["equipment"]["assignments"]
        ),
    }


def _team_id(composition: dict) -> str:
    return "t-" + hashlib.sha256(_json_bytes(composition)).hexdigest()[:20]


def _close(first: dict, second: dict) -> bool:
    first_active, second_active = set(first["active_ids"]), set(second["active_ids"])
    first_roster = first_active.union(first["support_ids"])
    second_roster = second_active.union(second["support_ids"])
    return (len(first_active & second_active) >= ACTIVE_SIMILARITY
            or len(first_roster & second_roster) >= ROSTER_SIMILARITY)


def _families(rows: list[dict]) -> dict:
    ordered = sorted(rows, key=lambda row: row["team_id"])
    active = _similarity([{"team_id": row["team_id"], "core_key": tuple(row["composition"]["active_ids"])}
                          for row in ordered], ACTIVE_SIMILARITY,
                         source_families={row["team_id"]: row["sampling_group"] for row in ordered})
    full = _similarity([{"team_id": row["team_id"], "core_key": tuple(sorted(
        row["composition"]["active_ids"] + row["composition"]["support_ids"]
    ))} for row in ordered], ROSTER_SIMILARITY, source_families=active["group_by_team"])
    groups = {key: "f-" + anchor.removeprefix("t-") for key, anchor in full["group_by_team"].items()}
    near = sorted(set(active["exact"] + active["near"] + full["exact"] + full["near"]))
    if any(groups[first] != groups[second] for first, second in near):
        raise ValueError("Near-duplicate rosters cannot cross family boundaries")
    return {"family_by_team": groups, "family_sizes": dict(sorted(Counter(groups.values()).items())),
            "near_pairs": near, "same_active_pairs": active["exact"], "same_all_identity_pairs": full["exact"]}


def _analyze(active: list[str], support: list[str], selections: list[dict], catalog) -> dict:
    # Use a neutral ordering for both the frozen records and the evaluation view.
    def order(slug):
        _, identity = catalog.resolve(slug)
        if catalog.mapped_ids[identity["id_code"]] != 1:
            raise _IdentityUnavailable("ambiguous_identity_id", slug)
        return sinner_name_key(identity["sinner"])

    report = analyze_team(sorted(active, key=order), sorted(support, key=order), selections, _catalog=catalog)
    if report["structure"]["ego_equipment_status"] != "valid":
        issues = {issue for row in report["ego"]["equipment"]["assignments"]
                  for issue in (*row["violations"], *row["unknown"])}
        raise ValueError("Invalid E.G.O equipment: " + ", ".join(sorted(issues)))
    if len(report["ego"]["equipment"]["assignments"]) != EGO_PER_TEAM:
        raise ValueError(f"The evaluation control requires {EGO_PER_TEAM} E.G.O per team")
    return report


def _row(report: dict, channel: str, sampling_group: str) -> dict:
    composition = _canon(report)
    return {"team_id": _team_id(composition), "composition": composition, "channel": channel,
            "sampling_group": sampling_group, "analysis": report}


def _pilot_family(rng: random.Random, catalog) -> list[dict]:
    pilot = json.loads((ROOT / PILOT_665).read_bytes())
    candidates = sorted(pilot["candidates"], key=lambda row: row["active_slugs"])
    controls = [row for row in candidates if row["active_slugs"][0] in PILOT_REPLACEMENT]
    if len(controls) != 2:
        raise ValueError("Pilot 665 must contain the two pinned Meursault controls")
    controls.append(rng.choice([row for row in candidates if row not in controls]))
    family = []
    for candidate in controls:
        roster = candidate["analysis"]["roster"]
        support = [row["source_slug"] for row in roster["support"]]
        report = _analyze(candidate["active_slugs"], support, pilot["configuration"]["ego_selections"], catalog)
        if _canon(report) != _canon(candidate["analysis"]):
            raise ValueError("The frozen pilot 665 equipment or roster differs from the current validator output")
        family.append(_row(report, "pilot_665_control", "pilot_665"))
    return family


def _random_family(rng: random.Random, pools: dict, ego: dict, active_sinners: tuple, catalog, group: str) -> list[dict]:
    support_sinners = sorted(pools.keys() - set(active_sinners))
    active = {key: rng.choice(pools[key]) for key in active_sinners}
    support = {key: rng.choice(pools[key]) for key in support_sinners}
    owners = rng.sample([key for key in active_sinners if ego[key]], EGO_PER_TEAM)
    selections = [rng.choice(ego[key]) for key in sorted(owners)]
    variants = (
        (active, support, "seeded_random_anchor"),
        (_replace_one(rng, active, pools), support, "controlled_active_replacement"),
        (active, _replace_one(rng, support, pools), "controlled_support_replacement"),
    )
    return [_row(_analyze(list(a.values()), list(b.values()), selections, catalog), channel, group)
            for a, b, channel in variants]


def _identity_view(row: dict, evidence: dict) -> dict:
    return {
        **{key: row[key] for key in ("source_slug", "id_code", "name", "sinner", "source_url")},
        "target_standard_verified": evidence["target_standard_verified"],
        "snapshot": evidence["source_snapshot"], "staging_sha256": evidence["staging_sha256"],
        "source_issue": evidence.get("source_issue"),
        "reviewed_fields": {
            path: {key: field[key] for key in ("scope", "status", "target_value", "evidence") if key in field}
            for path, field in evidence["fields"].items() if field["status"] in {"verified_target", "conflict"}
        },
    }


def _ego_view(assignment: dict, evidence: dict, resources: dict) -> dict:
    return {
        "source_slug": assignment["ego_id"], "sinner": assignment["assigned_sinner"],
        "slot": assignment["slot"], "name": evidence["display_name"], "equipment_status": assignment["status"],
        "snapshot": evidence["snapshot"], "verified_threadspin_iv_fields": evidence["verified_iv_fields"],
        "reviewed_fields": {key: field for key, field in evidence["fields"].items()
                            if field["status"] in {"verified_iv", "conflict"}},
        "catalog_resource_cost": resources["ego"]["resource_cost"],
        "catalog_resource_cost_status": resources["ego"]["resource_cost_status"],
        **{key: resources[key] for key in ("required_sin_coverage", "verified_affinity_for_displayed_cost",
                                           "resource_payment", "actual_use")},
    }


def _identity_descriptions(rows: list[dict]) -> dict:
    sources = {slug: evidence for row in rows for slug, evidence in row["analysis"]["evidence"]["identities"].items()}
    records = {}
    for slug, evidence in sorted(sources.items()):
        if evidence["source_snapshot"] is None:
            records[slug] = {"status": "unknown", "reason": evidence.get("source_issue")}
            continue
        raw = (ROOT / evidence["staging_file"]).read_bytes()
        if hashlib.sha256(raw).hexdigest() != evidence["staging_sha256"]:
            raise ValueError(f"Identity staging changed while building packet: {slug}")
        snapshot = json.loads(raw)
        records[slug] = {
            "status": "catalog_candidate",
            "skills": [{key: skill.get(key) for key in ("slot", "name", "sin", "attack_type", "tags", "effects_text")}
                       for skill in snapshot.get("skills", [])],
            "defense_skills": snapshot.get("defense_skills"), "passives": snapshot.get("passives"),
        }
    return records


def _ego_descriptions(slugs: set[str]) -> dict:
    records = {}
    for slug in sorted(slugs):
        review = load_threadspin_iv_review(ROOT / EGO_EVIDENCE, catalog_path=ROOT / EGO_CATALOG, source_slug=slug)
        parsed = review["records"][slug]["staging"]["parsed"]
        records[slug] = {"status": "catalog_candidate", "passive": parsed.get("passive")}
        for skill in ("awakening", "corrosion"):
            entry = parsed.get(skill)
            records[slug][skill] = {key: entry.get(key) for key in ("name", "description_raw")} if entry else None
        records[slug]["alternative_skills"] = [
            {key: entry.get(key) for key in ("name", "description_raw")}
            for entry in (parsed.get("alternative_skills") or [])
        ]
    return records


def _review_card(row: dict) -> dict:
    report = row["analysis"]
    identity_evidence = report["evidence"]["identities"]
    ego = report["ego"]
    poise = report["poise"]["interactions"]
    return {
        "team_id": row["team_id"],
        **{role: [_identity_view(item, identity_evidence[item["source_slug"]]) for item in report["roster"][role]]
           for role in ("active", "support")},
        "ego": [_ego_view(assignment, ego["threadspin_evidence"][assignment["ego_id"]], resources["report"])
                for assignment, resources in zip(ego["equipment"]["assignments"], ego["resource_coverage"], strict=True)],
        "account_availability": ego["equipment"]["player_availability"],
        "sin": {"candidate_coverage": _catalog_sin_team(report)["source_coverage"], **report["sin"]},
        "support_passives": [{key: item[key] for key in ("source_slug", "passive_name", "source_component_key", "source_text",
                                                         "verified_requirement", "evidence_field", "resource_activation",
                                                         "actual_trigger")}
                             for item in report["support_passives"] if item["role"] == "support"],
        "poise": {"scope": "Nightly Stroll and Bestow", "status_counts": dict(Counter(row["status"] for row in poise)),
                  "potential_interactions": [item for item in poise if item["status"] == "potential"]},
        "evidence_limits": report["blockers"],
    }


def _attack_tag_coverage(packet: dict) -> dict:
    descriptions = packet["identity_descriptions"]
    counts = Counter()
    for card in packet["cards"]:
        tags = {tag.partition(" (")[0].casefold() for row in card["active"]
                for skill in descriptions[row["source_slug"]].get("skills", []) for tag in (skill["tags"] or [])}
        counts.update(tags.intersection(STATUSES))
    return {status: counts[status] for status in STATUSES}


def build_dataset() -> tuple[dict, dict]:
    rng = random.Random(SEED)
    frozen_root = ROOT / FROZEN_IDENTITY_INPUTS
    catalog = _load_identity_catalog(frozen_root)
    frozen_sources = {path: {"path": path.as_posix(), "sha256": hashlib.sha256((frozen_root / path).read_bytes()).hexdigest()}
                      for path in (IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY)}
    pools, ego = _identity_pools(catalog), _ego_pools()
    rows = _pilot_family(rng, catalog)
    used_partitions = {tuple(sorted(sinner_name_key(row["sinner"]) for row in rows[0]["analysis"]["roster"]["active"]))}
    rejected = Counter()
    attempts = 0
    while len(used_partitions) < FAMILIES and attempts < MAX_FAMILY_ATTEMPTS:
        attempts += 1
        partition = tuple(sorted(rng.sample(sorted(pools), k=7)))
        if partition in used_partitions:
            rejected["repeated_active_sinner_partition"] += 1
            continue
        try:
            family = _random_family(rng, pools, ego, partition, catalog, f"draw-{attempts}")
        except _IdentityUnavailable as error:
            rejected[error.reason] += 1
            continue
        except ValueError as error:
            rejected[str(error)] += 1
            continue
        if any(_close(new["composition"], old["composition"]) for new in family for old in rows):
            rejected["near_existing_family"] += 1
            continue
        rows.extend(family)
        used_partitions.add(partition)

    if len(used_partitions) < FAMILIES:
        raise ValueError(f"Built {len(rows)} teams in {len(used_partitions)} families after {attempts} attempts: {dict(rejected)}")
    rows.sort(key=lambda item: item["team_id"])
    exact_count = len(rows) - len({row["team_id"] for row in rows})
    if exact_count:
        raise ValueError(f"Duplicate canonical team IDs: {exact_count}")
    families = _families(rows)
    if len(families["family_sizes"]) < FAMILIES:
        raise ValueError(f"Only {len(families['family_sizes'])} roster families after grouping")
    compositions = [row["composition"] for row in rows]
    ego_ids = {ego_id for team in compositions for _, _, ego_id in team["ego_assignments"]}
    packet = {
        "packet_id": "limbus-team-review-667-v1", "identity_target": IDENTITY_TARGET,
        "ego_target_threadspin": TARGET_THREADSPIN,
        "identity_evidence_sources": rows[0]["analysis"]["evidence"]["identity_sources"],
        "identity_descriptions": _identity_descriptions(rows), "ego_descriptions": _ego_descriptions(ego_ids),
        "cards": [_review_card(row) for row in rows],
    }
    manifest = {
        "packet_id": packet["packet_id"], "usage": "evaluation_only", "seed": SEED,
        "reviewer_cards_sha256": hashlib.sha256(_json_bytes(packet)).hexdigest(),
        "sources": [frozen_sources[path] if path in frozen_sources else _source(path)
                    for path in (PILOT_665, IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY,
                                 IDENTITY_EVIDENCE, SUPPORT_IMPORT, EGO_CATALOG, EGO_EVIDENCE)],
        "sampling": {"family_attempts": attempts, "rejected_draws": dict(rejected),
                     "ego_per_team": EGO_PER_TEAM, "active_sinner_partitions": [list(row) for row in sorted(used_partitions)],
                     "channel_counts": dict(Counter(row["channel"] for row in rows))},
        "closeness": {"active_ids_shared_at_least": ACTIVE_SIMILARITY, "all_identity_ids_shared_at_least": ROSTER_SIMILARITY,
                      "keep_sampling_family_together": True},
        "counts": {"teams": len(rows), "families": len(families["family_sizes"]), "exact_duplicate_teams": exact_count,
                   "near_pairs": len(families["near_pairs"]), "cross_family_near_pairs": 0},
        "diversity": {"distinct_active_ids": len({key for team in compositions for key in team["active_ids"]}),
                      "distinct_support_ids": len({key for team in compositions for key in team["support_ids"]}),
                      "distinct_support_rosters": len({tuple(team["support_ids"]) for team in compositions}),
                      "distinct_ego_ids": len(ego_ids),
                      "distinct_ego_loadouts": len({tuple(team["ego_assignments"]) for team in compositions}),
                      "candidate_attack_tag_team_counts": _attack_tag_coverage(packet)},
        "families": families,
        "teams": [{key: row[key] for key in ("team_id", "composition", "channel", "sampling_group")}
                  | {"family_id": families["family_by_team"][row["team_id"]]} for row in rows],
    }
    return packet, manifest


def _publish_review_files(directory: Path, files: dict[str, bytes]) -> None:
    directory.parent.mkdir(parents=True, exist_ok=True)
    # A sibling inherits the destination parent's ACL. A directory moved out of
    # TemporaryDirectory can retain its owner's private ACL on Windows.
    staged = directory.with_name(f".{directory.name}-{uuid4().hex}")
    staged.mkdir()
    try:
        for name, raw in files.items():
            (staged / name).write_bytes(raw)
        staged.rename(directory.resolve())
    except BaseException:
        for name in files:
            (staged / name).unlink(missing_ok=True)
        staged.rmdir()
        raise


def write_dataset(directory: Path, packet: dict, manifest: dict) -> None:
    if directory.exists():
        raise FileExistsError(f"Frozen evaluation directory already exists: {directory}")
    _publish_review_files(directory, {
        "reviewer_cards.json": _json_bytes(packet),
        "manifest.json": _json_bytes(manifest),
    })


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / OUTPUT, help="New directory for the frozen packet")
    args = parser.parse_args()
    packet, manifest = build_dataset()
    write_dataset(args.output, packet, manifest)
    print(json.dumps(manifest["counts"], sort_keys=True))


if __name__ == "__main__":
    main()
