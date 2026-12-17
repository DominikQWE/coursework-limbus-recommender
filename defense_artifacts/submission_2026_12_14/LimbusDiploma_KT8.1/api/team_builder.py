"""Adapt the local 7+5 evidence reports for the team builder."""

from collections import Counter
from dataclasses import replace
import json
import re
from time import perf_counter
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt, TypeAdapter

from api import builder_details
from src.mechanics.ego_selection import recommendations as recommend_ego_slots
from src.mechanics.recommendation_evidence import identity_effects, identity_explanations
from src.recommender import team_mechanical_analysis as analysis
from src.recommender.combinatorial_optimizer import optimize_build
from src.recommender.ego_recommender import normalize_sin_name
from src.recommender.sin_resource_estimator import SINS
from src.recommender.team_candidate_pilot import rank_mechanical_candidates
from src.recommender.support_team_evidence import (
    _status_data, assess_supports, compare_support_option, control_builds, observe_passive_requirement, reserve_scenario,
)
from src.recommender.team_sin_profile import sinner_name_key


router = APIRouter(prefix="/builder", tags=["team builder"])
Stock = dict[str, Annotated[StrictInt, Field(ge=0)]]
SIN_KEYS = tuple(sin.lower() for sin in SINS)
ABSOLUTE_RESONANCE = re.compile(r"\b(?:Absolute Resonance|A-Reson\.?|A-Res\.?)(?!\w)", re.IGNORECASE)
ACTIVE_CANDIDATE_LIMIT = 12


class EgoSelection(BaseModel):
    sinner: str
    source_slug: str
    slot: str | None = None


class BuildRequest(BaseModel):
    profile_id: str = "poise"
    fixed_identity_ids: list[str] = Field(default_factory=list, max_length=7)
    ego_selections: list[EgoSelection] | None = Field(default=None, max_length=35)
    owned_resources: Stock = Field(default_factory=dict)
    example: bool = False
    mechanical_active: bool = False
    mechanical_support: bool = False
    mechanical_ego: bool = False
    selection_policy: Literal["baseline", "mechanical"] | None = None
    battle_context: dict | None = None


class ReplacementRequest(BaseModel):
    active_identity_ids: list[str] = Field(min_length=7, max_length=7)
    support_identity_ids: list[str] = Field(min_length=5, max_length=5)
    fixed_identity_ids: list[str] = Field(default_factory=list, max_length=7)
    ego_selections: list[EgoSelection] = Field(default_factory=list, max_length=35)
    owned_resources: Stock = Field(default_factory=dict)
    outgoing_identity_id: str
    incoming_identity_id: str


class ReserveRequest(BaseModel):
    active_identity_ids: list[str] = Field(min_length=7, max_length=7)
    support_identity_ids: list[str] = Field(min_length=5, max_length=5)
    outgoing_identity_ids: list[str] = Field(min_length=1, max_length=2)
    incoming_identity_ids: list[str] = Field(min_length=1, max_length=2)


class SupportComparisonRequest(BaseModel):
    active_identity_ids: list[str] = Field(min_length=7, max_length=7)
    support_identity_ids: list[str] = Field(min_length=5, max_length=5)
    outgoing_identity_id: str
    incoming_identity_id: str
    owned_resources: Stock = Field(default_factory=dict)


def _catalog_for_builder():
    catalog = analysis._load_identity_catalog(analysis.ROOT)
    mapping = catalog.mapping.copy()
    by_id = {}
    for slug in mapping:
        try:
            entry, _ = catalog.resolve(slug)
        except analysis._IdentityUnavailable:
            continue
        identity_id = entry["local_id_code"]
        if catalog.mapped_ids[identity_id] == 1:
            by_id[identity_id] = slug

    # A seed-only Identity is usable with explicitly missing snapshot evidence.
    # The internal key is never sent to a source or used to guess an external URL.
    for identity_id, rows in catalog.seed.items():
        if identity_id in by_id or len(rows) != 1 or identity_id in catalog.event_only:
            continue
        row = rows[0]
        if sinner_name_key(row["sinner"]) not in analysis.SINNER_KEYS:
            continue
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", identity_id):
            continue
        slug = f"local-identity-{identity_id}"
        by_id[identity_id] = slug
        mapping[slug] = [{
            "mapping_status": "mapped", "local_id_code": identity_id,
            "identity_name": row["display_name"], "source_url": "", "mapping_basis": "local_seed_only",
        }]
    return replace(catalog, mapping=mapping), by_id


