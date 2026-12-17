"""
Assess numeric Support Passive effects independently
from resource compatibility.

The compatibility score is a heuristic, NOT an
activation probability.

This module does not modify team rankings.
"""

import math
from collections import Counter
from dataclasses import dataclass, replace

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.poise_candidate_adapter import (
    adapt_poise_candidate,
    describe_poise_support_rule,
    extract_activation_limit,
    extract_nightly_stroll_potency_bonus,
    inspect_poise_skill_gains,
)
from src.recommender.support_activation import evaluate_support_activation
from src.recommender.support_effect_schema import (
    SupportEffectSpec,
)

from src.recommender.support_effect_evaluator import (
    evaluate_support_effect,
)


def assess_support_effect(
    spec: SupportEffectSpec | None,
    compatibility_score: float | None,
    variables: dict[str, int],
    conditions: dict[str, bool],
) -> dict:
    """
    Return separate compatibility and effect assessments.

    Status values:
        evaluated   - numeric effect calculated
        unknown     - required context is missing
        unsupported - no supported formula available

    utility_score remains None until a validated
    cross-mechanic utility model is developed.
    """

    if compatibility_score is not None:
        if (
            isinstance(compatibility_score, bool)
            or not isinstance(
                compatibility_score,
                (int, float),
            )
            or not math.isfinite(compatibility_score)
            or not 0.0 <= compatibility_score <= 1.0
        ):
            raise ValueError(
                "compatibility_score must be a finite "
                "number between 0 and 1, or None"
            )

    if spec is not None and not isinstance(
        spec, SupportEffectSpec
    ):
        raise TypeError(
            "spec must be SupportEffectSpec or None"
        )

    if not isinstance(variables, dict):
        raise TypeError(
            "variables must be a dictionary"
        )

    if not isinstance(conditions, dict):
        raise TypeError(
            "conditions must be a dictionary"
        )

    result = {
        "compatibility_score": compatibility_score,
        "effect_status": "unsupported",
        "effect_tag": None,
        "effect_value": None,
        "effect_unit": None,
        "utility_score": None,
    }

    if spec is None:
        return result

    result["effect_tag"] = spec.effect_tag
    result["effect_unit"] = spec.unit

    # An unknown input must not be silently treated
    # as a satisfied or unsatisfied activation condition.
    missing_variable = spec.variable not in variables

    missing_conditions = [
        name
        for name in spec.required_conditions
        if name not in conditions
    ]

    if missing_variable or missing_conditions:
        result["effect_status"] = "unknown"
        return result

    try:
        value = evaluate_support_effect(
            spec=spec,
            variables=variables,
            conditions=conditions,
        )
    except ValueError as exc:
        message = str(exc)

        # Unsupported formulas are different from
        # missing battle-context information.
        if message.startswith(
            "Unsupported effect specification:"
        ):
            return result

        # Invalid supplied values should not be
        # hidden as ordinary missing information.
        raise

    result["effect_status"] = "evaluated"
    result["effect_value"] = value

    return result


@dataclass(frozen=True)
class PoiseSupportContext:
    """Inputs for a single prospective Poise Potency event.

    Provide all active allies at target selection, keyed by Identity slug.
    A potency of zero means the ally is known to have no Poise.
    Deployment order, when supplied, runs from earliest to latest.
    A gain of zero means no own Skill or Coin Potency gain occurred.
    Count previous activations in the applicable limit window.
    Use None for unknown inputs, including an unknown applicable count.
    """

    ally_poise_potency: dict[str, int | None] | None = None
    deployment_order: tuple[str, ...] | None = None
    own_skill_or_coin_potency_gain: int | None = None
    activations_in_limit_window: int | None = None

    def __post_init__(self) -> None:
        counts = (
            *(self.ally_poise_potency or {}).values(),
            self.own_skill_or_coin_potency_gain,
            self.activations_in_limit_window,
        )
        if any(
            type(value) is not int or value < 0
            for value in counts
            if value is not None
        ):
            raise ValueError("Poise and activation counts must be nonnegative integers")


