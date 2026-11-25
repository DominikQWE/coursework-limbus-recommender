"""Generate legacy active candidates and analyze valid 7+5 control rosters."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path

from src.recommender.combinatorial_optimizer import optimize_build
from src.recommender.quality_aware_recommender import (
    PASSIVE_PROPOSALS_PATH,
    QUALITY_REPORT_PATH,
    QualityAwareRecommender,
    load_identity_dataset,
)
from src.recommender.team_mechanical_analysis import (
    IDENTITY_MAPPING,
    IDENTITY_SEED,
    INTERIM,
    PILOT_EGO,
    PILOT_REPLACEMENT,
    PLAYABILITY,
    ROOT,
    _identity_roster,
    _IdentityUnavailable,
    _load_identity_catalog,
    analyze_team,
    compare_team_alternatives,
)
from src.recommender.team_sin_profile import sinner_name_key, validate_team_sin_roster


REPORT_DIRECTORY = INTERIM / "team_mechanical_analysis"


def _source(path: Path) -> dict:
    absolute = ROOT / path
    return {"path": absolute.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(absolute.read_bytes()).hexdigest() if absolute.is_file() else None}


def _compare_candidates(first: dict, second: dict) -> dict:
    first_active, second_active = first["active_slugs"], second["active_slugs"]
    changed = [index for index, (old, new) in enumerate(zip(first_active, second_active, strict=True)) if old != new]
    pair = {"first": first_active, "second": second_active, "changed_slots": changed}
    if len(changed) != 1:
        return {**pair, "status": "not_comparable", "conclusion": "no_justified_preference",
                "reason": "comparison_requires_one_changed_active_slot"}

    result = compare_team_alternatives(first["analysis"], second["analysis"], deployment_index=changed[0])
    return {
        **pair, "status": "compared", "conclusion": result["conclusion"], "pareto": result["pareto"],
        "criteria": {name: {key: value for key, value in row.items() if key != "observations"}
                     for name, row in result["criteria"].items()},
    }


def generate_candidate_teams(
    profile_id: str,
    *,
    reference_active_slugs: Sequence[str],
    support_slugs: Sequence[str],
    ego_selections: Sequence[dict],
    fixed_identity_ids: Sequence[str] = (),
    search_limit: int = 12,
) -> dict:
    """Run the existing beam search with a fixed control support roster and E.G.O loadout.

    The reference roster supplies deployment order. Only explicit fixed IDs are
    passed to the search. The result is ordered lexically by active source slugs.
    """
    catalog = _load_identity_catalog(ROOT)
    reference = _identity_roster(catalog, reference_active_slugs, support_slugs)
    active_order = [sinner_name_key(reference[slug]["sinner"]) for slug in reference_active_slugs]
    support_by_sinner = {sinner_name_key(reference[slug]["sinner"]): reference[slug] for slug in support_slugs}
    active_sinner_keys = set(active_order)
    fixed_ids = sorted(fixed_identity_ids)

    slugs_by_id = defaultdict(list)
    for slug, entries in catalog.mapping.items():
        for entry in entries:
            if entry["mapping_status"] == "mapped":
                slugs_by_id[entry["local_id_code"]].append(slug)

    seed = load_identity_dataset(ROOT / IDENTITY_SEED).sort_values("id_code", kind="stable")
    engine = QualityAwareRecommender(identities=seed)
    generated = optimize_build(
        profile_id, team_size=7, candidate_pool_size=len(seed), include_ego=False,
        strategy="beam", top_teams=search_limit, beam_width=search_limit,
        recommender=engine, fixed_identity_ids=fixed_ids,
    )
    # Project to membership before validation, ordering, or explanation.
    teams = sorted({tuple(sorted(member.id_code for member in team.member_details)) for team in generated})
    candidates, rejected = [], []
    for ids in teams:
        membership = {"active_identity_ids": ids}
        if missing_fixed := sorted(set(fixed_ids).difference(ids)):
            rejected.append({**membership, "reason": "fixed_identities_missing", "missing": missing_fixed})
            continue
        seed_matches = {identity_id: catalog.seed.get(identity_id, ()) for identity_id in ids}
        unmatched = {identity_id: len(rows) for identity_id, rows in seed_matches.items() if len(rows) != 1}
        if unmatched:
            rejected.append({**membership, "reason": "identity_seed_match_not_unique", "match_counts": unmatched})
            continue

        try:
            _, sinners = validate_team_sin_roster([seed_matches[identity_id][0] for identity_id in ids])
        except ValueError as error:
            rejected.append({**membership, "reason": "invalid_active_roster", "detail": str(error)})
            continue
        sinner_keys = [sinner_name_key(sinner) for sinner in sinners]
        if overlaps := sorted(set(sinner_keys).intersection(support_by_sinner)):
            rejected.append({**membership, "reason": "active_sinners_overlap_fixed_support",
                             "conflicting_support": [support_by_sinner[key] for key in overlaps]})
            continue
        if set(sinner_keys) != active_sinner_keys:
            rejected.append({**membership, "reason": "active_sinners_incompatible_with_fixed_support",
                             "active_sinners": sinners})
            continue

        unresolved = {identity_id: sorted(slugs_by_id.get(identity_id, ())) for identity_id in ids
                      if len(slugs_by_id.get(identity_id, ())) != 1}
        if unresolved:
            rejected.append({**membership, "reason": "identity_source_slug_not_unique", "mapping_matches": unresolved})
            continue
        by_sinner = {key: slugs_by_id[identity_id][0] for key, identity_id in zip(sinner_keys, ids, strict=True)}
        active = tuple(by_sinner[key] for key in active_order)
        try:
            analysis = analyze_team(active, support_slugs, ego_selections, _catalog=catalog)
        except _IdentityUnavailable as error:
            rejected.append({**membership, "reason": error.reason, "detail": str(error)})
            continue
        equipment = analysis["ego"]["equipment"]
        if ego_selections and equipment["status"] != "valid":
            rejected.append({**membership, "reason": "ego_equipment_" + equipment["status"], "equipment": equipment})
            continue
        candidates.append({"active_slugs": active, "analysis": analysis})

    candidates.sort(key=lambda row: row["active_slugs"])
    return {
        "generation": {
            "method": "legacy_baseline", "requested_strategy": "beam", "profile": profile_id,
            "search_limit": search_limit, "candidate_pool_size": len(seed),
            "selection_bias": "legacy_heuristic_search_and_fixed_control_configuration",
            "presentation_order": "active_source_slugs_in_reference_deployment_order",
            "sources": [_source(path) for path in (IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY,
                                                   QUALITY_REPORT_PATH, PASSIVE_PROPOSALS_PATH)],
        },
        "configuration": {
            "reference_active_slugs": list(reference_active_slugs), "fixed_identity_ids": fixed_ids,
            "support_and_ego_mode": "fixed_control_configuration",
            "support": [reference[slug] for slug in support_slugs], "ego_selections": list(ego_selections),
        },
        "counts": {"generated": len(generated), "duplicate_rosters": len(generated) - len(teams),
                   "admissible": len(candidates), "rejected": len(rejected)},
        "candidates": candidates,
        "rejected": rejected,
        "comparisons": [_compare_candidates(first, second) for first, second in combinations(candidates, 2)],
    }


def build_pilot() -> dict:
    roster = json.loads((ROOT / REPORT_DIRECTORY / "pilot_661.json").read_bytes())["roster"]
    fixed = [row["id_code"] for row in roster["active"] if row["source_slug"] != PILOT_REPLACEMENT[0]]
    result = generate_candidate_teams(
        "poise", reference_active_slugs=[row["source_slug"] for row in roster["active"]],
        support_slugs=[row["source_slug"] for row in roster["support"]],
        ego_selections=PILOT_EGO, fixed_identity_ids=fixed, search_limit=100,
    )
    return {"reference_reports": [_source(REPORT_DIRECTORY / f"pilot_{number}.json") for number in range(661, 665)],
            **result}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local 7+5 candidate generation and analysis pilot.")
    parser.add_argument("--output", type=Path, required=True, help="Write the report to a new file")
    args = parser.parse_args()
    result = build_pilot()
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