def _slugs(ids, by_id):
    if unknown := [identity_id for identity_id in ids if identity_id not in by_id]:
        raise ValueError(f"Unknown or ineligible Identity: {', '.join(unknown)}")
    return [by_id[identity_id] for identity_id in ids]


def _owned_stock(resources):
    stock = {sin.capitalize(): amount for sin, amount in resources.items()}
    if len(stock) != len(resources) or not stock.keys() <= set(SINS):
        raise ValueError("Use a single stock entry per known Sin")
    return stock


def _bench(catalog, active):
    active_sinners = {sinner_name_key(catalog.resolve(slug)[1]["sinner"]) for slug in active}
    starters = {}
    for slug in catalog.mapping:
        if slug.startswith("lcb-sinner-"):
            _, row = catalog.resolve(slug)
            starters[sinner_name_key(row["sinner"])] = slug
    return [starters[sinner] for sinner in sorted(analysis.SINNER_KEYS - active_sinners)]


def _ego_inputs(selections):
    requested = [selection.model_dump() for selection in selections]
    if not requested:
        return [], [], []
    root = analysis.ROOT
    registry_path = root / analysis.EGO_EVIDENCE
    catalog_path = root / analysis.EGO_CATALOG
    available, unavailable = [], []
    catalog = set()
    run = None
    if registry_path.is_file() and catalog_path.is_file():
        registry = json.loads(registry_path.read_bytes())
        run = registry_path.parent / registry["staging_run"]
        catalog = {row["source_slug"] for row in analysis._csv_rows(catalog_path)}
    for selection in requested:
        slug = selection["source_slug"]
        if slug in catalog and (run / "json" / f"{slug}.json").is_file() and (run / "html" / f"{slug}.html").is_file():
            available.append(selection)
        else:
            unavailable.append({**selection, "status": "unknown", "reason": "local_ego_evidence_unavailable"})
    return requested, available, unavailable


def _reviewed_ego_cost(slug, source_url, digest):
    review = builder_details.demo_review("ego", slug, source_url, digest, analysis.ROOT)
    cost = review.get("fields", {}).get("resource_cost", {})
    if cost.get("status") == "confirmed":
        return {"value": cost["primary"], "source_url": review.get("independent_url")}
    return None


def _catalog_ego_options(active, snapshots, observations, stock, profile, named_statuses):
    root = analysis.ROOT
    return recommend_ego_slots(
        root=root, catalog_path=root / analysis.EGO_CATALOG, registry_path=root / analysis.EGO_EVIDENCE,
        active=active, snapshots=snapshots, observations=observations, stock=stock, profile=profile,
        named_statuses=named_statuses, reviewed_cost=_reviewed_ego_cost,
    )


def _build_observations(catalog, active, support, *, include_observations):
    roster = analysis._identity_roster(catalog, active, support)
    registry = json.loads((analysis.ROOT / analysis.IDENTITY_EVIDENCE).read_bytes())
    snapshots, _ = analysis._identity_inputs(analysis.ROOT, roster, registry)
    deployed = [roster[slug] for slug in active]
    names = tuple(row["name"] for row in _status_data(analysis.ROOT)["records"]) if include_observations else ()
    observations = identity_effects(deployed, snapshots, names) if include_observations else []
    return snapshots, deployed, names, observations


def _search_loadout_options(support_evidence, ego_recommendations):
    supports = {row["identity"]["source_slug"]: [item["source_slug"] for item in row["alternatives"]]
                for row in (support_evidence or {}).get("support", ())}
    ego = {}
    for slot in (ego_recommendations or {}).get("slots", ()):
        if slot["selected"]:
            ego[slot["selected"]["source_slug"]] = [
                {key: option[key] for key in ("source_slug", "sinner", "slot")}
                for option in sorted(slot["alternatives"], key=lambda item: not item["mechanical"]["profile_match"])
                if option["equipment_status"] == "valid"
            ]
    return supports, ego