def _is_nightly_stroll_target(
    recipient_slug: str,
    potencies: dict[str, int | None],
    deployment_order: tuple[str, ...] | None,
) -> bool | None:
    potency = potencies.get(recipient_slug)
    if potency is None:
        return None
    if potency == 0:
        return False

    if any(value is not None and 0 < value < potency for value in potencies.values()):
        return False

    # The passive excludes a recipient with no Poise. Its text leaves
    # open whether zero-Poise allies are filtered before target selection.
    if any(value in (None, 0) for value in potencies.values()):
        return None

    tied = {slug for slug, value in potencies.items() if value == potency}
    if len(tied) == 1:
        return True
    if deployment_order is None or not tied.issubset(deployment_order):
        return None

    # Apply the general passive tiebreaker from wiki.gg/wiki/Battles
    # as a candidate rule for Nightly Stroll.
    return next(slug for slug in deployment_order if slug in tied) == recipient_slug


def _nightly_stroll_checks(
    recipient_slug: str,
    context: PoiseSupportContext,
    activation_limit: dict | None,
) -> dict[str, bool | None]:
    potencies = context.ally_poise_potency or {}
    potency = potencies.get(recipient_slug)
    gain = context.own_skill_or_coin_potency_gain
    activation_count = context.activations_in_limit_window
    return {
        "recipient_has_poise": None if potency is None else potency > 0,
        "recipient_selected": _is_nightly_stroll_target(
            recipient_slug, potencies, context.deployment_order
        ),
        "own_skill_or_coin_potency_gain_occurred": None if gain is None else gain > 0,
        "activation_limit_available": (
            None
            if activation_limit is None or activation_count is None
            else activation_count < activation_limit["max_activations"]
        ),
    }


def _assess_poise_resources(
    effect: MechanicEffect | None,
    owned_resources: dict[str, int | None] | None,
) -> dict:
    requirements = [
        {"sin": condition["sin"].capitalize(), "amount": condition["required_amount"]}
        for condition in (effect.conditions if effect is not None else ())
        if condition["condition_type"] == "sin_resources_owned"
    ]
    known_resources = None
    if len(requirements) == 1 and owned_resources is not None:
        sin = requirements[0]["sin"]
        amount = owned_resources.get(sin)
        if amount is not None:
            known_resources = {sin: amount}

    return evaluate_support_activation(
        requirements=requirements,
        activation_type="owned",
        logical_operator="single",
        owned_resources=known_resources,
    )


