"""Choose E.G.O. within equipment slots using evidence and explicit tradeoffs."""

from collections import defaultdict
from csv import DictReader
import json
from pathlib import Path

from src.data_import.ego_threadspin_evidence import load_threadspin_iv_review
from src.mechanics.recommendation_evidence import describe_effect, ego_effects
from src.recommender.ego_recommender import EGO_GRADES, assess_ego_equipment, assess_ego_resource_coverage
from src.recommender.team_sin_profile import sinner_name_key


LOCAL_REVIEW = Path("data/interim/ego_mechanic_evidence/run_20261125_builder/review.json")


def read_ego_candidate(entry, registry, catalog):
    """Read a catalog-matched snapshot through the existing provenance validator."""
    slug = entry["source_slug"]
    if not slug or slug in {".", ".."} or any(mark in slug for mark in "/\\:"):
        return None
    try:
        return load_threadspin_iv_review(registry, catalog_path=catalog, source_slug=slug)["records"][slug]["staging"]
    except (FileNotFoundError, ValueError):
        return None


def resource_evidence(report, roster, stock, checked):
    ego = report["ego"]
    cost = ego["resource_cost"]
    documented = checked.get("sin_cost", {})
    stock = {sin.casefold(): amount for sin, amount in stock.items()}
    sources = {}
    deficits = {}
    missing = []
    for sin, required in (cost or {}).items():
        sources[sin] = [
            {"identity_id": roster[item["slug"]]["id_code"], "identity_name": roster[item["slug"]]["name"],
             "slots": [skill["slot"] for skill in item["skills"] if skill["sin"] == sin]}
            for item in report["team"]["identities"] if any(skill["sin"] == sin for skill in item["skills"])
        ]
        if sin not in stock:
            missing.append(sin)
        elif stock[sin] < required:
            deficits[sin] = required - stock[sin]
    cost_status = "unknown" if cost is None else "confirmed" if documented.get("value") == cost else "candidate"
    payment = "insufficient" if deficits else "unknown" if not cost or missing else "sufficient_for_single_use"
    sp = sp_cost_evidence(ego, checked)
    return {"sin_cost": cost, "cost_status": cost_status, "cost_source_url": documented.get("source_url"),
            "owned_stock": stock or None, "payment_status": payment, "deficits": deficits, "missing_stock": missing,
            "potential_generation": {"scope": "active_s1_s3", "coverage": report["required_sin_coverage"], "sources": sources,
                                     "amount_per_turn": None},
            "sp": {**sp, "current": None}, "payment_scope": "single_displayed_cost"}


def sp_cost_evidence(ego, checked, *, mode_reference=None):
    display = ego.get("sanity_display") or {}
    sanity = checked.get("sp_cost", {})
    sp = {}
    for mode, field in (("awakening", "first_value"), ("corrosion", "second_value")):
        observed = display.get(field)
        crosscheck = sanity.get(mode)
        status = "unknown"
        if observed is not None and crosscheck is not None:
            status = "confirmed" if observed == crosscheck else "conflict"
        sp[mode] = {"cost": crosscheck if status == "confirmed" else None, "status": status,
                    "source_display": observed, "independent_value": crosscheck, "source_url": sanity.get("source_url")}
        if mode_reference and (value := mode_reference.get(mode)) is not None:
            sp[mode]["mode_source"] = mode_reference["source"]
            if value.isdigit():
                cost = int(value)
                matched = crosscheck is None or cost == crosscheck
                sp[mode].update(cost=cost if matched else None, status="source_mode" if matched else "conflict",
                                mode_index_value=cost)
            elif value == "N/A" and mode == "corrosion" and observed is None:
                sp[mode].update(cost=None, status="not_applicable")
    return sp


def _capabilities(option, with_evidence=False):
    linked = set()
    confirmed = set()
    for row in option["mechanical"]["effects"]:
        effect = row["effect"]
        interaction = row["interaction"]
        if (effect["source_group"] not in {"awakening", "passive"} or effect["other_value_unit"] == "loss"
                or effect["effect_type"] == "consume"):
            continue
        if effect["effect_type"] in {"prevent_count_loss", "amplify_application", "conditional_benefit"} and not interaction["partners"]:
            continue
        if effect["mechanic"] == "Critical Hit" and not interaction["partners"]:
            continue
        action = (effect["effect_type"], effect["mechanic"], effect["recipient"], effect["recipient_selector"],
                  effect["source_group"], effect["trigger"], effect["other_value_unit"],
                  effect["count_delta"], effect["potency_delta"], effect["other_value"],
                  tuple(sorted(json.dumps(condition, sort_keys=True) for condition in effect["conditions"])))
        linked.add(action)
        if effect["mechanics_verified"]:
            confirmed.add(action)
    return (linked, confirmed) if with_evidence else linked


def _profile_match(option, profile):
    return any(row["effect"]["mechanic"].casefold() == profile and row["interaction"]["partners"]
               and row["effect"]["effect_type"] in {"apply", "gain", "prevent_count_loss", "amplify_application", "conditional_benefit"}
               and row["interaction"]["target"] != "random"
               and row["effect"]["source_group"] in {"awakening", "passive"}
               for row in option["mechanical"]["effects"])