def _present_selected_ego(options, selections):
    selected = {(row["sinner"], row["slot"]): row["source_slug"] for row in selections}
    for slot in options["slots"]:
        current = slot["selected"]
        slug = selected.get((slot["sinner"], slot["slot"]))
        if current and current["source_slug"] == slug:
            continue
        choices = [row for row in [current, *slot["alternatives"]] if row is not None]
        slot["selected"] = next((row for row in choices if row["source_slug"] == slug), None)
        slot["alternatives"] = [row for row in choices if row["source_slug"] != slug]
        slot["selection_reason"] = "team_mechanics"
    options["selected"] = selections
    return options


def _active_candidate_comparisons(teams, baseline, support, ego, catalog, by_id, fixed, stock, unavailable):
    baseline_active = baseline["roster"]["active"]
    baseline_ids = [row["id_code"] for row in baseline_active]
    baseline_sinners = [sinner_name_key(row["sinner"]) for row in baseline_active]
    comparisons, skipped, preferred = [], [], []
    for team in teams[1:]:
        ids = [row.id_code for row in team.member_details]
        removed = set(baseline_ids).difference(ids)
        added = set(ids).difference(baseline_ids)
        if len(ids) != 7 or len(removed) != 1 or len(added) != 1 or not set(fixed).issubset(ids):
            skipped.append({"active_identity_ids": ids, "reason": "requires_one_unfixed_active_slot_change"})
            continue
        index = baseline_ids.index(next(iter(removed)))
        incoming = by_id.get(next(iter(added)))
        if incoming is None or sinner_name_key(catalog.resolve(incoming)[1]["sinner"]) != baseline_sinners[index]:
            skipped.append({"active_identity_ids": ids, "reason": "requires_same_sinner_and_fixed_support"})
            continue
        active = [row["source_slug"] for row in baseline_active]
        active[index] = incoming
        try:
            candidate = analysis.analyze_team(active, support, ego, _catalog=catalog, include_catalog_effects=True,
                                              include_comparison_evidence=True)
        except analysis._IdentityUnavailable as error:
            skipped.append({"active_identity_ids": ids, "reason": error.reason})
            continue
        comparison = analysis.compare_team_alternatives(baseline, candidate, deployment_index=index,
                                                        owned_resources=stock, unavailable_ego=bool(unavailable))
        detail = comparison["mechanical_comparison"]
        comparisons.append({"active_identity_ids": [row["id_code"] for row in candidate["roster"]["active"]],
                            "replacement": comparison["identities"], **detail})
        if detail["preferred"] == "second":
            preferred.append(candidate)

    selection = {"status": "insufficient_evidence", "active_roster_changed": False,
                 "baseline_active_identity_ids": baseline_ids, "candidate_limit": ACTIVE_CANDIDATE_LIMIT,
                 "generated_candidates": len(teams), "comparisons": comparisons, "skipped": skipped}
    if len(preferred) == 1:
        return preferred[0], {**selection, "reason": "unique_local_improvement_over_baseline"}
    reason = "multiple_local_improvements" if preferred else (
        "no_supported_local_improvement" if comparisons else "no_comparable_alternatives"
    )
    return None, {**selection, "reason": reason}


def _identity_alternatives(catalog, by_id, roster):
    groups = {}
    for identity_id, slug in by_id.items():
        entry, seed = catalog.resolve(slug)
        groups.setdefault(sinner_name_key(seed["sinner"]), []).append({
            "id_code": identity_id, "name": entry["identity_name"], "source_url": entry["source_url"],
        })
    return {member["id_code"]: [candidate for candidate in groups[sinner_name_key(member["sinner"])]
                                if candidate["id_code"] != member["id_code"]]
            for member in roster.values()}


def _verified_slot(fields, index):
    return {
        field: analysis._verified_uptie_value(fields.get(f"skills.{index}.{field}", {}))
        for field in ("sin", "copies", "name")
    }