def assess_poise_support_pair(
    active_candidate: dict,
    support_candidate: dict,
    owned_resources: dict[str, int | None] | None = None,
    *,
    context: PoiseSupportContext | None = None,
    support_requirement_candidate: dict | None = None,
) -> dict:
    """Assess Owned and calculate a supported bonus with sufficient context.

    Resource keys use the activation evaluator's Sin names, such as Pride.
    A separate requirement clause can supply missing resource conditions
    when it belongs to the same passive component.
    The caller supplies the battle state and the event for the active skill.
    With sufficient context, effect_value is the additional Poise Potency
    for that scenario under the candidate rule.
    """
    active_effect = adapt_poise_candidate(active_candidate)
    support_effect = adapt_poise_candidate(support_candidate)
    requirement_effect = support_effect
    if support_requirement_candidate is not None:
        requirement_effect = adapt_poise_candidate(support_requirement_candidate)
        if (
            support_effect.source_entity_type != "identity_passive"
            or requirement_effect.source_entity_type != "identity_passive"
            or requirement_effect.source_component_key != support_effect.source_component_key
            or (
                requirement_effect.source_snapshot_sha256
                and support_effect.source_snapshot_sha256
                and requirement_effect.source_snapshot_sha256 != support_effect.source_snapshot_sha256
            )
        ):
            raise ValueError("Requirement must belong to the same passive source")
        if support_effect.conditions:
            raise ValueError("Support effect already has a resource requirement")

    resource_activation = _assess_poise_resources(requirement_effect, owned_resources)
    activation_limit = extract_activation_limit(support_effect.source_text)
    result = {
        "active_effect": active_effect.to_dict(),
        "support_effect": support_effect.to_dict(),
        "resource_activation": resource_activation,
        "activation_limit": activation_limit,
        "effect_status": "unknown",
        "effect_value": None,
        "effect_unit": None,
        "effect_reason": (
            "missing_battle_context" if context is None else "unsupported_effect_rule"
        ),
    }
    if support_requirement_candidate is not None:
        result["resource_requirement_effect"] = requirement_effect.to_dict()

    if (
        context is None
        or active_effect.source_entity_type not in {"identity_skill", "identity_defense_skill"}
        or support_effect.source_entity_type != "identity_passive"
        or support_effect.effect_type != "gain_amplification"
    ):
        return result

    checks = {
        "owned_requirement_met": {"active": True, "inactive": False}.get(
            resource_activation["status"]
        ),
    }
    result["condition_checks"] = checks

    bonus = extract_nightly_stroll_potency_bonus(support_effect.source_text)
    if bonus is None:
        return result

    result["effect_unit"] = "poise_potency"
    recipient_slug = active_effect.source_component_key.split(":", 1)[0]
    checks.update(_nightly_stroll_checks(recipient_slug, context, activation_limit))

    if False in checks.values():
        result["effect_status"] = "inactive_candidate"
        result["effect_value"] = 0
        result["effect_reason"] = "condition_not_met"
    elif all(checks.values()):
        result["effect_status"] = "evaluated_candidate"
        result["effect_value"] = bonus
        result["effect_reason"] = "conditions_met"
    else:
        result["effect_reason"] = "unknown_conditions"

    return result


@dataclass(frozen=True)
class PoiseSupportInteraction:
    """Candidate clauses and optional event context for one requested pair."""

    active_candidate: dict
    support_candidate: dict
    context: PoiseSupportContext | None = None
    support_requirement_candidate: dict | None = None


def _validate_poise_roster(
    active_sinners_by_slug: dict[str, str],
    support_sinners_by_slug: dict[str, str],
) -> None:
    if active_sinners_by_slug.keys() & support_sinners_by_slug.keys():
        raise ValueError("An Identity cannot be both active and support")
    names = (*active_sinners_by_slug.values(), *support_sinners_by_slug.values())
    if any(not isinstance(name, str) or not name.strip() for name in names):
        raise ValueError("The roster must use known Sinners")
    if len({name.strip().casefold() for name in names}) != len(names):
        raise ValueError("The roster must use distinct known Sinners")