def _declared_tradeoffs(option):
    return {effect["source_text"] for row in option["mechanical"]["effects"] if (effect := row["effect"])
            and effect["source_group"] in {"awakening", "passive"}
            and (effect["effect_type"] == "consume" or effect["other_value_unit"] == "loss")}


def _dominates(left, right):
    left_roles, left_confirmed = _capabilities(left, with_evidence=True)
    right_roles, right_confirmed = _capabilities(right, with_evidence=True)
    if not (left_roles >= right_roles and left_confirmed >= right_confirmed):
        return False
    if not _declared_tradeoffs(left) <= _declared_tradeoffs(right):
        return False
    if left_confirmed > right_confirmed:
        return True
    if left_roles != right_roles:
        return False
    lhs, rhs = left["resources"], right["resources"]
    return (lhs["cost_status"] == rhs["cost_status"] == "confirmed"
            and lhs["payment_status"] == "sufficient_for_single_use" and rhs["payment_status"] == "insufficient")


def choose_slot(options, profile):
    """Return one supported choice or leave tradeoffs visible without a winner."""
    eligible = [item for item in options if item["equipment_status"] == "valid" and _capabilities(item)]
    relevant = [item for item in eligible if _profile_match(item, profile.casefold())]
    pool = relevant or eligible
    frontier = [item for item in pool if not any(other is not item and _dominates(other, item) for other in pool)]
    if len(frontier) == 1:
        reason = "matched_team_mechanics" if relevant else "supported_slot_role"
        return frontier[0]["source_slug"], reason
    return None, "unresolved_tradeoff" if frontier else "insufficient_evidence"


def recommendations(*, root, catalog_path, registry_path, active, snapshots, observations, stock, profile,
                    named_statuses=(), reviewed_cost=None):
    if not catalog_path.is_file():
        return {"slots": [], "selected": []}
    review_path = root / LOCAL_REVIEW
    clauses = json.loads(review_path.read_bytes()) if review_path.is_file() else {}
    active_by_owner = {sinner_name_key(row["sinner"]): row for row in active}
    roster = {row["source_slug"]: row for row in active}
    sinners_by_slug = {slug: row["sinner"] for slug, row in roster.items()}
    groups = defaultdict(list)
    with catalog_path.open(encoding="utf-8-sig", newline="") as stream:
        entries = list(DictReader(stream))
    for entry in entries:
        owner = active_by_owner.get(sinner_name_key(entry["sinner"]))
        grade = entry["grade"]
        if owner is None or grade not in EGO_GRADES:
            continue
        slug = entry["source_slug"]
        record = read_ego_candidate(entry, registry_path, catalog_path)
        effects = []
        equipment = {"status": "unknown", "violations": [], "unknown": ["local_ego_evidence_unavailable"]}
        candidate_review = {}
        if record is not None:
            request = {"sinner": owner["sinner"], "slot": grade, "ego_record": record}
            equipment = assess_ego_equipment([request], active_sinners_by_slug=sinners_by_slug)["assignments"][0]
            parsed = record["parsed"]
            digest = parsed["source_html_sha256"]
            pinned = clauses.get(slug, {})
            if pinned.get("source_html_sha256") == digest:
                candidate_review = pinned.copy()
            if "sin_cost" not in candidate_review and reviewed_cost:
                if cost_review := reviewed_cost(slug, entry["source_url"], digest):
                    candidate_review["sin_cost"] = cost_review
            effects = [describe_effect(item, owner, observations, active)
                       for item in ego_effects({**parsed, "source_slug": slug}, candidate_review, named_statuses)]
        resource_report = assess_ego_resource_coverage(snapshots, record or {}, active_sinners_by_slug=sinners_by_slug)
        groups[owner["id_code"], grade].append({
            "source_slug": slug, "name": entry["display_name"], "sinner": owner["sinner"], "slot": grade,
            "identity_id": owner["id_code"], "identity_name": owner["name"], "source_url": entry["source_url"],
            "equipment_status": equipment["status"], "equipment_issues": equipment["violations"] + equipment["unknown"],
            "mechanical": {"effects": effects, "profile_match": False},
            "resources": resource_evidence(resource_report, roster, stock, candidate_review),
            "use": {"awakening": (record or {}).get("parsed", {}).get("awakening", {}).get("extraction_status"),
                    "corrosion": (record or {}).get("parsed", {}).get("corrosion", {}).get("extraction_status"),
                    "effect_activation": "unknown", "collection_ownership": "unknown"},
        })
    slots = []
    selected = []
    for owner in active:
        for grade in EGO_GRADES:
            options = groups.get((owner["id_code"], grade))
            if not options:
                continue
            for option in options:
                option["mechanical"]["profile_match"] = _profile_match(option, profile.casefold())
            picked, reason = choose_slot(options, profile)
            chosen = next((item for item in options if item["source_slug"] == picked), None)
            if chosen is not None:
                selected.append({"sinner": chosen["sinner"], "source_slug": picked, "slot": grade})
            slots.append({"sinner": owner["sinner"], "identity_id": owner["id_code"], "identity_name": owner["name"],
                          "slot": grade, "selected": chosen, "selection_reason": reason,
                          "alternatives": [item for item in options if item["source_slug"] != picked]})
    return {"slots": slots, "selected": selected}