def _sin_profile(report):
    team = analysis._catalog_sin_team(report)
    verified_coverage = report["sin"]["verified_target_affinity_coverage"]["basic_skills_s1_s3"]["sin_affinity_coverage"]
    candidate_coverage = team["sin_coverage"]
    candidates, candidates_by_sinner, verified, copies = Counter(), Counter(), Counter(), Counter()
    identities = []
    for identity in team["identities"]:
        slug = identity["slug"]
        fields = report["evidence"]["identities"][slug]["fields"]
        slots = []
        for index, skill in enumerate(identity["skills"]):
            review = _verified_slot(fields, index)
            verified_sin = normalize_sin_name(review["sin"])
            verified_sin = verified_sin if verified_sin in SIN_KEYS else None
            name = review["name"] or (skill["source_skills"][0]["name"] if skill["sin"] else None)
            slots.append({
                "slot": skill["slot"], "name": name, "catalog_sin": skill["sin"],
                "verified_sin": verified_sin, "verified_copies": review["copies"],
            })
            if sin := skill["sin"]:
                candidates[sin] += 1
            if verified_sin:
                verified[verified_sin] += 1
                if type(review["copies"]) is int and review["copies"] > 0:
                    copies[verified_sin] += review["copies"]
        candidates_by_sinner.update({slot["verified_sin"] or slot["catalog_sin"] for slot in slots} - {None})
        identities.append({"source_slug": slug, "skills": slots})

    complete_copies = all(
        skill["verified_sin"] and skill["verified_copies"] for row in identities for skill in row["skills"]
    )
    return {
        "affinities": [{
            "sin": sin, "catalog_availability": candidate_coverage[sin], "verified_availability": verified_coverage[sin],
            "catalog_slots_observed": candidates[sin], "verified_slots_observed": verified[sin],
            "verified_copies_observed": copies[sin], "verified_copies_total": copies[sin] if complete_copies else None,
            "active_sources_observed": candidates_by_sinner[sin],
        } for sin in SIN_KEYS],
        "identities": identities,
        "current_shared_stock": None,
        "attack_resource_generation": "potential_from_s1_s3_affinities",
    }


def _absolute_resonance_mention(text):
    match = ABSOLUTE_RESONANCE.search(text or "")
    if match:
        return {"source_text": match[0], "status": "candidate", "activation_status": "unknown"}
    return None


def _passive_resource_view(requirement, observation, sin_rows, stock):
    condition = requirement or observation
    if not condition:
        return {"status": "unknown", "reason": "requirement_unavailable"}
    sin = condition["sin"]
    kind = condition["activation_type"]
    if requirement and kind == "owned" and sin in stock:
        return analysis.evaluate_support_activation([{"sin": sin, "amount": condition["amount"]}], kind, "single", stock)
    sources = sin_rows[sin.lower()]["active_sources_observed"]
    if (kind == "owned" and sources) or (kind == "res" and sources >= condition["amount"]):
        return {"status": "potential", "reason": "observed_active_sources"}
    return {"status": "unknown", "reason": "turn_order_required" if kind == "absolute_res" else "context_required"}


def _passives(report, snapshots, sin_profile, stock):
    sin_rows = {row["sin"]: row for row in sin_profile["affinities"]}
    reserve = {row["source_slug"]: row for row in report["roster"]["support"]}
    combat, support = [], []
    for identity in report["roster"]["active"]:
        slug = identity["source_slug"]
        fields = report["evidence"]["identities"][slug]["fields"]
        rows = [(index, passive) for index, passive in enumerate(snapshots[slug].get("passives") or [])
                if passive["type"] == "combat"]
        for index, passive in rows or [(None, {})]:
            name, text = passive.get("name"), passive.get("text")
            path = f"passives.{index}.effects.activation"
            field = fields.get(path, {})
            local = field.get("local", {})
            requirement = None
            if local.get("path") == f"passives.{index}.text" and local.get("excerpt") and local["excerpt"] in (text or ""):
                requirement = analysis._verified_uptie_value(field)
            observation = observe_passive_requirement("Combat", name, text)
            combat.append({
                "source_slug": slug, "identity_id": identity["id_code"], "identity_name": identity["name"],
                "role": "active", "source_url": identity["source_url"], "passive_name": name, "source_text": text,
                "source_component_key": f"{slug}:passives:{index}" if index is not None else None,
                "verified_requirement": requirement, "evidence_field": path if requirement else None,
                "candidate_requirement": observation,
                "absolute_resonance_mention": _absolute_resonance_mention(text),
                "resource_activation": _passive_resource_view(requirement, observation, sin_rows, stock),
                "actual_trigger": "unknown",
            })
    for row in report["support_passives"]:
        if row["role"] == "support":
            identity = reserve[row["source_slug"]]
            observation = observe_passive_requirement("Support", row["passive_name"], row["source_text"])
            activation = _passive_resource_view(row["verified_requirement"], observation, sin_rows, stock)
            support.append({
                **row, "candidate_requirement": observation, "resource_activation": activation,
                "identity_id": identity["id_code"], "identity_name": identity["name"], "source_url": identity["source_url"],
                "absolute_resonance_mention": _absolute_resonance_mention(row["source_text"]),
            })
    return {"combat": combat, "support": support, "provided_owned_stock": stock}