def assess_poise_support_interactions(
    interactions: list[PoiseSupportInteraction],
    *,
    active_sinners_by_slug: dict[str, str],
    support_sinners_by_slug: dict[str, str],
    owned_resources: dict[str, int | None] | None = None,
) -> dict:
    """Report pair evidence for an explicitly supplied roster or subset.

    Roster keys are LimbusDeck Identity slugs and values are canonical
    Sinner names. Owned resources are shared by the supplied scenarios.
    Each effect describes its own event. The report counts statuses and
    leaves the verified total undefined until stacking rules are established.
    """
    _validate_poise_roster(active_sinners_by_slug, support_sinners_by_slug)

    results = []
    for interaction in interactions:
        active = interaction.active_candidate
        support = interaction.support_candidate
        active_slug = active["source_component_key"].split(":", 1)[0]
        support_slug = support["source_component_key"].split(":", 1)[0]
        if active_slug not in active_sinners_by_slug or support_slug not in support_sinners_by_slug:
            raise ValueError("Each pair must match the active and support roster roles")
        if (
            active.get("source_group") not in {"skills", "defense_skills"}
            or support.get("source_group") != "passives"
        ):
            raise ValueError("Each pair must provide an active skill and a support passive")
        passive_name = support.get("component_name")
        if not isinstance(passive_name, str) or not passive_name.strip():
            raise ValueError("Support candidate must provide its passive name")
        combat_header = f"combat {passive_name.strip().casefold()}"
        for clause in (support, interaction.support_requirement_candidate):
            if clause is not None:
                clause_text = clause["raw_clause_text"].strip().casefold()
                if clause_text == combat_header or clause_text.startswith(combat_header + " "):
                    raise ValueError("A combat passive cannot be assessed as support")

        context = interaction.context
        if context is not None:
            order = context.deployment_order or ()
            potencies = context.ally_poise_potency or {}
            if len(order) != len(set(order)) or (
                set(order) | potencies.keys()
            ) - active_sinners_by_slug.keys():
                raise ValueError("Battle context must reference distinct active Identity slugs")
            if context.ally_poise_potency is not None:
                context = replace(
                    context,
                    ally_poise_potency={
                        slug: potencies.get(slug) for slug in active_sinners_by_slug
                    },
                )

        pair = assess_poise_support_pair(
            active,
            support,
            owned_resources,
            context=context,
            support_requirement_candidate=interaction.support_requirement_candidate,
        )
        checks = pair.get("condition_checks", {})
        unknown = [name for name, met in checks.items() if met is None]
        resource = pair["resource_activation"]
        if resource["status"] == "unknown" and "owned_requirement_met" not in checks:
            unknown.append("owned_requirement_met")
        unresolved = {
            "missing_battle_context": "battle_context",
            "unsupported_effect_rule": "effect_rule",
        }.get(pair["effect_reason"])
        if unresolved is not None:
            unknown.append(unresolved)

        provenance = {
            "active_effect": pair["active_effect"],
            "support_effect": pair["support_effect"],
        }
        if "resource_requirement_effect" in pair:
            provenance["resource_requirement_effect"] = pair["resource_requirement_effect"]

        results.append({
            "support_identity": {"slug": support_slug, "sinner": support_sinners_by_slug[support_slug]},
            "recipient_identity": {"slug": active_slug, "sinner": active_sinners_by_slug[active_slug]},
            "passive_name": passive_name,
            "mechanic": pair["support_effect"]["mechanic"],
            "effect_type": pair["support_effect"]["effect_type"],
            "resource_activation": resource,
            "condition_checks": checks,
            "unknown_conditions": unknown,
            "effect_status": pair["effect_status"],
            "effect_reason": pair["effect_reason"],
            "effect_value": pair["effect_value"],
            "effect_unit": pair["effect_unit"],
            "activation_limit": pair["activation_limit"],
            "provenance": provenance,
            "verification": {
                flag: all(effect[flag] for effect in provenance.values())
                for flag in ("mechanics_verified", "target_standard_verified")
            },
        })

    return {
        "interactions": results,
        "summary": {
            "resource_status_counts": dict(
                Counter(row["resource_activation"]["status"] for row in results)
            ),
            "effect_status_counts": dict(Counter(row["effect_status"] for row in results)),
            "verified_total": None,
            "aggregation_reason": "pair_effect_stacking_unverified",
        },
    }


def _snapshot_effect(
    snapshot: dict, slug: str, group: str, index: int, text: str, roles: list[str]
) -> MechanicEffect:
    return adapt_poise_candidate({
        "source_component_key": f"{slug}:{group}:{index}",
        "source_group": group,
        "clause_index": None,
        "raw_clause_text": text,
        "source_url": snapshot.get("source_url"),
        "source_snapshot_sha256": (snapshot.get("source_snapshot") or {}).get("sha256"),
        "source_standard": snapshot.get("source_standard"),
        "target_standard": snapshot.get("target_standard"),
        "candidate_roles": roles,
    })


