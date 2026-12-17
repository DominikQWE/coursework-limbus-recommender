"""Generate legacy active candidates and analyze valid 7+5 control rosters."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from collections.abc import Sequence
from itertools import combinations
from pathlib import Path
import platform
from time import perf_counter

from src.recommender.catalog_team_comparison import compare_team_mechanics, team_capabilities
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
    MechanicalSearchInputs,
    _identity_roster,
    _IdentityUnavailable,
    _load_identity_catalog,
    analyze_team,
    compare_team_alternatives,
)
from src.recommender.team_sin_profile import sinner_name_key, validate_team_sin_roster


REPORT_DIRECTORY = INTERIM / "team_mechanical_analysis"
MECHANICAL_BUDGET = 12


def _signature(active, support, ego):
    return tuple(active), tuple(support), tuple(sorted((row["sinner"], row["source_slug"], row.get("slot") or "") for row in ego))


def _candidate_traits(inputs, profile):
    family = inputs.definitions.family_ids[profile.strip().capitalize()]
    components = {part["source_component_key"]: part for part in inputs.staging["catalog"]["components"]}
    traits = defaultdict(set)
    for row in inputs.staging["effects"]:
        part = components[row["source_component_key"]]
        if part["kind"] != "identity" or not part["eligible_for_target_interactions"] or not row["trigger"]:
            continue
        ref = part["effect_references"].get(row["effect_id"], {})
        if (ref.get("mechanic_definition_id") != family or ref.get("definition_match_status") == "definition_conflict"
                or any(rule["condition_type"] == "source_duplicate_effect" for rule in row["conditions"])):
            continue
        role = "support" if (part.get("passive") or {}).get("role") == "support" else "active"
        for unit in ("count", "potency"):
            if row[f"{unit}_delta"] is not None or row["other_value_unit"] == unit:
                traits[part["source_slug"], role].add((row["effect_type"], unit, row["recipient"]))
        for rule in row["conditions"]:
            for operand in rule.get("operands", ()):
                if operand.get("unit") in {"count", "potency"}:
                    traits[part["source_slug"], role].add((row["effect_type"], operand["unit"], operand.get("recipient")))
    return family, traits


def _neighbors(baseline, teams, catalog, by_id, fixed, traits, support_options, ego_options):
    active, support, ego = baseline
    groups = defaultdict(list)
    for identity_id, slug in by_id.items():
        _, row = catalog.resolve(slug)
        groups[sinner_name_key(row["sinner"])].append((identity_id, slug))
    active_sinners = [sinner_name_key(catalog.resolve(slug)[1]["sinner"]) for slug in active]
    active_changes, support_changes, ego_changes, beam_changes = [], [], [], []
    for index, (slug, sinner) in enumerate(zip(active, active_sinners, strict=True)):
        if catalog.resolve(slug)[0]["local_id_code"] in fixed:
            continue
        others = set().union(*(traits[part, "active"] for part in active if part != slug))
        current = traits[slug, "active"]
        options = [other for _, other in groups[sinner] if other != slug and traits[other, "active"] - current]
        if options:
            # Prefer a typed role/axis missing from the current roster, then a complementary ally supply.
            pick = min(options, key=lambda other: (not bool(traits[other, "active"] - current - others),
                not any(role in {"apply", "gain"} and recipient in {"ally", "all_allies"}
                        for role, _, recipient in traits[other, "active"]), other))
            active_changes.append(("typed_active_swap", (*active[:index], pick, *active[index + 1:]), support, ego))
    for index, slug in enumerate(support):
        options = [other for other in support_options.get(slug, ()) if other != slug and traits[other, "support"]]
        if options:
            pick = min(options, key=lambda other: (not bool(traits[other, "support"] - traits[slug, "support"]), other))
            support_changes.append(("typed_support_swap", active, (*support[:index], pick, *support[index + 1:]), ego))
    for index, row in enumerate(ego):
        if options := ego_options.get(row["source_slug"]):
            ego_changes.append(("ego_slot_alternative", active, support, (*ego[:index], options[0], *ego[index + 1:])))
    for team in teams[1:]:
        ids = [member.id_code for member in team.member_details]
        if len(ids) != 7 or not set(fixed) <= set(ids) or not set(ids) <= by_id.keys():
            continue
        slots = {sinner_name_key(catalog.resolve(by_id[key])[1]["sinner"]): by_id[key] for key in ids}
        if set(slots) == set(active_sinners):
            beam_changes.append(("beam", tuple(slots[key] for key in active_sinners), support, ego))
    # One candidate per generation path per pass keeps a beam prefix from using the entire budget.
    lanes = (active_changes, support_changes, ego_changes, beam_changes)
    for index in range(max(map(len, lanes), default=0)):
        for lane in lanes:
            if index < len(lane):
                yield lane[index]


def _affinity_gaps(model, stock):
    gaps = {}
    for option in model["equipped_ego_requirements"].values():
        for sin, state in (option["affinity_coverage"] or {}).items():
            if state == "absent":
                gaps[sin, "no_affinity"] = True
        for sin, amount in (option["cost"] or {}).items():
            if sin.title() in stock and stock[sin.title()] < amount:
                key = sin, "single_ego_stock_shortfall"
                gaps[key] = max(gaps.get(key, 0), amount - stock[sin.title()])
    return gaps


def _worse_gaps(candidate, baseline):
    return {key for key, value in candidate.items() if key not in baseline or value > baseline[key]}


def _preserves(first, second):
    """Return whether every capability in the first portfolio is retained in the second."""
    return all(key in second and (link["evidence"] != "verified_source" or second[key]["evidence"] == "verified_source")
               for key, link in first.items())


def _verified_effects(model):
    return {key for key, row in model["effects"].items() if row["mechanics_verified"] and row["target_standard_verified"]
            and row["activation"] != "ineligible"}


def _context_losses(first, second):
    """Keep successful projections and a known E.G.O. budget for the supplied scenario."""
    lost = [key for key, event in first["event_projections"].items() if event["status"] == "projected"
            and second["event_projections"].get(key, {}).get("status") != "projected"]
    budget, candidate = first["ego_budget"], second["ego_budget"]
    adverse_budget = (budget["sin_status"] != "unknown" and candidate["sin_status"] == "unknown"
                      or any(amount > (budget["deficits"] or {}).get(sin, 0)
                             for sin, amount in (candidate["deficits"] or {}).items()))
    return lost, adverse_budget


def rank_mechanical_candidates(profile, baseline, teams, catalog, by_id, fixed, stock, *,
                               support_options, ego_options, inputs, battle_context=None):
    """Assess the same bounded pool for the baseline and the mechanical decision."""
    started = perf_counter()
    family, traits = _candidate_traits(inputs, profile)
    context = dict(battle_context or {})
    if stock:
        context["sin_stock"] = stock
    candidates, skipped, seen = [], [], set()
    proposed = [("legacy_baseline", *baseline), *_neighbors(
        baseline, teams, catalog, by_id, fixed, traits, support_options, ego_options,
    )]
    for origin, active, support, ego in proposed:
        signature = _signature(active, support, ego)
        if signature in seen:
            continue
        if len(seen) == MECHANICAL_BUDGET:
            break
        seen.add(signature)
        clock = perf_counter()
        try:
            report = analyze_team(active, support, ego, root=inputs.root, _catalog=catalog,
                                  component_run=inputs.component_run, include_team_mechanics=True,
                                  battle_context=context, _search_inputs=inputs)
        except _IdentityUnavailable as error:
            if not candidates:
                raise
            skipped.append({"origin": origin, "active": list(active), "reason": error.reason})
            continue
        if ego and report["structure"]["ego_equipment_status"] != "valid":
            if not candidates:
                raise ValueError("The baseline E.G.O. loadout is not eligible for mechanical comparison")
            skipped.append({"origin": origin, "active": list(active), "reason": "ego_equipment_unresolved"})
            continue
        model = report["team_mechanics"]
        all_links = team_capabilities(model)
        candidates.append({"origin": origin, "active": list(active), "support": list(support), "ego": list(ego),
                           "report": report, "model": model, "links": all_links,
                           "profile_links": {key: value for key, value in all_links.items() if key[0] == family},
                           "gaps": _affinity_gaps(model, stock), "seconds": round(perf_counter() - clock, 4)})
    baseline_row = candidates[0]
    comparisons, improving = [], []
    for index, candidate in enumerate(candidates):
        links, original = candidate["links"], baseline_row["links"]
        profile_links, original_profile = candidate["profile_links"], baseline_row["profile_links"]
        lost_verified = (_verified_effects(baseline_row["model"]) - _verified_effects(candidate["model"]))
        new_gaps = _worse_gaps(candidate["gaps"], baseline_row["gaps"])
        missing = set(candidate["model"]["missing_entity_sources"]) - set(baseline_row["model"]["missing_entity_sources"])
        reasons = []
        if not _preserves(original_profile, profile_links):
            reasons.append("profile_capabilities_lost")
        if _preserves(profile_links, original_profile):
            reasons.append("no_additional_profile_capability")
        if lost_verified or any(link["evidence"] == "verified_source" and not _preserves({key: link}, links)
                                for key, link in original.items()):
            reasons.append("verified_evidence_lost")
        if new_gaps:
            reasons.append("additional_ego_resource_gap")
        if missing:
            reasons.append("additional_missing_sources")
        lost_projections, adverse_budget = _context_losses(baseline_row["model"], candidate["model"])
        if lost_projections:
            reasons.append("supplied_context_projection_lost")
        if adverse_budget:
            reasons.append("supplied_context_ego_budget_worsened")
        if not reasons:
            improving.append(index)
        comparisons.append({key: candidate[key] for key in ("origin", "active", "support", "ego", "seconds")} | {
            "index": index, "reasons": reasons, "missing_sources": candidate["model"]["missing_entity_sources"],
            "linked_profile_capabilities": len(profile_links), "structured_effects": len(candidate["model"]["effects"]),
            "ego_resource_gaps": sorted(candidate["gaps"]),
            "gained": [value for key, value in links.items() if not _preserves({key: value}, original)],
            "lost": [value for key, value in original.items() if not _preserves({key: value}, links)],
            **({"event_projections": candidate["model"]["event_projections"], "ego_budget": candidate["model"]["ego_budget"],
                "lost_projections": lost_projections} if battle_context else {}),
        })
    maximal = [index for index in improving if not any(
        other != index and _preserves(candidates[index]["profile_links"], candidates[other]["profile_links"])
        and not _preserves(candidates[other]["profile_links"], candidates[index]["profile_links"])
        and not _worse_gaps(candidates[other]["gaps"], candidates[index]["gaps"]) for other in improving
    )]
    winner = maximal[0] if len(maximal) == 1 else 0
    selected = candidates[winner]
    delta = compare_team_mechanics(baseline_row["model"], selected["model"])
    return selected, {
        "status": "local_preference" if winner else "insufficient_evidence", "baseline_index": 0, "mechanical_index": winner,
        "reason": "profile_capability_dominance" if winner else "incomparable_or_equal_improvements" if maximal
        else "no_supported_mechanical_improvement", "candidate_limit": MECHANICAL_BUDGET,
        "evaluated_candidates": len(candidates), "attempted_candidates": len(seen), "proposed_candidates": len(proposed),
        "profile_mechanic_id": family, "component_run": selected["model"]["component_run"],
        "manifest_sha256": selected["model"]["component_manifest_sha256"],
        "context_sha256": selected["model"]["context_sha256"], "comparisons": comparisons, "skipped": skipped,
        "changed_effect_ids": {key: sorted(value) for key, value in delta["effects"].items()},
        "seconds": round(perf_counter() - started, 4),
    }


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


def evaluate_mechanical_search() -> dict:
    """Compare two selections from each identical measured candidate pool through the builder."""
    from fastapi.testclient import TestClient

    from api.main import app
    from src.recommender.build_profiles import list_profile_ids

    runs = []
    controls = {"charge": "charge-rupture-7-season", "tremor": "alteration-shop-rodion-charge-tremor",
                "sinking": "classic-sinking-no-key"}
    published_path = INTERIM / "build_examples/run_d3067f6bf86791b6/dataset.json"
    published = json.loads((ROOT / published_path).read_bytes())["build_members"]
    requests = [(profile, None, []) for profile in list_profile_ids()]
    for profile, control in controls.items():
        members = [row["identity_id"] for row in published if row["build_id"] == f"limbusdeck:{control}"
                   and row["source_role"] == "Deck Members"]
        requests.append((profile, control, members))
    with TestClient(app) as client:
        for profile, control, fixed in requests:
            options = {"profile_id": profile, "mechanical_support": True, "mechanical_ego": True, "fixed_identity_ids": fixed}
            baseline = client.post("/builder/build", json={**options, "selection_policy": "baseline"})
            mechanical = client.post("/builder/build", json={**options, "selection_policy": "mechanical"})
            baseline.raise_for_status()
            mechanical.raise_for_status()
            baseline_report, mechanical_report = baseline.json(), mechanical.json()
            first, second = (row["mechanical_search"] for row in (baseline_report, mechanical_report))
            for key in ("component_run", "manifest_sha256", "context_sha256", "mechanical_index", "candidate_limit"):
                if first[key] != second[key]:
                    raise ValueError(f"Comparison changed its shared input or selection: {profile} / {key}")
            clean = lambda row: {key: value for key, value in row.items() if key != "seconds"}
            if list(map(clean, first["comparisons"])) != list(map(clean, second["comparisons"])):
                raise ValueError(f"Comparison generated different candidates: {profile}")
            runs.append({"profile": profile, "published_control": control, "request": options,
                         "baseline": {key: baseline_report[key] for key in ("roster", "structure")}
                         | {"request_seconds": first["request_seconds"], "search_seconds": first["seconds"]},
                         "mechanical": {key: mechanical_report[key] for key in ("roster", "structure")},
                         "comparison": second})
    return {"environment": {"python": platform.python_version(), "platform": platform.platform()},
            "protocol": "two policies evaluate the same candidate pool and supplied context; timings use perf_counter",
            "input_sources": [_source(path) for path in (IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY, published_path)],
            "runs": runs}


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local 7+5 candidate generation and analysis pilot.")
    parser.add_argument("--output", type=Path, required=True, help="Write the report to a new file")
    parser.add_argument("--evaluate-mechanical", action="store_true", help="Run the paired seven-profile builder evaluation")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new output file")
    result = evaluate_mechanical_search() if args.evaluate_mechanical else build_pilot()
    with args.output.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(result, stream, ensure_ascii=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    main()