def _status_interactions(poise):
    return {
        "mechanic": "Poise",
        "verified": [row for row in poise["interactions"]
                     if row["status"] == "potential" and row["verification_status"] == "verified"],
        "candidate": [row for row in poise["interactions"]
                      if row["status"] == "potential" and row["verification_status"] != "verified"],
        "unknown": [row for row in poise["interactions"] if row["status"] == "unknown"],
    }


def _identity_for_presentation(identity_id):
    catalog, by_id = _catalog_for_builder()
    try:
        slug = by_id[identity_id]
        entry, seed = catalog.resolve(slug)
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=404, detail="Identity unavailable") from error
    return slug, {"source_slug": slug, "id_code": identity_id, "sinner": seed["sinner"],
                  "name": entry["identity_name"], "source_url": entry["source_url"]}


@router.get("/builder.css", include_in_schema=False)
def builder_stylesheet():
    return FileResponse(analysis.ROOT / "web/builder.css", media_type="text/css")


@router.get("/icons", include_in_schema=False)
def builder_icons():
    return {icon: f"/builder/icons/{icon}" for icon in builder_details.demo_assets("icon", analysis.ROOT)}


@router.get("/icons/{icon_id}", include_in_schema=False)
def builder_icon(icon_id: str):
    path = builder_details.demo_assets("icon", analysis.ROOT, only_key=icon_id).get(icon_id)
    if path is None:
        raise HTTPException(status_code=404, detail="No local builder icon")
    return FileResponse(path, media_type=builder_details.IMAGE_TYPES[path.suffix])


@router.get("/portraits/{identity_id}", include_in_schema=False)
def identity_portrait(identity_id: str):
    slug, identity = _identity_for_presentation(identity_id)
    path = builder_details.local_portraits({slug: identity}).get(slug)
    if path is None:
        raise HTTPException(status_code=404, detail="No approved local portrait")
    return FileResponse(path, media_type=builder_details.IMAGE_TYPES[path.suffix.lower()])


@router.get("/ego-portraits/{slug}", include_in_schema=False)
def ego_portrait(slug: str):
    catalog = analysis.ROOT / analysis.EGO_CATALOG
    sources = {slug: row for row in analysis._csv_rows(catalog) if row["source_slug"] == slug} if catalog.is_file() else {}
    path = builder_details.local_portraits(sources, analysis.ROOT, entity_type="ego").get(slug)
    if path is None:
        raise HTTPException(status_code=404, detail="No approved local E.G.O. portrait")
    return FileResponse(path, media_type=builder_details.IMAGE_TYPES[path.suffix.lower()])


@router.get("/identities/{identity_id}")
def builder_identity_details(identity_id: str) -> dict:
    slug, identity = _identity_for_presentation(identity_id)
    roster = {slug: identity}
    registry = json.loads((analysis.ROOT / analysis.IDENTITY_EVIDENCE).read_bytes())
    try:
        snapshots, evidence = analysis._identity_inputs(analysis.ROOT, roster, registry)
    except analysis._IdentityUnavailable as error:
        raise HTTPException(status_code=409, detail="Identity snapshot provenance needs review") from error
    portrait = f"/builder/portraits/{identity_id}" if slug in builder_details.local_portraits(roster) else None
    return builder_details.identity_details(identity, snapshots[slug], evidence[slug], portrait)