def _known_description(text: object) -> bool:
    return isinstance(text, str) and text.strip().casefold() not in {
        "", "unknown", "unknown_from_source", "unknown from source",
        "n/a", "none", "null", "?",
    }


def _snapshot_poise_gains(slug: str, snapshot: dict) -> tuple[dict[str, list[dict]], bool]:
    """Scan the supplied skill texts, including defense and alternative cards."""
    evidence: dict[str, list[dict]] = {}
    text_complete = (
        not snapshot.get("collection_issues") and snapshot.get("status") != "needs_review"
    )
    for group, text_key in (("skills", "effects_text"), ("defense_skills", "text")):
        components = snapshot.get(group)
        if not isinstance(components, list) or not components:
            text_complete = False
            continue
        if group == "skills":
            slots = [
                component.get("slot") for component in components if isinstance(component, dict)
            ]
            text_complete = text_complete and len(components) == 3 and all(
                slot in slots for slot in (1, 2, 3)
            )

        for index, component in enumerate(components):
            text = component.get(text_key) if isinstance(component, dict) else None
            if not _known_description(text):
                text_complete = False
                continue
            gains, unresolved = inspect_poise_skill_gains(text)
            text_complete = text_complete and not unresolved
            if not gains:
                continue
            effect = _snapshot_effect(
                snapshot, slug, group, index, text, ["self_poise_skill_gain_candidate"]
            ).to_dict()
            for unit, fragments in gains.items():
                evidence.setdefault(unit, []).append({
                    "component_name": component.get("name"),
                    "gain_fragments": fragments,
                    "effect": effect,
                })
    return evidence, text_complete


def discover_poise_support_interactions(
    identity_snapshots: dict[str, dict],
    *,
    active_sinners_by_slug: dict[str, str],
    support_sinners_by_slug: dict[str, str],
    owned_resources: dict[str, int | None] | None = None,
) -> dict:
    """Discover candidate links from decoded LimbusDeck snapshots keyed by slug.

    Roster values are canonical Sinner names. Potential requires a matching
    skill gain in the source text. Owned activation is reported separately.
    Target selection in battle remains unknown. skill_gain_evidence_complete
    describes the scan of the supplied texts. The snapshot schema provides no
    verified coverage of every skill effect or linked skill for a negative
    conclusion about the Identity's capabilities.
    """
    _validate_poise_roster(active_sinners_by_slug, support_sinners_by_slug)
    active_evidence = {
        slug: _snapshot_poise_gains(slug, identity_snapshots.get(slug, {}))
        for slug in active_sinners_by_slug
    }

    results = []
    for support_slug, support_sinner in support_sinners_by_slug.items():
        snapshot = identity_snapshots.get(support_slug, {})
        passives = snapshot.get("passives")
        support_passives = [
            (index, passive)
            for index, passive in enumerate(passives if isinstance(passives, list) else ())
            if isinstance(passive, dict) and passive.get("type") == "support"
        ]
        for index, passive in support_passives or [(None, {})]:
            name = passive.get("name")
            text = passive.get("text")
            rule = describe_poise_support_rule(name, text) if _known_description(text) else None
            effect = (
                _snapshot_effect(
                    snapshot, support_slug, "passives", index, text,
                    ["ally_poise_gain_amplification"] if rule is not None else [],
                )
                if _known_description(text) else None
            )
            resources = _assess_poise_resources(effect, owned_resources)
            for active_slug, active_sinner in active_sinners_by_slug.items():
                gains, text_complete = active_evidence[active_slug]
                matches = gains.get(rule["required_gain_unit"], []) if rule is not None else []
                if rule is None:
                    status, reason = "unknown", "unsupported_or_missing_passive_rule"
                elif matches:
                    status, reason = "potential", "matching_skill_gain"
                elif not text_complete:
                    status, reason = "unknown", "skill_gain_evidence_incomplete"
                else:
                    status, reason = "unknown", "skill_gain_coverage_unverified"

                results.append({
                    "support_identity": {"slug": support_slug, "sinner": support_sinner},
                    "recipient_identity": {"slug": active_slug, "sinner": active_sinner},
                    "passive_name": name,
                    "status": status,
                    "reason": reason,
                    "rule": rule,
                    "known_skill_gain_units": sorted(gains),
                    "skill_gain_evidence_complete": text_complete,
                    "resource_activation": resources,
                    "recipient_selection": "unknown",
                    "provenance": {
                        "active_snapshot": identity_snapshots.get(active_slug, {}).get("source_snapshot"),
                        "support_snapshot": snapshot.get("source_snapshot"),
                        "support_effect": effect.to_dict() if effect is not None else None,
                        "matching_skill_effects": matches,
                    },
                })

    return {
        "interactions": results,
        "status_counts": dict(Counter(row["status"] for row in results)),
    }


