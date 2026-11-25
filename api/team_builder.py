"""Adapt the local 7+5 evidence reports for the team builder."""

from collections import Counter
from dataclasses import replace
import json
import re
from typing import Annotated

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, StrictInt

from api import builder_details
from src.mechanics.ego_selection import recommendations as recommend_ego_slots
from src.mechanics.recommendation_evidence import identity_effects, identity_explanations
from src.recommender import team_mechanical_analysis as analysis
from src.recommender.combinatorial_optimizer import optimize_build
from src.recommender.ego_recommender import normalize_sin_name
from src.recommender.sin_resource_estimator import SINS
from src.recommender.support_team_evidence import (
    _status_data, assess_supports, compare_support_option, control_builds, observe_passive_requirement, reserve_scenario,
)
from src.recommender.team_sin_profile import sinner_name_key


router = APIRouter(prefix="/builder", tags=["team builder"])
Stock = dict[str, Annotated[StrictInt, Field(ge=0)]]
SIN_KEYS = tuple(sin.lower() for sin in SINS)
ABSOLUTE_RESONANCE = re.compile(r"\b(?:Absolute Resonance|A-Reson\.?|A-Res\.?)(?!\w)", re.IGNORECASE)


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
    mechanical_support: bool = False
    mechanical_ego: bool = False


class ReplacementRequest(BaseModel):
    active_identity_ids: list[str] = Field(min_length=7, max_length=7)
    support_identity_ids: list[str] = Field(min_length=5, max_length=5)
    fixed_identity_ids: list[str] = Field(default_factory=list, max_length=7)
    ego_selections: list[EgoSelection] = Field(default_factory=list, max_length=35)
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
    try:
        catalog, by_id = _catalog_for_builder()
        fixed = request.fixed_identity_ids
        stock = _owned_stock(request.owned_resources)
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
            teams = optimize_build(request.profile_id, team_size=7, top_teams=1, include_ego=False,
                                   fixed_identity_ids=fixed)
            if not teams:
                raise ValueError("No active roster found for this profile")
            ids = [member.id_code for member in teams[0].member_details]
            if len(ids) != 7 or not set(fixed).issubset(ids):
                raise ValueError("Could not build a full active roster preserving fixed Identities")
            active = _slugs(ids, by_id)
            support = _bench(catalog, active)
            selections = request.ego_selections or []
            method = "legacy_active_candidate_with_lcb_support"
            if request.mechanical_support:
                support_evidence = assess_supports(catalog, by_id, active, support, stock=stock)
                support = [row["identity"]["source_slug"] for row in support_evidence["support"]]
                method = "legacy_active_candidate_with_mechanical_support"
        roster = analysis._identity_roster(catalog, active, support)
        registry = json.loads((analysis.ROOT / analysis.IDENTITY_EVIDENCE).read_bytes())
        snapshots, _ = analysis._identity_inputs(analysis.ROOT, roster, registry)
        observations = []
        ego_recommendations = None
        if automatic_ego or request.mechanical_support or request.mechanical_ego:
            names = tuple(row["name"] for row in _status_data(analysis.ROOT)["records"])
            active_roster = [roster[slug] for slug in active]
            observations = identity_effects(active_roster, snapshots, names)
            if automatic_ego:
                profile = "poise" if request.example else request.profile_id
                ego_recommendations = _catalog_ego_options(active_roster, snapshots, observations, stock, profile, names)
                selections = [EgoSelection(**item) for item in ego_recommendations["selected"]]
        requested, available, unavailable = _ego_inputs(selections)
        report = analysis.analyze_team(active, support, available, _catalog=catalog)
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
            "identity_cards": builder_details.card_summaries(roster, snapshots, report["evidence"]["identities"]),
        }
        if support_evidence is not None:
            response["support_evidence"] = support_evidence
            response["ego"]["selection_method"] = "catalog_affinity_options" if automatic_ego else "explicit"
        if ego_recommendations is not None:
            response["ego"].setdefault("selection_method", "catalog_affinity_options")
            response["ego"]["recommendation_policy"] = "mechanical_evidence_by_slot"
            response["ego"]["slot_recommendations"] = ego_recommendations["slots"]
        if automatic_ego or request.mechanical_support or request.mechanical_ego:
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