@router.post("/build")
def build_mechanical_team(request: BuildRequest) -> dict:
    started = perf_counter()
    try:
        catalog, by_id = _catalog_for_builder()
        fixed = request.fixed_identity_ids
        stock = _owned_stock(request.owned_resources)
        if request.battle_context is not None:
            if not request.selection_policy or request.example:
                raise ValueError("Battle context requires a generated team and a selection policy")
            supplied_stock = _owned_stock(TypeAdapter(Stock).validate_python(request.battle_context.get("sin_stock", {})))
            if stock and "sin_stock" in request.battle_context and stock != supplied_stock:
                raise ValueError("The shared Sin stock differs between request and battle context")
            stock = stock or supplied_stock
        support_evidence = None
        automatic_ego = request.ego_selections is None and (
            request.mechanical_ego or (not request.example and request.mechanical_support)
        )
        if request.example:
            active, support = analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT
            fixed_slugs = _slugs(fixed, by_id)
            if not set(fixed_slugs).issubset(active) or len(fixed_slugs) != len(set(fixed_slugs)):
                raise ValueError("The example does not contain the requested fixed Identities")
            selections = request.ego_selections
            if selections is None:
                selections = [EgoSelection(**item) for item in analysis.PILOT_EGO]
            method = "existing_poise_example"
        else:
            _slugs(fixed, by_id)  # Reject unknown and ineligible picks before searching.
            limit = ACTIVE_CANDIDATE_LIMIT if request.mechanical_active or request.selection_policy else 1
            teams = optimize_build(request.profile_id, team_size=7, top_teams=limit, include_ego=False,
                                   fixed_identity_ids=fixed)
            if not teams:
                raise ValueError("No active roster found for this profile")
            ids = [member.id_code for member in teams[0].member_details]
            if len(ids) != 7 or not set(fixed).issubset(ids):
                raise ValueError("Could not build a full active roster preserving fixed Identities")
            active = _slugs(ids, by_id)
            bench = _bench(catalog, active)
            support = bench
            selections = request.ego_selections or []
            method = "legacy_active_candidate_with_lcb_support"
            if request.mechanical_support:
                support_evidence = assess_supports(catalog, by_id, active, support, stock=stock)
                support = [row["identity"]["source_slug"] for row in support_evidence["support"]]
                method = "legacy_active_candidate_with_mechanical_support"
        explain = automatic_ego or request.mechanical_support or request.mechanical_ego
        snapshots, deployed, names, observations = _build_observations(
            catalog, active, support, include_observations=explain,
        )
        ego_recommendations = None
        if automatic_ego:
            profile = "poise" if request.example else request.profile_id
            ego_recommendations = _catalog_ego_options(deployed, snapshots, observations, stock, profile, names)
            selections = [EgoSelection(**item) for item in ego_recommendations["selected"]]
        requested, available, unavailable = _ego_inputs(selections)
        report = analysis.analyze_team(
            active, support, available, _catalog=catalog, include_catalog_effects=True,
            include_comparison_evidence=request.mechanical_active and not request.example,
        )
        active_selection = mechanical_search = team_mechanics = None
        if request.selection_policy and not request.example and not unavailable:
            baseline_seconds = perf_counter() - started
            support_options, ego_options = _search_loadout_options(support_evidence, ego_recommendations)
            try:
                inputs = analysis.MechanicalSearchInputs(analysis.ROOT)
            except FileNotFoundError:
                mechanical_search = {"status": "insufficient_evidence", "reason": "component_snapshot_unavailable",
                                     "selected_index": 0, "mechanical_index": 0, "evaluated_candidates": 0}
            else:
                loaded_seconds = perf_counter() - started - baseline_seconds
                winner, mechanical_search = rank_mechanical_candidates(
                    request.profile_id, (tuple(active), tuple(support), tuple(available)), teams, catalog, by_id, fixed, stock,
                    support_options=support_options, ego_options=ego_options, inputs=inputs, battle_context=request.battle_context,
                )
                mechanical_search["selected_index"] = (0 if request.selection_policy == "baseline" else mechanical_search["mechanical_index"])
                mechanical_search["legacy_score"] = teams[0].team_score
                mechanical_search["baseline_seconds"] = round(baseline_seconds, 4)
                mechanical_search["snapshot_load_seconds"] = round(loaded_seconds, 4)
                if mechanical_search["selected_index"] == mechanical_search["mechanical_index"]:
                    team_mechanics = winner["model"]
                else:
                    team_mechanics = analysis.analyze_team(
                        active, support, available, _catalog=catalog, component_run=inputs.component_run,
                        include_team_mechanics=True, _search_inputs=inputs,
                        battle_context={**(request.battle_context or {}), **({"sin_stock": stock} if stock else {})},
                    )["team_mechanics"]
            if mechanical_search["selected_index"]:
                active, support = winner["active"], winner["support"]
                requested = winner["ego"]
                snapshots, deployed, names, observations = _build_observations(catalog, active, support, include_observations=explain)
                if support_evidence is not None:
                    support_evidence = assess_supports(catalog, by_id, active, _bench(catalog, active), stock=stock, selected_slugs=support)
                if automatic_ego:
                    options = _catalog_ego_options(deployed, snapshots, observations, stock, request.profile_id, names)
                    ego_recommendations = _present_selected_ego(options, requested)
                report = analysis.analyze_team(active, support, requested, _catalog=catalog, include_catalog_effects=True)
                method = "mechanical_team_candidate"
        elif request.selection_policy and not request.example:
            mechanical_search = {"status": "insufficient_evidence", "reason": "explicit_ego_evidence_unavailable",
                                 "selected_index": 0, "mechanical_index": 0, "evaluated_candidates": 0}
        elif request.mechanical_active and request.example:
            active_selection = {"status": "insufficient_evidence", "reason": "fixed_example_roster",
                                "active_roster_changed": False, "comparisons": [], "skipped": []}
        elif request.mechanical_active:
            winner, active_selection = _active_candidate_comparisons(
                teams, report, support, available, catalog, by_id, fixed, stock, unavailable,
            )
            if winner:
                new_slugs = [row["source_slug"] for row in winner["roster"]["active"]]
                new_snapshots, deployed, names, new_observations = _build_observations(
                    catalog, new_slugs, support, include_observations=explain,
                )
                new_ego = (_catalog_ego_options(deployed, new_snapshots, new_observations, stock, profile, names)
                           if automatic_ego else None)
                new_support = assess_supports(catalog, by_id, new_slugs, bench, stock=stock) if support_evidence else None
                ego_changed = new_ego is not None and new_ego["selected"] != requested
                support_changed = new_support is not None and (
                    [row["identity"]["source_slug"] for row in new_support["support"]] != support
                )
                if ego_changed or support_changed:
                    active_selection["reason"] = "automatic_loadout_changes_comparison_context"
                else:
                    report, snapshots, observations, ego_recommendations = winner, new_snapshots, new_observations, new_ego
                    support_evidence = new_support
                    method = "mechanical_active_candidate"
                    active_selection.update(status="local_preference", active_roster_changed=True)
        roster = {row["source_slug"]: row for role in report["roster"].values() for row in role}
        sin = _sin_profile(report)
        for row in roster.values():
            row["fixed"] = row["id_code"] in fixed
        if unavailable and report["structure"]["ego_equipment_status"] != "invalid":
            report["structure"]["ego_equipment_status"] = "unknown"
        ego_sources = {
            slug: {"source_url": (review.get("snapshot") or {}).get("source_url")}
            for slug, review in report["ego"]["threadspin_evidence"].items()
        }
        if ego_recommendations is not None:
            for slot in ego_recommendations["slots"]:
                for option in [slot["selected"], *slot["alternatives"]]:
                    if option is not None and option["equipment_status"] == "valid":
                        ego_sources[option["source_slug"]] = {"source_url": option["source_url"]}
        ego_portraits = builder_details.ego_portrait_urls(ego_sources, analysis.ROOT)
        ego_reviews = {}
        for slug, review in report["ego"]["threadspin_evidence"].items():
            snapshot = review.get("snapshot") or {}
            checked = builder_details.demo_review("ego", slug, snapshot.get("source_url"),
                                                  snapshot.get("source_html_sha256"), analysis.ROOT)
            if checked:
                ego_reviews[slug] = checked
        response = {
            "selection_method": method, "fixed_identity_ids": fixed,
            "roster": report["roster"], "structure": report["structure"], "sin": sin,
            "passives": _passives(report, snapshots, sin, stock), "statuses": _status_interactions(report["poise"]),
            "ego": {**report["ego"], "requested_selections": requested, "unavailable_selections": unavailable,
                    "portrait_urls": ego_portraits, "field_reviews": ego_reviews},
            "evidence": report["evidence"], "blockers": report["blockers"],
            "catalog_status_evidence": report["catalog_status_evidence"],
            "identity_cards": builder_details.card_summaries(roster, snapshots, report["evidence"]["identities"]),
        }
        if active_selection is not None:
            response["active_selection"] = {**active_selection,
                                            "selected_active_identity_ids": [row["id_code"] for row in report["roster"]["active"]]}
        if mechanical_search is not None:
            response["mechanical_search"] = {**mechanical_search, "policy": request.selection_policy,
                                             "request_seconds": round(perf_counter() - started, 4)}
            response["team_mechanics"] = team_mechanics
        if support_evidence is not None:
            response["support_evidence"] = support_evidence
            response["ego"]["selection_method"] = "catalog_affinity_options" if automatic_ego else "explicit"
        if ego_recommendations is not None:
            response["ego"].setdefault("selection_method", "catalog_affinity_options")
            response["ego"]["recommendation_policy"] = "mechanical_evidence_by_slot"
            response["ego"]["slot_recommendations"] = ego_recommendations["slots"]
        if explain:
            response["identity_recommendations"] = identity_explanations(
                report["roster"], observations, support_evidence, response["statuses"],
                _identity_alternatives(catalog, by_id, roster), set(fixed),
            )
        return response
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.get("/controls")
def control_compositions() -> dict:
    catalog, _ = _catalog_for_builder()
    return control_builds(catalog)