def build_poise_support_team_features(
    identity_snapshots: dict[str, dict],
    *,
    active_sinners_by_slug: dict[str, str],
    support_sinners_by_slug: dict[str, str],
    owned_resources: dict[str, int | None] | None = None,
) -> dict:
    """Count documented support links for the supplied roster or subset.

    Each discovery row counts once (one recipient and support passive, or
    one unresolved support entry per recipient). The unknown fraction uses
    all such rows and is None for an empty report. The vector describes
    evidence of possible interactions. Battle activation stays in the rows.

    Verified links require both verification flags on the support effect
    and every matching skill effect. Sin requirements are keyed by source
    component. Missing resource conditions are represented by None.
    """
    discovery = discover_poise_support_interactions(
        identity_snapshots,
        active_sinners_by_slug=active_sinners_by_slug,
        support_sinners_by_slug=support_sinners_by_slug,
        owned_resources=owned_resources,
    )
    interactions = discovery["interactions"]
    status_counts = discovery["status_counts"]
    potential_by_unit = Counter()
    verification_counts = Counter()
    interaction_types = set()
    sin_requirements = {}

    for row in interactions:
        provenance = row["provenance"]
        support_effect = provenance["support_effect"]
        if support_effect is not None:
            component_key = support_effect["source_component_key"]
            if component_key not in sin_requirements:
                sin_requirements[component_key] = {
                    "support_identity": row["support_identity"],
                    "passive_name": row["passive_name"],
                    "conditions_status": support_effect["conditions_status"],
                    "conditions": [
                        condition for condition in support_effect["conditions"]
                        if condition["condition_type"] in {"sin_resources_owned", "sin_resonance"}
                    ] or None,
                }

        row["verification_status"] = None
        if row["status"] == "potential":
            unit = row["rule"]["required_gain_unit"]
            potential_by_unit[unit] += 1
            interaction_types.add((support_effect["mechanic"], support_effect["effect_type"], unit))
            effects = (
                support_effect,
                *(skill["effect"] for skill in provenance["matching_skill_effects"]),
            )
            verified = all(
                effect["mechanics_verified"] and effect["target_standard_verified"]
                for effect in effects
            )
            status = "verified" if verified else "candidate"
            row["verification_status"] = status
            verification_counts[status] += 1

    total = len(interactions)
    unknown = status_counts.get("unknown", 0)
    return {
        "features": {
            "potential_poise_potency_interactions": potential_by_unit["poise_potency"],
            "potential_poise_count_interactions": potential_by_unit["poise_count"],
            "unknown_interactions": unknown,
            "not_applicable_interactions": status_counts.get("not_applicable", 0),
            "verified_potential_interactions": verification_counts["verified"],
            "candidate_potential_interactions": verification_counts["candidate"],
            "evaluated_interactions": total,
            "unknown_interaction_fraction": unknown / total if total else None,
        },
        "available_interaction_types": [
            {"mechanic": mechanic, "effect_type": effect_type, "gain_unit": unit}
            for mechanic, effect_type, unit in sorted(interaction_types)
        ],
        "sin_requirements": sin_requirements,
        "interactions": interactions,
    }