@router.post("/reserve")
def compare_reserves(request: ReserveRequest) -> dict:
    try:
        catalog, by_id = _catalog_for_builder()
        return reserve_scenario(catalog, *(
            _slugs(ids, by_id) for ids in (request.active_identity_ids, request.support_identity_ids,
                                          request.outgoing_identity_ids, request.incoming_identity_ids)
        ))
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/support-comparison")
def support_comparison(request: SupportComparisonRequest) -> dict:
    try:
        catalog, by_id = _catalog_for_builder()
        return compare_support_option(
            catalog, _slugs(request.active_identity_ids, by_id), _slugs(request.support_identity_ids, by_id),
            *_slugs([request.outgoing_identity_id, request.incoming_identity_id], by_id),
            stock=_owned_stock(request.owned_resources),
        )
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/compare")
def compare_mechanical_team(request: ReplacementRequest) -> dict:
    try:
        catalog, by_id = _catalog_for_builder()
        if not set(request.fixed_identity_ids).issubset(request.active_identity_ids):
            raise ValueError("Fixed Identities must be in the active roster")
        if request.outgoing_identity_id in request.fixed_identity_ids:
            raise ValueError("A fixed Identity cannot be replaced")
        if request.outgoing_identity_id == request.incoming_identity_id:
            raise ValueError("Choose a different Identity for comparison")
        outgoing, incoming = _slugs([request.outgoing_identity_id, request.incoming_identity_id], by_id)
        if sinner_name_key(catalog.resolve(outgoing)[1]["sinner"]) != sinner_name_key(catalog.resolve(incoming)[1]["sinner"]):
            raise ValueError("Replacement Identity must belong to the same Sinner")
        _, available, unavailable = _ego_inputs(request.ego_selections)
        result = analysis.compare_identity_replacement(
            _slugs(request.active_identity_ids, by_id), _slugs(request.support_identity_ids, by_id),
            available, outgoing, incoming, _catalog=catalog,
            include_mechanical_comparison=True, owned_resources=_owned_stock(request.owned_resources),
            unavailable_ego=bool(unavailable),
        )
        if unavailable:
            for structure in result["structure"].values():
                if structure["ego_equipment_status"] != "invalid":
                    structure["ego_equipment_status"] = "unknown"
        for direction, slug in (("before", outgoing), ("after", incoming)):
            fields = result["evidence"]["identities"][slug]["fields"]
            skills = result["sin"]["substituted_skill_sources"][direction]["skills"]
            for index, skill in enumerate(skills):
                skill["verified_target"] = _verified_slot(fields, index)
        return {**result, "unavailable_ego_selections": unavailable}
    except (ValueError, KeyError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
