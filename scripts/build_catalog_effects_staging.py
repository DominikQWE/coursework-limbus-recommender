"""Audit the existing local corpus and publish incremental MechanicEffect rows."""

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import unquote
from uuid import uuid4

from src.data_import.limbusdeck_parser import (
    catalog_detail_fields, catalog_name_key, current_catalog_skill_stats, labeled_effect_rows,
    current_passive_record, identity_passive_articles, identity_passive_bodies, level65_calculator_convention, linked_skill_numbers,
    numeric_skill_name_matches, parse_identity_html,
    read_limbusdeck_html, sparse_skill_stat_controls, visible_identity_form_skills, wiki_identity_skill_numbers, wiki_numeric_index,
)
from src.mechanics.catalog_components import (
    COIN_TYPE_LABELS, RESIDUAL_ACTION_REASONS, attach_component_rules, coin_kinds, complete_source_fragments, component_readiness,
    corroborated_passive_boundaries, ego_cost_adjustments,
    explicit_component_actions, interaction_role, load_component_staging, locate_fragment, missing_effect_reason, normalized,
    paired_application_evidence,
    passive_requirement, refine_component_effect, refine_passive_requirement, residual_fragment_reason, skill_relations,
    source_fragments, source_standard,
    usable_component_number,
)
from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.catalog_semantic_reviews import apply_reviews, index_reviews, reuse_exact_reviews
from src.mechanics.recommendation_evidence import (
    _component_effect_rows, _pinned_recipient_evidence, _segments, ammunition_component_evidence, ammunition_pattern,
    catalog_ammunition_evidence, catalog_execution_evidence, catalog_form_snapshots, component_effects, ego_effects,
    status_rule_dependencies, status_rule_sources, team_evidence,
)
from src.mechanics.scaling_effect_candidates import STATUS_DICTIONARY as STATUS_RUN, status_unit_evidence
from src.mechanics.poise_candidate_adapter import split_poise_candidate
from src.mechanics.skill_effect_candidates import COIN_BOUNDARY, CORE_STATUSES, FIXED_EFFECT_PREFIX


ROOT = Path(__file__).resolve().parents[1]
INTERIM = Path("data/interim")
IDENTITY_RUN = INTERIM / "limbusdeck_batch"
EGO_RUN = INTERIM / "limbusdeck_ego_staging/run_20261121T111321468698Z_n117"
BUILD_RUN = INTERIM / "build_examples/run_d3067f6bf86791b6/dataset.json"
POISE_RUN = INTERIM / "mechanic_effects_staging/run_20261201T094441Z_65d9421a/mechanic_effects.jsonl"
POISE_CANDIDATES = INTERIM / "poise_mechanics_candidates/run_20261121T134843Z_22bfeeb8/poise_candidates.jsonl"
IDENTITY_CLAUSES = INTERIM / "identity_effect_clauses_staging/run_20261121T130926Z_7c38f73b/audit.json"
IDENTITY_SEED = INTERIM / "identities_seed.csv"
IDENTITY_MAPPING = INTERIM / "limbusdeck_identity_mapping_registry.csv"
EGO_CATALOG = INTERIM / "limbusdeck_ego_catalog_current.csv"
IDENTITY_INDEX = Path("data/external/limbusdeck/limbusdeck_identities_raw.csv")
IDENTITY_REVIEW = INTERIM / "identity_target_evidence/pilot_660.json"
EGO_REVIEW = INTERIM / "ego_threadspin_evidence/pilot_658.json"
VIDEO_REVIEW = INTERIM / "battle_video_evidence/poise_video_review.json"
EGO_TIER_AUDIT = Path("docs/ego_threadspin_catalog_audit_657.md")
# Component-level exceptions documented in the tier audit for this pinned E.G.O. run.
EGO_TIER_EXCEPTIONS = {
    "92-faust": "other_tier_evidence",
    "lifetime-stew-don-quixote": "other_tier_evidence",
    "soda-ryoshu": "other_tier_evidence",
    "4th-match-flame-rodion": "mixed_or_conflicting",
    "4th-match-flame-ryoshu": "mixed_or_conflicting",
    "4th-match-flame-yi-sang": "mixed_or_conflicting",
    "lifetime-stew-sinclair": "mixed_or_conflicting",
}
OUTPUT = INTERIM / "mechanic_effects_staging"
PREVIOUS_RUN = OUTPUT / "run_catalog_39fed0ecc0f7a199"
PREVIOUS_SCALING_RUN = OUTPUT / "run_catalog_87a2b613bc63a4d3"
PREVIOUS_RESOURCE_RUN = OUTPUT / "run_catalog_687765347a285f77"
PREVIOUS_FIXED_RUN = OUTPUT / "run_catalog_214a025a3adfec9f"
PREVIOUS_COMPONENT_RUN = OUTPUT / "run_catalog_49a12076396135c5"
CRITICAL_COMPONENT_RUN = OUTPUT / "run_catalog_1758380479233937"
DEEP_COMPONENT_RUN = OUTPUT / "run_catalog_dd7797deb80baed9"
CONTEXT_COMPONENT_RUN = OUTPUT / "run_catalog_91e24afc18300b78"
DEPENDENT_COMPONENT_RUN = OUTPUT / "run_catalog_3e0abc28f26f4d01"
SEMANTIC_COMPONENT_RUN = OUTPUT / "run_catalog_f4b75b2114da921b"
SEMANTIC_COMPARISON_RUN = OUTPUT / "run_catalog_7cd7aae6be8da3e9"
SEMANTIC_REVIEWS = Path("data/review/catalog_component_semantics.jsonl")
CONTEXT_COIN_SOURCES = Path("data/interim/limbusdeck_control_evidence/run_20261204_context_coins")
IDENTITY_GROUPS = (
    ("skills", "identity_skill", "effects_text"),
    ("defense_skills", "identity_defense_skill", "text"),
    ("passives", "identity_passive", "text"),
)
EGO_GROUPS = (
    ("awakening", "ego_skill", "description_raw"),
    ("corrosion", "ego_skill", "description_raw"),
    ("alternative_skills", "ego_skill", "description_raw"),
    ("passive", "ego_passive", "description_raw"),
)
CLASS_CUES = {
    "gain": r"\bgains?\s+\+?\d+",
    "inflict": r"\binflicts?\s+\+?\d+",
    "apply": r"\bappl(?:y|ies)\s+\+?\d+",
    "consume": r"\b(?:consum(?:e|es)|spend|lose)\s+\+?\d+",
    "conditional_bonus": r"\b(?:if|when|while|at)\b.{0,160}\b(?:power|damage|atk weight|attack weight)\b",
    "threshold": r"\b(?:if|when|at)\b.{0,95}(?:\d+\+|\bat least\b|\bor more\b|\bmore than\b)",
    "scaling_bonus": r"\b(?:for every|for each|per each|equal to|proportional to)\b",
    "amplification": r"\b(?:additional|extra|more|double|triple)\b.{0,50}\b(?:count|potency)\b|\b(?:potency|count)\b.{0,35}\b(?:additional|extra|more)\b",
    "status_conversion": r"\b(?:convert|converts|conversion|entanglement)\b",
    "passive_trigger": r"\b(?:when|whenever|upon|turn start|turn end|combat start|combat end|attack end)\b",
    "ally_support": r"\ball(?:y|ied|ies)\b",
    "resource_interaction": r"\b(?:sin resources?|resonance|owned|e\.g\.o\.? resources?)\b",
    "skill_replacement": r"\b(?:replace|replaces|replacement)\b.{0,85}\bskill\b|\buse (?:'[^']+'|\"[^\"]+\") skill\b",
    "coordinated_status_amounts": (
        rf"\b(?:gain|inflict|apply|consume)\s+\+?\d+\s+(?:{'|'.join(CORE_STATUSES)})"
        rf"(?:\s+(?:count|potency))?\s+and\s+\+?\d+\s+(?:{'|'.join(CORE_STATUSES)})\s+(?:count|potency)\b"
    ),
}
CLASS_PATTERNS = {key: re.compile(pattern, re.I) for key, pattern in CLASS_CUES.items()}
FIXED_CUE = re.compile(
    r"(?:\b(?:At|has)\s+\d+\+.{0,100}\b(?:Power|damage|Atk Weight|Attack Weight)\s*(?:\+|$)"
    r"|\b(?:Apply|Give|Gain|Inflict|Grant)\s+\+?\d+\b.{0,160}\b(?:on|to)\s+"
    r"(?:self|(?:the |main )?target|all\b|\d+\b|(?:a|the) (?:random |other )?(?:ally|enemy)))", re.I,
)


def read_json(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def poise_counts(effects):
    counts = Counter()
    for effect in effects:
        counts["total"] += 1
        counts["unknown" if effect["effect_type"] == "unknown" else "typed"] += 1
        counts["mechanics_verified"] += effect["mechanics_verified"]
    return dict(counts)


def group_components(snapshot, group):
    value = snapshot.get(group) or []
    return [value] if isinstance(value, dict) else value


def audit_group(group, component):
    if group != "passives":
        return group
    role = component.get("type")
    return f"{role}_passive" if role in {"combat", "support"} else "unknown_identity_passive"


def source_files(root, tracked):
    for path in sorted((root / IDENTITY_RUN).glob("*.json")):
        raw = path.read_bytes()
        snapshot = json.loads(raw)
        if "identity_name" not in snapshot or "source_url" not in snapshot:
            continue
        metadata = snapshot["source_snapshot"]
        html = root / metadata["html_file"]
        if sha(html.read_bytes()) != metadata["sha256"] or snapshot["source_url"] != metadata["url"]:
            raise ValueError(f"Identity source provenance mismatch: {path.name}")
        tracked[path.relative_to(root).as_posix()] = sha(raw)
        yield "identity", path.stem, snapshot, IDENTITY_GROUPS, path.relative_to(root).as_posix()

    for path in sorted((root / EGO_RUN / "json").glob("*.json")):
        raw = path.read_bytes()
        stored = json.loads(raw)
        slug, snapshot = stored["source_slug"], stored["parsed"]
        html = root / EGO_RUN / "html" / f"{slug}.html"
        if sha(html.read_bytes()) != snapshot["source_html_sha256"] or slug != path.stem:
            raise ValueError(f"E.G.O source provenance mismatch: {path.name}")
        tracked[path.relative_to(root).as_posix()] = sha(raw)
        yield "ego", slug, {**snapshot, "source_slug": slug, "source_snapshot": {
            "html_file": html.relative_to(root).as_posix(), "sha256": snapshot["source_html_sha256"],
            "retrieved_at_utc": stored.get("collected_at_utc"), "url": snapshot["source_url"],
        }}, EGO_GROUPS, path.relative_to(root).as_posix()


def normalized_clause(text):
    return " ".join(COIN_BOUNDARY.sub("", text.strip()).split()).casefold()


def classify_fragment(counters, kind, slug, group, body, baseline_found, after_found, newly_structured, source):
    groups = [(name, pattern) for name, pattern in CLASS_PATTERNS.items()
              if (name != "passive_trigger" or "passive" in group) and pattern.search(body)]
    for name, _ in groups:
        entry = counters[name]
        entry["fragments"] += 1
        entry["baseline_fragments_with_effect"] += baseline_found
        entry["fragments_with_new_effect"] += newly_structured
        entry["fragments_without_effect"] += not after_found
        entry[f"{kind}_slugs"].add(slug)
        entry["source_groups"].add(group)
        if not after_found:
            entry[f"unresolved_{kind}_slugs"].add(slug)
            if len(entry["examples"]) < 2:
                entry["examples"].append({**source, "source_text": body})


def published_build_coverage(dataset, observations_by_owner, *, scaling_only=False, spending_only=False, fixed_only=False):
    members = defaultdict(list)
    for member in dataset["build_members"]:
        members[member["build_id"]].append(member)

    counts = {"builds_with_new_effects": 0, "builds_with_candidate_dependencies": 0}
    examples = []
    for build in dataset["builds"]:
        build_id = build["build_id"]
        observations = {}
        for member in members[build_id]:
            if member["source_role"] == "Alternative Identities":
                continue
            slug = member["provenance"]["identity_source"]["source_slug"]
            keys = [("identity", slug), *(("ego", item.replace("_", "-")) for item in member["ego_ids"] or [])]
            for key in keys:
                for entry in observations_by_owner.get(key, []):
                    if entry["group"] in {"support_passive", "unknown_identity_passive"}:
                        continue
                    identity = {"id_code": member["identity_id"], "name": slug}
                    observations[entry["effect"].effect_id] = {**entry, "identity": identity}
        group = list(observations.values())
        prefix = FIXED_EFFECT_PREFIX if fixed_only else "scaling-status-" if scaling_only else "quantified-status-"
        new = [entry for entry in group if entry["effect"].effect_id.startswith(prefix)]
        if spending_only:
            new = [entry for entry in new if _uses_spend(entry["effect"].conditions)]
        if new:
            counts["builds_with_new_effects"] += 1
        dependencies = []
        for row in (new if scaling_only else group):
            effect = row["effect"]
            is_new = effect.effect_id.startswith(prefix)
            if scaling_only or effect.effect_type in {"consume", "prevent_count_loss", "amplify_application"} or any(
                condition["condition_type"] in ({"target_status_at_least", "self_status_at_least"} if fixed_only
                                                else {"target_status_at_least"}) for condition in effect.conditions
            ):
                candidates = group if is_new else new
            elif is_new and effect.effect_type == "apply" and (
                effect.recipient == "ally" or fixed_only and effect.recipient == "all_allies"
            ):
                candidates = [x for x in group if x["effect"].effect_type == "consume"]
            else:
                continue
            link = team_evidence(effect, row["identity"], candidates, include_quantified_status=True)
            if link["partners"]:
                dependencies.append({
                    "effect_id": effect.effect_id, "mechanic": effect.mechanic,
                    "source_component_key": effect.source_component_key, "source_url": effect.source_url,
                    "interaction": link,
                })
        if dependencies:
            counts["builds_with_candidate_dependencies"] += 1
        examples.append({
            "build_id": build_id, "new_effect_count": len(new),
            "candidate_dependency_count": len(dependencies),
            "example": dependencies[0] if dependencies else None,
            "deployment_and_activation": "unknown",
        })
        if fixed_only and dependencies:
            examples[-1]["dependency_mechanics"] = sorted({entry["mechanic"] for entry in dependencies})
    return {**dict(counts), "builds_checked": len(examples), "coverage": examples}


def _scaling_gap(body):
    lowered = body.lower()
    if re.search(r"\b(?:or for every|instead|depending on|whichever)\b", lowered):
        return "alternatives_or_overrides"
    if not re.search(r"\bfor (?:each|every)\b", lowered):
        return "other_scaling_wording"
    if re.search(r"\b(?:consume|consumed|spend|spent|cumulative|number of)\b", lowered):
        return "resource_or_event_accounting"
    if re.search(r"\b(?:if|when|while|unless)\b|;|\band\b", lowered):
        return "unhandled_conditions_or_combined_actions"
    return "unhandled_operand_output_or_scope"


def _record_scaling_fragment(scaling, via_poise, body, old, new, source):
    if not CLASS_PATTERNS["scaling_bonus"].search(body):
        return
    scaling["all_scaling_cues"] += 1
    if via_poise:
        scaling["all_cues_already_structured_by_poise"] += 1
    if new:
        scaling["all_cues_with_new_scaling"] += 1
    if old:
        return
    scaling["starting_cohort"] += 1
    if via_poise:
        scaling["cohort_already_structured_by_poise"] += 1
    elif new:
        scaling["cohort_with_new_scaling"] += 1
    else:
        scaling["cohort_unresolved"] += 1
        reason = _scaling_gap(body)
        scaling["unresolved_reasons"][reason] += 1
        if len(scaling["unresolved_examples"][reason]) < 2:
            scaling["unresolved_examples"][reason].append({**source, "source_text": body})


def _uses_spend(conditions):
    return any(operand["parameter"] == "resource_spent"
               for condition in conditions for operand in condition.get("operands", []))


def _resource_delta(prior, current, spend_coverage):
    missing = prior.keys() - current.keys()
    if missing:
        raise ValueError(f"Missing previously staged scaling IDs: {sorted(missing)}")
    unresolved = Counter()
    refined_units = Counter()
    refined = {}
    by_kind = defaultdict(set)
    spent = Counter()
    spending_caps = 0
    linked_spends = 0
    for key, old in prior.items():
        row = current[key]
        if any(row[field] != old[field] for field in ("source_text", "source_component_key", "source_snapshot_sha256")):
            raise ValueError(f"Prior scaling provenance differs: {key}")
        old_scale = next(condition for condition in old["conditions"] if "step" in condition)
        scale = next(condition for condition in row["conditions"] if "step" in condition)
        for before, after in zip(old_scale["operands"], scale["operands"], strict=True):
            if before["unit"] is not None:
                if before["unit"] != after["unit"]:
                    raise ValueError(f"Changed previously stated unit: {key}")
                continue
            if after["unit"] is None:
                reason = ("core_status_without_unit" if before.get("mechanic") in CORE_STATUSES
                          else "named_effect_without_unambiguous_own_dimension")
                unresolved[reason] += 1
            else:
                refined_units[after["unit"]] += 1
                refined[key] = row

    additions = {key: row for key, row in current.items() if key not in prior}
    for row in additions.values():
        kind = "ego" if row["source_entity_type"].startswith("ego") else "identity"
        by_kind[kind].add(row["source_component_key"].rsplit(":", 2)[0])
        if _uses_spend(row["conditions"]):
            for condition in row["conditions"]:
                for operand in condition.get("operands", []):
                    if operand["parameter"] == "resource_spent":
                        spent[operand["mechanic"]] += 1
            linked_spends += any(condition["condition_type"] == "resource_spend" for condition in row["conditions"])
            spending_caps += any(condition["condition_type"] == "resource_spend" and condition["max_spend"] is not None
                                 for condition in row["conditions"])
    report = {
        "prior_unknown_operands": refined_units.total() + unresolved.total(),
        "refined_units": dict(refined_units), "refined_operand_count": refined_units.total(),
        "remaining_unknown_operands": unresolved.total(), "unknown_reasons": dict(unresolved),
        "updated_prior_effects": len(refined), "new_effects": len(additions),
        "spent_effects": sum(_uses_spend(row["conditions"]) for row in additions.values()),
        "spent_operands_by_resource": dict(spent), "spent_effects_with_linked_action": linked_spends,
        "spent_effects_with_max_spend": spending_caps,
        "identity_count_with_new_effects": len(by_kind["identity"]),
        "ego_count_with_new_effects": len(by_kind["ego"]),
        "published_spend_builds": spend_coverage,
    }
    return {**refined, **additions}, report


def _fixed_delta(previous, current, fragments, audit):
    before = {effect.effect_id: effect for effect in previous}
    after = {effect.effect_id: effect for effect in current}
    added = [effect for effect in current if effect.effect_id not in before]
    removed = [effect for effect in previous if effect.effect_id not in after]
    if any(before[key] != after[key] for key in before.keys() & after.keys()):
        raise ValueError("A retained catalog ID changed its record")
    if len(after) != len(current) or any(not row.effect_id.startswith(FIXED_EFFECT_PREFIX) for row in added):
        raise ValueError("Unexpected fixed catalog effects")
    audit["unchanged_effects"] += len(before.keys() & after.keys())
    audit["superseded_ids"].extend(sorted(row.effect_id for row in removed))
    changed = {(row.source_component_key, normalized_clause(row.source_text)) for row in added}
    remaining = {(row.source_component_key, normalized_clause(row.source_text)) for row in current}
    for key, text, body in fragments:
        fragment = key, normalized_clause(text)
        audit["fragments_reviewed"] += 1
        audit["fragments_with_delta"] += fragment in changed
        audit["fragments_without_typed_effect"] += fragment not in remaining
        if FIXED_CUE.search(body) and fragment not in remaining:
            audit["unresolved_fixed_cues"] += 1
            if len(audit["unresolved_examples"]) < 12:
                audit["unresolved_examples"].append({"source_component_key": key, "source_text": text})
    return added


def _fixed_unknown_dimension(row):
    return row["other_value_unit"] == "source_value" or any(
        condition["condition_type"] in {"target_status_at_least", "self_status_at_least"} and condition["unit"] is None
        for condition in row["conditions"]
    )


def build_staging(root, *, include_scaling=False, include_resource_semantics=False, include_fixed_semantics=False):
    include_resource_semantics = include_resource_semantics or include_fixed_semantics
    include_scaling = include_scaling or include_resource_semantics
    pinned = (BUILD_RUN, POISE_RUN, POISE_CANDIDATES, IDENTITY_CLAUSES, STATUS_RUN, IDENTITY_SEED,
              IDENTITY_MAPPING, EGO_CATALOG)
    provenance = {path.as_posix(): sha((root / path).read_bytes()) for path in pinned}
    dictionary = read_json(root / STATUS_RUN)
    status_defs = dictionary["records"]
    names = tuple(record["name"] for record in status_defs)
    resource_units = status_unit_evidence(dictionary, STATUS_RUN.as_posix()) if include_resource_semantics else None
    identities = rows(root / IDENTITY_SEED)
    mapping = rows(root / IDENTITY_MAPPING)
    ego_catalog = rows(root / EGO_CATALOG)
    ego_slugs = {row["source_slug"] for row in ego_catalog}
    poise_staged = poise_counts(json.loads(line) for line in (root / POISE_RUN).read_bytes().splitlines())
    poise_live = poise_counts(
        effect.to_dict() for line in (root / POISE_CANDIDATES).read_bytes().splitlines()
        for effect in split_poise_candidate(json.loads(line))
    )
    scaling = {"all_scaling_cues": 0, "all_cues_already_structured_by_poise": 0, "all_cues_with_new_scaling": 0,
               "starting_cohort": 0, "cohort_already_structured_by_poise": 0, "cohort_with_new_scaling": 0,
               "cohort_unresolved": 0, "unresolved_reasons": Counter(), "unresolved_examples": defaultdict(list)}
    poise_scaling_keys = set()
    if include_scaling:
        for name in ("audit.json", "mechanic_effects.jsonl"):
            path = PREVIOUS_RUN / name
            provenance[path.as_posix()] = sha((root / path).read_bytes())
        for line in (root / POISE_CANDIDATES).read_bytes().splitlines():
            for effect in split_poise_candidate(json.loads(line)):
                if any("step" in row for row in effect.conditions):
                    poise_scaling_keys.add((effect.source_component_key, effect.trigger, normalized_clause(effect.source_text)))
    classes = defaultdict(lambda: {"fragments": 0, "baseline_fragments_with_effect": 0,
                                   "fragments_with_new_effect": 0, "fragments_without_effect": 0,
                                   "identity_slugs": set(), "ego_slugs": set(), "source_groups": set(),
                                   "unresolved_identity_slugs": set(), "unresolved_ego_slugs": set(), "examples": []})
    components = defaultdict(Counter)
    with_text = defaultdict(set)
    counts = defaultdict(Counter)
    baseline_core = defaultdict(Counter)
    slugs = defaultdict(set)
    covered = defaultdict(set)
    new_rows = {}
    observations = defaultdict(list)
    effect_sources = {}
    resource_cost_ego = set()
    fixed_rows = {}
    fixed_entities = defaultdict(set)
    fixed_groups = Counter()
    fixed_observations = defaultdict(list)
    fixed_audit = {"fragments_reviewed": 0, "fragments_with_delta": 0, "fragments_without_typed_effect": 0,
                   "unresolved_fixed_cues": 0, "unresolved_examples": [], "unchanged_effects": 0, "superseded_ids": []}

    for kind, slug, snapshot, groups, path in source_files(root, provenance):
        slugs[kind].add(slug)
        if include_scaling and kind == "identity" and snapshot.get("alternative_skills"):
            groups = (*groups, ("alternative_skills", "identity_skill", "effects_text"))
        if kind == "ego":
            if snapshot.get("resource_cost"):
                resource_cost_ego.add(slug)
            # Use the existing E.G.O path, including Corrosion target and Passive gates.
            baseline = [entry["effect"] for entry in ego_effects(snapshot, {}, names, include_quantified_status=include_scaling)]
            extended = [entry["effect"] for entry in ego_effects(
                snapshot, {}, names, include_quantified_status=True, include_scaling=include_scaling, resource_units=resource_units,
            )]
            if include_fixed_semantics:
                current = [entry["effect"] for entry in ego_effects(
                    snapshot, {}, names, include_quantified_status=True, include_scaling=True, resource_units=resource_units,
                    include_fixed_semantics=True,
                )]
        else:
            baseline, extended, current = [], [], []
            for group, entity_type, text_key in groups:
                arguments = {"group": group, "entity_type": entity_type, "text_key": text_key, "named_statuses": names}
                items = group_components(snapshot, group)
                baseline.extend(component_effects(slug, snapshot, items, include_quantified_status=include_scaling, **arguments))
                extended.extend(component_effects(
                    slug, snapshot, items, include_quantified_status=True, include_scaling=include_scaling,
                    resource_units=resource_units, **arguments,
                ))
                if include_fixed_semantics:
                    current.extend(component_effects(
                        slug, snapshot, items, include_quantified_status=True, include_scaling=True,
                        resource_units=resource_units, include_fixed_semantics=True, **arguments,
                    ))

        previous = {row.effect_id for row in baseline}
        counter = counts[kind]
        counter["baseline_typed_candidates"] += len(baseline)
        counter["baseline_unknown_effects"] += sum(row.effect_type == "unknown" for row in baseline)
        baseline_core[kind].update(row.mechanic for row in baseline if row.mechanic in CORE_STATUSES)
        baseline_keys = {(row.source_component_key, normalized_clause(row.source_text)) for row in baseline}
        additions = [row for row in extended if row.effect_id not in previous]
        changed_keys = {(row.source_component_key, normalized_clause(row.source_text)) for row in additions}
        counter["new_typed_candidates"] += len(additions)
        if additions:
            covered[kind].add(slug)
        grouped = {}
        fragments = []
        for group, _, text_key in groups:
            for index, item in enumerate(group_components(snapshot, group)):
                name = audit_group(group, item)
                key = f"{slug}:{group}:{index}"
                grouped[key] = name, item.get("name")
                components[name]["components"] += 1
                original = item.get(text_key)
                if not original or not original.strip():
                    continue
                components[name]["components_with_text"] += 1
                with_text[name].add(slug)
                for _, trigger, body, text in _segments(original):
                    fragments.append((key, text, body))
                    fragment = key, normalized_clause(text)
                    old, new = fragment in baseline_keys, fragment in changed_keys
                    components[name]["fragments"] += 1
                    components[name]["fragments_with_baseline_effect"] += old
                    components[name]["fragments_with_new_effect"] += new
                    components[name]["fragments_without_any_effect"] += not (old or new)
                    source = {
                        "source_component_key": key, "source_url": snapshot["source_url"], "source_snapshot": path,
                    }
                    classify_fragment(classes, kind, slug, name, body, old, old or new, new, source)
                    if include_scaling:
                        via_poise = (key, trigger, normalized_clause(body)) in poise_scaling_keys
                        _record_scaling_fragment(scaling, via_poise, body, old, new, source)
        for row in extended:
            group, name = grouped[row.source_component_key]
            if include_resource_semantics or row.mechanic in CORE_STATUSES or (
                include_scaling and row.effect_id.startswith("scaling-status-")
            ):
                observations[kind, slug].append({"effect": row, "component_name": name, "group": group})
            if row.effect_id in previous:
                components[group]["baseline_typed_candidates"] += 1
                continue
            if row.effect_id in new_rows:
                raise ValueError(f"Duplicate effect ID: {row.effect_id}")
            new_rows[row.effect_id] = row.to_dict()
            components[group]["new_typed_candidates"] += 1
            effect_sources[row.source_component_key] = path
        if include_fixed_semantics:
            fixed = _fixed_delta(extended, current, fragments, fixed_audit)
            if fixed:
                fixed_entities[kind].add(slug)
            for row in fixed:
                fixed_rows[row.effect_id] = row.to_dict()
                fixed_groups[grouped[row.source_component_key][0]] += 1
                effect_sources[row.source_component_key] = path
            for row in current:
                group, name = grouped[row.source_component_key]
                fixed_observations[kind, slug].append({"effect": row, "component_name": name, "group": group})

    dataset = read_json(root / BUILD_RUN)
    builds = published_build_coverage(dataset, observations, scaling_only=include_scaling)
    mapped = {row["source_slug"] for row in mapping if row["mapping_status"] == "mapped"}
    audit = {
        "schema_version": 1,
        "inputs_sha256": dict(sorted(provenance.items())),
        "effect_component_sources": dict(sorted(effect_sources.items())),
        "identity_seed_distinct_ids": len({row["id_code"] for row in identities}),
        "identity_snapshots": len(slugs["identity"]),
        "identity_snapshots_with_mapped_slug": len(slugs["identity"] & mapped),
        "ego_catalog_distinct_slugs": len(ego_slugs), "ego_snapshots": len(slugs["ego"]),
        "ego_snapshots_in_catalog": len(slugs["ego"] & ego_slugs),
        "ego_catalog_slugs_without_snapshot": sorted(ego_slugs - slugs["ego"]),
        "ego_snapshots_with_displayed_sin_cost": len(resource_cost_ego),
        "canonical_status_ids": {status: status.casefold() for status in CORE_STATUSES},
        "components": {key: {**dict(value), "entities_with_text": len(with_text[key])}
                       for key, value in sorted(components.items())},
        "parser_counts": {kind: {**dict(counts[kind]), "entities_with_new_effects": len(covered[kind])}
                          for kind in sorted(slugs)},
        "baseline_core_status_counts": {kind: dict(counter) for kind, counter in sorted(baseline_core.items())},
        "new_effects": len(new_rows),
        "new_effects_by_status": dict(Counter(row["mechanic"] for row in new_rows.values())),
        "new_effects_by_type": dict(Counter(row["effect_type"] for row in new_rows.values())),
        "new_effects_with_independent_verification": sum(row["mechanics_verified"] for row in new_rows.values()),
        "existing_identity_clause_count": read_json(root / IDENTITY_CLAUSES)["candidate_clauses"],
        "existing_poise_run": poise_staged,
        "current_poise_adapter_read_only": poise_live,
        "unresolved_class_cues": {
            key: {**{name: count for name, count in value.items() if isinstance(count, int)},
                  "identity_count": len(value["identity_slugs"]), "ego_count": len(value["ego_slugs"]),
                  "unresolved_identity_count": len(value["unresolved_identity_slugs"]),
                  "unresolved_ego_count": len(value["unresolved_ego_slugs"]),
                  "unresolved_examples": value["examples"],
                  "source_groups": sorted(value["source_groups"]),
                  "scope": "overlapping_text_cues_not_independent_effects"}
            for key, value in sorted(classes.items(), key=lambda pair: (-pair[1]["fragments_without_effect"], pair[0]))
        },
        "published_builds": builds,
    }
    if include_scaling:
        old_audit = read_json(root / PREVIOUS_RUN / "audit.json")
        expected = old_audit["unresolved_class_cues"]["scaling_bonus"]["fragments_without_effect"]
        if scaling["starting_cohort"] != expected:
            raise ValueError(f"Scaling cohort differs from the prior count: {scaling['starting_cohort']} != {expected}")
        conditions = [condition for row in new_rows.values() for condition in row["conditions"] if "step" in condition]
        scaling["output_units"] = dict(Counter(row["output_unit"] for row in conditions))
        scaling["operand_units"] = dict(Counter(
            operand["unit"] or "unknown" for row in conditions for operand in row["operands"]
        ))
        scaling["multiple_operands"] = sum(len(row["operands"]) > 1 for row in conditions)
        scaling["unknown_cap"] = sum(row["max_bonus"] is None for row in conditions)
        audit["scaling"] = scaling
    if include_resource_semantics:
        reference = PREVIOUS_SCALING_RUN / "mechanic_effects.jsonl"
        previous_bytes = (root / reference).read_bytes()
        previous_audit_path = PREVIOUS_SCALING_RUN / "audit.json"
        previous_audit_raw = (root / previous_audit_path).read_bytes()
        previous_audit = json.loads(previous_audit_raw)
        if previous_audit["effect_output_sha256"] != sha(previous_bytes):
            raise ValueError("Previous scaling rows do not match their audit")
        audit["inputs_sha256"].update({
            reference.as_posix(): sha(previous_bytes), previous_audit_path.as_posix(): sha(previous_audit_raw),
        })
        prior = {row["effect_id"]: row for row in (json.loads(line) for line in previous_bytes.splitlines())}
        spend_coverage = published_build_coverage(dataset, observations, scaling_only=True, spending_only=True)
        new_rows, report = _resource_delta(prior, new_rows, spend_coverage)
        if report["prior_unknown_operands"] != previous_audit["scaling"]["operand_units"]["unknown"]:
            raise ValueError("Unknown operand count differs from the pinned prior run")
        audit["resource_semantics"] = report
        audit["emitted_effect_rows"] = len(new_rows)
    if include_fixed_semantics:
        previous_path = PREVIOUS_RESOURCE_RUN / "mechanic_effects.jsonl"
        previous_bytes = (root / previous_path).read_bytes()
        audit_path = PREVIOUS_RESOURCE_RUN / "audit.json"
        previous_audit = (root / audit_path).read_bytes()
        if json.loads(previous_audit)["effect_output_sha256"] != sha(previous_bytes):
            raise ValueError("Previous resource semantics rows do not match their audit")
        staged = {row["effect_id"]: row for row in map(json.loads, previous_bytes.splitlines())}
        if new_rows != staged or staged.keys() & set(fixed_audit["superseded_ids"]):
            raise ValueError("The prior resource semantics delta changed before applying the fixed rules")
        audit["inputs_sha256"].update({previous_path.as_posix(): sha(previous_bytes), audit_path.as_posix(): sha(previous_audit)})
        complete = [row for row in fixed_rows.values() if row["trigger"] and not _fixed_unknown_dimension(row)]
        audit["fixed_semantics"] = {
            **fixed_audit, "retained_previous_resource_rows": len(staged), "emitted_effect_rows": len(fixed_rows),
            "refined_prior_records": len(fixed_audit["superseded_ids"]),
            "net_additional_effects": len(fixed_rows) - len(fixed_audit["superseded_ids"]),
            "identity_entities_with_delta": len(fixed_entities["identity"]), "ego_entities_with_delta": len(fixed_entities["ego"]),
            "effects_by_group": dict(fixed_groups), "effects_by_type": dict(Counter(row["effect_type"] for row in fixed_rows.values())),
            "effects_by_mechanic": dict(Counter(row["mechanic"] for row in fixed_rows.values())),
            "effects_by_recipient": dict(Counter(row["recipient"] for row in fixed_rows.values())),
            "effects_by_known_trigger": dict(Counter(row["trigger"] for row in fixed_rows.values() if row["trigger"])),
            "effects_by_condition": dict(Counter(condition["condition_type"] for row in fixed_rows.values()
                                                 for condition in row["conditions"])),
            "effects_with_unknown_trigger": sum(row["trigger"] is None for row in fixed_rows.values()),
            "effects_with_unknown_dimension": sum(map(_fixed_unknown_dimension, fixed_rows.values())),
            "text_structured_with_timing_and_dimension": len(complete),
            "independently_verified_rows": sum(row["mechanics_verified"] for row in fixed_rows.values()),
            "published_builds": published_build_coverage(dataset, fixed_observations, fixed_only=True),
        }
        audit["emitted_effect_rows"] = len(fixed_rows)
        new_rows = fixed_rows
    return [new_rows[key] for key in sorted(new_rows)], audit


def publish_staging(root, effects, audit, catalog=None):
    data = "".join(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n" for row in effects)
    files = {"mechanic_effects.jsonl": data.encode()}
    if catalog is not None:
        raw = (json.dumps(catalog, ensure_ascii=False, sort_keys=True) + "\n").encode()
        audit = {**audit, "component_output_sha256": sha(raw)}
        files["catalog_components.json"] = raw
    report = json.dumps({**audit, "effect_output_sha256": sha(data.encode())}, ensure_ascii=False, indent=2) + "\n"
    run = root / OUTPUT / f"run_catalog_{sha((data + report).encode())[:16]}"
    files["audit.json"] = report.encode()
    if not run.exists():
        run.parent.mkdir(parents=True, exist_ok=True)
        staging = run.with_name(f".catalog_{uuid4().hex}")
        staging.mkdir()
        try:
            for name, contents in files.items():
                (staging / name).write_bytes(contents)
            try:
                staging.rename(run)
                return run, True
            except OSError:
                if not run.is_dir():
                    raise
        finally:
            if staging.exists():
                for name in files:
                    (staging / name).unlink(missing_ok=True)
                staging.rmdir()
    if any((run / name).read_bytes() != contents for name, contents in files.items()):
        raise ValueError(f"Existing run does not match: {run.name}")
    return run, False


def _pinned_effects(root, run):
    path = run / "mechanic_effects.jsonl"
    raw = (root / path).read_bytes()
    if sha(raw) != read_json(root / run / "audit.json")["effect_output_sha256"]:
        raise ValueError(f"Effect provenance mismatch: {path}")
    return (MechanicEffect(**json.loads(line)) for line in raw.splitlines())


def _unknown_units(effect):
    for section, condition in enumerate(effect.conditions):
        if condition["condition_type"] in {"target_status_at_least", "self_status_at_least"} and condition.get("unit") is None:
            yield ("threshold", section), condition.get("mechanic")
        for index, operand in enumerate(condition.get("operands", [])):
            if operand.get("unit") is None:
                yield ("operand", section, index), operand.get("mechanic")
    if effect.other_value_unit == "source_value":
        yield ("application",), effect.mechanic


def _unresolved_catalog_units(effect):
    yield from _unknown_units(effect)
    if effect.other_value is not None and effect.other_value_unit is None:
        yield ("numeric_effect",), effect.mechanic


def _source_category(kind, group, item, key, followups):
    if group == "defense_skills" and key in followups:
        return "alternative_skills"
    if kind == "ego":
        return {"passive": "ego_passive", "alternative_skills": "ego_alternative_skills"}.get(group, group)
    return audit_group(group, item)


def _reviewed_numeric(values, review, origin):
    fields = {name.removeprefix("numeric."): field for path, field in review.items()
              if path.startswith(origin) and (name := path[len(origin):])
              and name.removeprefix("numeric.") in values}
    for name, field in fields.items():
        if field["status"] == "verified_target" and values[name] is None:
            values[name] = field.get("target_value")
        elif field["status"] == "verified_iv" and values[name] is None:
            values[name] = field["iv_value"]
    return {name: field for name, field in fields.items() if field["status"] in {"verified_target", "verified_iv", "conflict"}}


def _component_numbers(item, html_fields):
    keys = ("base_power", "coin_power", "coin_count", "attack_weight", "offense_level", "sin", "attack_type",
            "defense_type", "coin_kinds", "copies", "coin_polarity", "calculator_attacker_level", "calculator_href",
            "calculator_skill_id", "offense_level_base", "offense_level_modifier", "defense_level", "defense_level_base",
            "defense_level_modifier")
    staged = {**(item.get("numeric") or {}), **{key: item[key] for key in keys if key in item}}
    values, conflicts = {}, {}
    for key in keys:
        old, visible = staged.get(key), html_fields.get(key)
        if old is not None and visible is not None and old != visible:
            conflicts[key] = {"staging": old, "html": visible}
            values[key] = None
        else:
            values[key] = old if old is not None else visible
    if values["coin_polarity"] is None and (power := values["coin_power"]) is not None:
        values["coin_polarity"] = "negative" if power < 0 else "positive" if power > 0 else "zero"
    return values, conflicts


def _critical_inputs(root, tracked):
    from scripts.collect_limbusdeck_controls import CRITICAL_COMPONENTS, CRITICAL_INDEXES
    from src.data_import.limbusdeck_ego_parser import parse_ego_threadspin_iv

    result = defaultdict(dict)
    for folder in (CRITICAL_COMPONENTS, CRITICAL_INDEXES):
        manifest = folder / "component_sources.json"
        tracked[manifest.as_posix()] = sha((root / manifest).read_bytes())
        for entry in read_json(root / manifest):
            kind, slug = entry["kind"], entry["source_slug"]
            if entry.get("error"):
                result["errors"][slug] = entry
                continue
            path = folder / entry["html_file"]
            raw = read_limbusdeck_html(root / path)
            if sha(raw) != entry["sha256"]:
                raise ValueError(f"Corroborating snapshot provenance mismatch: {path}")
            tracked[path.as_posix()] = sha((root / path).read_bytes())
            source = {"url": entry["source_url"], "html_file": path.as_posix(), "sha256": entry["sha256"],
                      "retrieved_at_utc": entry["collected_at"]}
            if kind == "deck_identity":
                value = parse_identity_html(raw.decode("utf-8"), source["url"])
                value["source_snapshot"] = source
            elif kind == "wiki_identity":
                value = wiki_identity_skill_numbers(raw)
            elif kind == "wiki_ego":
                value = parse_ego_threadspin_iv(raw)
            elif kind == "deck_control":
                value = level65_calculator_convention(raw)
            else:
                columns = ("Defense Mod",) if slug == "identity-defense" else ("Awakening Sanity", "Corrosion Sanity")
                value = wiki_numeric_index(raw, columns)
            result[kind][slug] = (value, source)
    for filename in ("audit.json", "catalog_components.json", "mechanic_effects.jsonl"):
        path = PREVIOUS_COMPONENT_RUN / filename
        tracked[path.as_posix()] = sha((root / path).read_bytes())
    return result


def _calculator_levels(slug, skills, control):
    if not control or not control[0]:
        return {}
    result = {}
    for key, numbers in skills.items():
        skill_id = numbers.get("calculator_skill_id") or ""
        level = numbers.get("calculator_attacker_level")
        group, position = key
        if level is None or not re.fullmatch(rf"{re.escape(slug)}~s[123](?:v\d+)?", skill_id):
            continue
        if group == "skills" and skill_id != f"{slug}~s{position + 1}":
            continue
        vector = ",".join(str(numbers[field]) for field in ("base_power", "coin_power", "coin_count"))
        if numbers.get("calculator_skill_vector") not in (None, vector) or group == "defense_skills":
            continue
        result[key] = {"offense_level": level, "offense_level_base": 65, "offense_level_modifier": level - 65,
                       "evidence": {**control[1], "href": numbers["calculator_href"], "source_skill_id": skill_id,
                                    "basis": "limbusdeck_level65_calculator_documented_input"}}
    return result


def _indexed_ego_cost(label, critical):
    index = critical.get("wiki_index", {}).get("ego-mode-cost")
    if not index or not (row := index[0].get(catalog_name_key(label))):
        return {}
    return {"awakening": row["Awakening Sanity"], "corrosion": row["Corrosion Sanity"],
            "source": {**index[1], "lookup_row": row}}


def _merge_skill_evidence(numbers, values, source, conflicts):
    evidence = {}
    if any(values.get(field) is not None and numbers.get(field) != values[field] for field in (
        "base_power", "coin_power", "coin_count",
    ) if numbers.get(field) is not None):
        return {"status": "source_skill_numbers_disagree", "source": source}
    for key in ("attack_weight", "offense_level", "offense_level_base", "offense_level_modifier", "defense_level",
                "defense_level_base", "defense_level_modifier", "coin_kinds", "sin", "attack_type"):
        if (value := values.get(key)) is None:
            continue
        if numbers.get(key) is not None and numbers[key] != value:
            conflicts[key] = {"local": numbers[key], "supplement": value, "source": source}
        else:
            numbers[key] = value
            evidence[key] = source
    return evidence


def _seed_skill_excerpt(row, group, index, item, numbers):
    """Recover only a stat literally present in the retained skill excerpt."""
    if not row or row["uptie_tier"] != "4" or not row.get("source_url"):
        return {}, {}
    if group == "skills":
        prefix = f"skill_{index + 1}_"
    elif group == "defense_skills" and index == 0:
        prefix = "defense_skill_"
    else:
        return {}, {}
    if catalog_name_key(row.get(prefix + "name")) != catalog_name_key(item.get("name")):
        return {}, {}
    excerpt = row.get(prefix + "effect_text_short", "")
    stat_header = re.match(
        r"^\s*(\d+)\s*([+−-])\s*(\d+)\s+.{1,115}?\s+Atk Weight\s*(⯀+)", excerpt)
    if not stat_header or numbers["base_power"] != int(stat_header[1]) or numbers["coin_power"] != int(stat_header[2].replace("−", "-") + stat_header[3]):
        return {}, {}
    count = row.get(prefix + "coin_count", "")
    if count.isdigit() and numbers["coin_count"] != int(count):
        return {}, {}
    weight = row.get(prefix + "attack_weight", "")
    if weight != str(len(stat_header[4])):
        return {}, {}
    return {"attack_weight": int(weight)}, {"source": IDENTITY_SEED.as_posix(), "source_url": row["source_url"],
                                             "local_id_code": row["id_code"], "source_excerpt": stat_header[0],
                                             "field": prefix + "attack_weight", "method": "archived_explicit_skill_header",
                                             "source_uptie": 4}


def _effect_summary(effects):
    rows = list(effects)
    return {"effects": len(rows), "operations": dict(sorted(Counter(row.effect_type for row in rows).items())),
            "confirmed": sum(row.mechanics_verified for row in rows),
            "candidate": sum(not row.mechanics_verified and row.effect_type != "unknown" for row in rows),
            "unknown_semantics": sum(row.effect_type == "unknown" for row in rows),
            "unknown_operation": sum(row.effect_type == "unknown" for row in rows),
            "unknown_trigger": sum(row.trigger is None for row in rows),
            "unknown_recipient": sum(row.recipient == "unknown" for row in rows),
            "unknown_units": sum(len(list(_unresolved_catalog_units(row))) for row in rows)}


def _critical_delta(root, catalog, effects, numeric, coverage):
    previous = read_json(root / PREVIOUS_COMPONENT_RUN / "catalog_components.json")
    previous_audit = read_json(root / PREVIOUS_COMPONENT_RUN / "audit.json")
    previous_effects = {row.effect_id: row for row in _pinned_effects(root, PREVIOUS_COMPONENT_RUN)}
    current = {row["source_component_key"]: row for row in catalog["components"]}
    current_effects = {key for key, row in effects.items() if row.effect_type != "unknown"}
    reasons = defaultdict(Counter)
    examples = defaultdict(list)
    for item in previous["components"]:
        key = item["source_component_key"]
        observations = current.get(key, {}).get("fragments", [])
        matched = {(frag["coin_index"], frag["scope"], normalized(frag["source_text"])) for frag in observations
                   if current_effects.intersection(frag.get("effect_ids", ()))}
        linked = {identifier: normalized(effects[identifier].source_text) for frag in observations
                  for identifier in frag.get("effect_ids", ()) if identifier in current_effects}
        covered_original = {(frag["coin_index"], frag["scope"], normalized(frag["source_text"])) for frag in item["fragments"]
                            if any(previous_effects[identifier].effect_type != "unknown" for identifier in frag.get("effect_ids", ()))}
        coverage_keys = {clause: clause[2] for clause in covered_original | matched}
        coverage_keys.update(linked)
        seen = set()
        for frag in item["fragments"]:
            before_ids = frag.get("effect_ids", ())
            key_fields = frag["coin_index"], frag["scope"], normalized(frag["source_text"])
            if not any(previous_effects[identifier].effect_type != "unknown" for identifier in before_ids):
                group = "selector_or_unknown" if before_ids else "without_effect"
                if key_fields in matched and key_fields not in covered_original:
                    reason = "action_now_structured"
                elif item["source_snapshot_sha256"] != current.get(key, {}).get("source_snapshot_sha256") and current.get(key):
                    reason = "superseded_source_component"
                else:
                    reason = residual_fragment_reason(frag, item, seen, coverage_keys)
                reasons[group][reason] += 1
                if len(examples[reason]) < 4:
                    examples[reason].append({"source_component_key": key, "source_text": frag["source_text"],
                                             "source_url": item["source_url"], "fragment_id": frag["fragment_id"]})
            seen.add(key_fields)
    paired = sorted(set(effects) & set(previous_effects))
    return {"baseline_run": PREVIOUS_COMPONENT_RUN.as_posix(), "baseline_numeric_fields": previous_audit["numeric_fields"],
            "baseline_coverage": previous_audit["coverage"], "baseline_residual_fragments": reasons,
            "baseline_residual_examples": examples,
            "new_typed_effect_ids": sum(identifier not in previous_effects for identifier in current_effects),
            "superseded_typed_effect_ids": sum(row.effect_type != "unknown" and key not in current_effects
                                                for key, row in previous_effects.items()),
            "paired_before": _effect_summary(previous_effects[key] for key in paired),
            "paired_after": _effect_summary(effects[key] for key in paired),
            "current_residuals": {"component_numeric": numeric, "coverage": coverage}}


def _published_source_examples(dataset, entities, components, video_review):
    by_owner = defaultdict(list)
    for component in components:
        if component["category"] not in {"support_passive", "unknown_identity_passive"}:
            by_owner[component["kind"], component["source_slug"]].append(component)
    examples = defaultdict(lambda: {"component_keys": set(), "mechanic_ids": set()})
    for member in dataset["build_members"]:
        if member["source_role"] == "Alternative Identities":
            continue
        key = member["build_id"]
        slug = member["provenance"]["identity_source"]["source_slug"]
        for entity in [("identity", slug), *(("ego", ego.replace("_", "-")) for ego in member.get("ego_ids") or ())]:
            for component in by_owner[entity]:
                if component["mechanic_ids"]:
                    examples[key]["component_keys"].add(component["source_component_key"])
                    examples[key]["mechanic_ids"].update(component["mechanic_ids"])
    names = {row["name"]: row["source_slug"] for row in entities if row.get("name") and row["kind"] == "identity"}
    observations = []
    for video in video_review["videos"]:
        for row in video["observations"]:
            matches = [item for item in by_owner["identity", names.get(row.get("identity"))] if item["name"] == row.get("skill")]
            if len(matches) == 1:
                observations.append({"video_id": video["video_id"], "video_sha256": video["sha256"],
                                     "source_component_key": matches[0]["source_component_key"],
                                     "battle_observation": row, "local_review_registry": VIDEO_REVIEW.as_posix()})
    return {"builds_checked": len(dataset["builds"]), "builds_with_component_links": sum(bool(row["component_keys"]) for row in examples.values()),
            "video_links": len(dataset["build_video_links"]),
            "unique_linked_videos": len({row["video_id"] for row in dataset["build_video_links"]}),
            "coverage": {key: {name: sorted(value) for name, value in entry.items()} for key, entry in sorted(examples.items())},
            "reviewed_video_observations": observations}


def _remaining_numeric_sources(root, tracked, *, deepen=False, contextual=False):
    from scripts.collect_limbusdeck_controls import (
        CURRENT_NUMERIC_CONTROLS, FOLLOWUP_STAT_CARDS, NUMERIC_COMPLETION, NUMERIC_DISCREPANCIES, NUMERIC_LINKS, NUMERIC_TABLES,
        DEEP_COIN_SOURCES, DEEP_COMPONENT_SOURCES, REMAINING_STAT_CARDS, STAT_PANEL_REVIEW,
    )
    from src.data_import.limbusdeck_ego_parser import parse_ego_threadspin_iv

    by_slug = defaultdict(dict)
    tables = {}
    directories = (NUMERIC_COMPLETION, NUMERIC_TABLES, NUMERIC_LINKS, CURRENT_NUMERIC_CONTROLS,
                   NUMERIC_DISCREPANCIES, REMAINING_STAT_CARDS, FOLLOWUP_STAT_CARDS, STAT_PANEL_REVIEW)
    if deepen:
        directories += (DEEP_COMPONENT_SOURCES, DEEP_COIN_SOURCES)
    if contextual:
        directories += (CONTEXT_COIN_SOURCES,)
    for directory in directories:
        manifest = directory / "component_sources.json"
        tracked[manifest.as_posix()] = sha((root / manifest).read_bytes())
        for entry in read_json(root / manifest):
            if entry.get("error"):
                if entry["kind"] == "current_stat_card":
                    by_slug["source_errors"][entry["source_slug"]] = entry
                    continue
                raise ValueError(f"Unavailable numerical source: {entry}")
            path = directory / entry["html_file"]
            raw = read_limbusdeck_html(root / path)
            if sha(raw) != entry["sha256"]:
                raise ValueError(f"Corroborating snapshot provenance mismatch: {path}")
            tracked[path.as_posix()] = sha((root / path).read_bytes())
            source = {"url": entry["source_url"], "file": path.as_posix(), "sha256": entry["sha256"],
                      "retrieved_at_utc": entry["collected_at"]}
            if entry["kind"] == "numeric_table":
                tables[entry["source_slug"]] = json.loads(raw), source
            elif entry["kind"] in {"current_stat_table", "current_stat_card"}:
                source_kind = entry["kind"]
                if contextual and directory == CONTEXT_COIN_SOURCES:
                    source_kind = "context_" + source_kind
                target = by_slug[source_kind]
                slug = entry["source_slug"]
                value = json.loads(raw)
                if slug in target and target[slug][0] != value:
                    raise ValueError(f"Numerical supplement disagrees with the pinned source release: {slug}")
                target.setdefault(slug, (value, source))
            elif entry["kind"] == "wiki_identity":
                by_slug["identity"][entry["source_slug"]] = wiki_identity_skill_numbers(raw), source
            elif entry["kind"] == "wiki_ego":
                slug = entry["source_slug"].replace("dimensional-shredder-", "dimension-shredder-")
                by_slug["ego"][slug] = parse_ego_threadspin_iv(raw), source
            elif entry["kind"] == "deck_numeric_control":
                snapshot = parse_identity_html(raw.decode("utf8"), source["url"])
                _, skills, _ = catalog_detail_fields(raw, "identity", snapshot)
                by_slug["deck_numeric_control"][entry["source_slug"]] = skills, source
            elif entry["kind"] == "wiki_passive_rules":
                from bs4 import BeautifulSoup

                text = BeautifulSoup(raw, "html.parser").get_text(" ", strip=True)
                if "additional Combat Passives having no Sin requirement" in text:
                    by_slug["rules"]["passive"] = source
            else:
                by_slug["rules"]["skill"] = source
    return by_slug, tables


def _numeric_table_cards(tables):
    names = {row["sinnerId"]: row["name"] for row in tables["identities"][0]}
    cards = defaultdict(list)
    for kind, index in (("identity", "identities"), ("ego", "egos")):
        for row in tables[index][0]:
            name = f"{row['title']} {row['name']}" if kind == "identity" else f"{row['name']} {names[row['sinnerId']]}"
            linked = tables[index + "_detail"][0].get(str(row["id"]))
            if linked:
                cards[kind, catalog_name_key(name)].append(
                    (linked, tables[index][1], tables[index + "_detail"][1])
                )
    return cards


def _current_numeric_cards(sources, tables):
    names = {row["sinnerId"]: row["name"] for row in tables["identities"][0]}
    cards = defaultdict(list)
    for kind, index in (("identity", "identities"), ("ego", "egos")):
        items, source = sources["current_stat_table"][index]
        for card_id, row in items.items():
            name = f"{row['name']} {names[row['sinnerId']]}"
            cards[kind, catalog_name_key(name)].append((card_id, row, index, source))
    return cards


def _compact_stat_convention(wiki, tables):
    details = wiki["current_stat_card"]
    controls = sparse_skill_stat_controls(tables["skills"][0], (row for row, _ in details.values()))
    findings = {}
    for field, default in (("weight", 1), ("levelCorrection", 0)):
        pairs = controls[field]
        omitted = [pair for pair in pairs if pair["omitted"]]
        explicit = [pair for pair in pairs if not pair["omitted"]]
        if omitted and explicit and any(pair["explicit"] != default for pair in explicit) and all(
            pair["explicit"] == (default if pair["omitted"] else pair["compact"]) for pair in pairs
        ):
            findings[field] = {"omitted_value": default, "controls": pairs}
    return {"fields": findings, "source": tables["skills"][1],
            "control_sources": {key: source for key, (_, source) in details.items()}}


def _numbered_deck_coin_rows(component):
    if (component.get("source_panel") or not component["target_standard_verified"]
            or not component["source_url"].startswith("https://limbusdeck.com/")):
        return {}
    rows = defaultdict(list)
    for fragment in component["fragments"]:
        if fragment["scope"] == "coin":
            rows[fragment["coin_index"]].append(fragment)
    return rows if set(rows) == set(range(1, (component["numbers"]["coin_count"] or 0) + 1)) else {}


def _deck_coin_convention(catalog, entities, wiki, current_cards):
    controls = defaultdict(list)
    for component in catalog["components"]:
        if component["passive"] or not (rows := _numbered_deck_coin_rows(component)):
            continue
        name = entities[component["kind"], component["source_slug"]]["name"]
        cards = current_cards.get((component["kind"], catalog_name_key(name)), ())
        if len(cards) != 1:
            continue
        card_id, entry, index_name, _ = cards[0]
        details, source = wiki["current_stat_card"].get(f"{index_name}-{card_id}", ({}, None))
        fields, evidence = current_catalog_skill_stats(component, card_id, entry, {}, details)
        if not fields.get("coin_kinds"):
            continue
        labels = coin_kinds([(ordinal, [f["source_text"] for f in fragments]) for ordinal, fragments in rows.items()],
                           component["numbers"]["coin_count"])
        for ordinal, explicit in enumerate(fields["coin_kinds"], 1):
            label = labels[ordinal - 1] if labels else None
            controls[component["kind"]].append({"component_key": component["source_component_key"], "ordinal": ordinal,
                "label_kind": label, "explicit_kind": explicit, "deck_snapshot_sha256": component["source_snapshot_sha256"],
                "source_file": source["file"], "source_sha256": source["sha256"], "source_skill_key": evidence["source_skill_key"]})
    return {kind: {"unlabeled_kind": "ordinary", "controls": pairs} for kind, pairs in controls.items()
            if any(row["label_kind"] is None for row in pairs) and any(row["label_kind"] == "unbreakable" for row in pairs)
            and all(row["explicit_kind"] == (row["label_kind"] or "ordinary") for row in pairs)}


def _complete_component_numbers(component, entity, wiki, table_cards, tables, current_cards, compact_convention, deck_coin_convention):
    numbers = component["numbers"]
    conflicts, evidence = component["numeric_conflicts"], component["numerical_evidence"]
    group = component["group"]
    coin_count = numbers["coin_count"]
    coin_origins = [None] * (coin_count or 0)
    for index, kind in enumerate(numbers["coin_kinds"] or ()):
        if kind and index < len(coin_origins):
            coin_origins[index] = evidence.get("coin_kinds") or {"source_snapshot_sha256": component["source_snapshot_sha256"],
                                                               "basis": "source_coin_label"}
    entry = wiki[entity["kind"]].get(entity["source_slug"])
    if entry:
        data, source = entry
        if entity["kind"] == "identity":
            candidates = [data.get(catalog_name_key(component["name"]))]
        else:
            candidates = [row for row in group_components(data, group) if numeric_skill_name_matches(component, row["name"])]
        if len(candidates) == 1 and candidates[0]:
            skill = candidates[0]
            # The wiki may display a different character level after a patch.
            # Keep the signed modifier and compute the selected base using the registry rule.
            skill = {**skill}
            for field in ("offense_level", "defense_level"):
                if skill.get(f"{field}_modifier") is not None:
                    skill.update({field: 65 + skill[f"{field}_modifier"], f"{field}_base": 65})
            basis = {**source, "tier": 4, "method": "explicit_wiki_skill_panel", "source_skill_name": skill["name"]}
            updates = _merge_skill_evidence(numbers, {**skill, "coin_kinds": None}, basis, conflicts)
            if updates.get("status") != "source_skill_numbers_disagree":
                _supplement_coin_kinds(numbers, skill.get("coin_kinds"), basis, conflicts, coin_origins)
            evidence.update(updates)
    name_key = entity["kind"], catalog_name_key(entity["name"])
    cards = current_cards.get(name_key, ())
    if len(cards) == 1:
        card_id, entry, index_name, index_source = cards[0]
        clashing, clashing_source = wiki["current_stat_table"]["clashing_data"]
        details, detail_source = wiki["current_stat_card"].get(f"{index_name}-{card_id}", ({}, None))
        fields, details_evidence = current_catalog_skill_stats(component, card_id, entry, clashing.get(card_id, {}), details)
        if detail_conflict := details_evidence.pop("detail_conflict", None):
            conflicts["rejected_detail_attack_type"] = {**detail_conflict, "source": detail_source,
                                                       "explicit_panel": evidence.get("attack_type")}
        if fields:
            primary_source = detail_source if details_evidence["source_view"] == "detail" else clashing_source
            basis = {**primary_source, **details_evidence, "card_index": index_source,
                     "source_release": wiki["current_stat_table"]["meta"][0]["datetime"]}
            kinds = fields.pop("coin_kinds")
            _supplement_coin_kinds(numbers, kinds, basis, conflicts, coin_origins)
            for key, value in _merge_skill_evidence(numbers, fields, basis, conflicts).items():
                evidence.setdefault(key, value)
    if control := wiki["deck_numeric_control"].get(entity["source_slug"]):
        local = control[0].get((group, int(component["source_component_key"].rsplit(":", 1)[1])), {})
        primary = evidence.get("offense_level", {})
        if ("offense_level" in conflicts and primary.get("method") == "explicit_wiki_skill_panel"
                and local.get("calculator_attacker_level") == numbers["offense_level"]
                and local.get("calculator_skill_id") == numbers["calculator_skill_id"]
                and local.get("calculator_skill_vector") == ",".join(str(numbers[field]) for field in
                                                                   ("base_power", "coin_power", "coin_count"))):
            review = {"status": "resolved_current_deck_and_explicit_wiki", "selected_value": numbers["offense_level"],
                      "independent_panel": primary, "deck_calculator": {**control[1], "href": local["calculator_href"]}}
            for field in ("offense_level", "offense_level_modifier"):
                if field in conflicts:
                    conflicts[field]["review"] = review
    cards = table_cards.get(name_key, ())
    if len(cards) == 1 and component["target_standard_verified"]:
        linked, index_source, link_source = cards[0]
        defaults = {field: result["omitted_value"] for field, result in compact_convention["fields"].items()}
        if matched := linked_skill_numbers(component, entity, tables["skills"][0], linked, sparse_defaults=defaults):
            fields, skill, row = matched
            source = {**tables["skills"][1], "method": "supplementary_dump_matched_tier_iv_skill",
                      "source_entity_id": linked["id"], "source_skill_id": skill["id"],
                      "source_stat_row": row, "card_index": index_source, "card_skill_links": link_source,
                      "upgrade_tier": 4, "source_defense_type": skill["defType"],
                      "source_revision": tables["meta"][0]["revision"]}
            inferred = {field: value for field, value in defaults.items() if field not in row}
            if inferred:
                source["source_format_defaults"] = inferred
            # Current sources take priority over the August snapshot. Keep disagreements as evidence.
            for key, value in fields.items():
                if value is not None and numbers.get(key) is not None and numbers[key] != value and key in evidence:
                    conflicts.setdefault("historical_source_differences", {})[key] = {
                        "current": numbers[key], "historical": value, "historical_source": source,
                    }
            values = _merge_skill_evidence(numbers, {key: value for key, value in fields.items()
                                                     if numbers.get(key) is None or key not in evidence}, source, conflicts)
            for key, value in values.items():
                evidence.setdefault(key, value)
    level_kind = "defense_level" if numbers["defense_type"] in {"Guard", "Evade"} else "offense_level"
    component["numeric_applicability"] = {
        "level_kind": level_kind, "offense_level": "applicable" if level_kind == "offense_level" else "not_applicable",
        "defense_level": "applicable" if level_kind == "defense_level" else "not_applicable",
        "attack_weight": "applicable",
        "source": wiki["rules"]["skill"],
    }
    if numbers["coin_count"] is not None:
        kinds = numbers["coin_kinds"] or [None] * numbers["coin_count"]
        if len(kinds) != numbers["coin_count"]:
            conflicts["coin_kinds"] = {"count": numbers["coin_count"], "source_kinds": kinds}
            kinds = [None] * numbers["coin_count"]
        if convention := deck_coin_convention.get(component["kind"]):
            for ordinal, fragments in _numbered_deck_coin_rows(component).items():
                texts = [normalized(row["source_text"]) for row in fragments]
                if kinds[ordinal - 1] is None and not any(
                    line in COIN_TYPE_LABELS or re.search(r"(?:without cracking|unbreakable|erasure|excision|sever coin)", line)
                    for line in texts
                ):
                    kinds[ordinal - 1] = convention["unlabeled_kind"]
                    coin_origins[ordinal - 1] = {"basis": "numbered_limbusdeck_coin_label_convention",
                        "source_snapshot_sha256": component["source_snapshot_sha256"],
                        "fragment_ids": [row["fragment_id"] for row in fragments]}
            numbers["coin_kinds"] = kinds if any(kinds) else None
        component["coins"] = [{"ordinal": ordinal, "kind": kind, "power_polarity": numbers["coin_polarity"],
                               "ordinal_evidence": "source_coin_count_and_order",
                               "kind_evidence": coin_origins[ordinal - 1]}
                              for ordinal, kind in enumerate(kinds, 1)]
        if any(coin_origins):
            evidence["coin_kinds"] = {"by_ordinal": coin_origins}


def _supplement_coin_kinds(numbers, kinds, evidence, conflicts, origins):
    if not kinds or len(kinds) != numbers["coin_count"]:
        return
    local = numbers["coin_kinds"] or [None] * len(kinds)
    if len(local) != len(kinds):
        return
    merged = list(local)
    for index, kind in enumerate(kinds):
        if kind and local[index] not in (None, kind):
            conflicts.setdefault("coin_kinds_by_ordinal", {})[str(index + 1)] = {
                "local": local[index], "supplement": kind, "source": evidence,
            }
        elif kind and not local[index]:
            merged[index] = kind
            origins[index] = evidence
    if any(merged):
        numbers["coin_kinds"] = merged


def _paired_component_residuals(before, after, result, *, contextual=False):
    by_id = {fragment["fragment_id"]: fragment for fragment in after}
    summary = defaultdict(Counter)
    for original in before:
        reason = original.get("unresolved_reason")
        if reason not in RESIDUAL_ACTION_REASONS:
            if not contextual or not (original.get("unparsed_source_clauses") or original.get("partial_rule_coverage")):
                continue
            reason = "previously_partial"
        fragment = by_id[original["fragment_id"]]
        row = summary[reason]
        row["eligible"] += 1
        typed = any(result[key].effect_type != "unknown" for key in fragment.get("effect_ids", ()))
        partial = fragment.get("unparsed_source_clauses") or fragment.get("partial_rule_coverage")
        state = ("partially_typed" if partial else "typed_action") if typed else (
            "bound_context" if fragment.get("context_for_effect_ids") else
            "source_metadata" if fragment.get("passive_summary_evidence") else "unresolved"
        )
        row[state] += 1
        if original.get("effect_ids"):
            row["previous_selector_or_unknown"] += 1
    return summary


_RESIDUAL_FAMILY = {
    "opening_condition": re.compile(r"^(?:[-•]\s*)?(?:\[[^\]]+\]\s*)?(?:If|Unless|At|When)\b", re.I),
    "trailing_condition": re.compile(r"\b(?:gain|inflict|deal|apply|heal|consume)\b.+\b(?:if|unless|when)\b", re.I),
    "alternative": re.compile(r"\b(?:instead|otherwise|else)\b", re.I),
    "logical_connective": re.compile(r"\b(?:if|unless)\b.*\b(?:and|or|not)\b", re.I),
    "activation_limit": re.compile(r"\b(?:once|twice|times?|max)\b.*\b(?:turn|skill|encounter|coin)\b", re.I),
    "selector": re.compile(r"\b(?:least|most|lowest|highest|fastest|slowest|random|main target|all allies)\b", re.I),
}


def _remaining_family_counts(before, after, *, contextual=False):
    for prior, current in zip(before, after, strict=True):
        if prior.get("unresolved_reason") not in RESIDUAL_ACTION_REASONS and not (
            contextual and (prior.get("unparsed_source_clauses") or prior.get("partial_rule_coverage"))
        ):
            continue
        text = prior["source_text"]
        families = {key for key, pattern in (_RESIDUAL_FAMILY | {
            key: CLASS_PATTERNS[key] for key in ("scaling_bonus", "consume", "passive_trigger", "skill_replacement", "amplification")
        }).items() if pattern.search(text)}
        if prior["coin_index"] is not None:
            families.add("source_coin_ordinal")
        if re.search(r"^\[[^\]]+\]$", text) or text.endswith(":"):
            families.add("scoped_heading")
        if prior.get("unresolved_reason") == "execution_operation_requires_component_support":
            families.add("execution")
        if prior.get("effect_ids"):
            families.add("selector_or_unknown_operation")
        state = ("partially_typed" if current.get("unparsed_source_clauses") or current.get("partial_rule_coverage") else
                 "unresolved" if current.get("unresolved_reason") in RESIDUAL_ACTION_REASONS else
                 "bound_context" if current.get("context_for_effect_ids") else
                 "source_metadata" if current.get("passive_summary_evidence") else "typed_or_linked")
        yield from ((family, state) for family in sorted(families or {"other"}))


def _refine_deep_component_source(root, component, entity, wiki, current_cards, passive_articles, dictionary, *, contextual=False):
    cards = current_cards.get((component["kind"], catalog_name_key(entity["name"])), ())
    details, source = {}, None
    if len(cards) == 1:
        card_id, index_entry, index_name, _ = cards[0]
        details, source = wiki["current_stat_card"].get(f"{index_name}-{card_id}", ({}, None))
    if component["passive"]:
        if component["kind"] == "ego":
            return component["source_text"], None
        path = entity["source_html"]
        if path not in passive_articles:
            raw = read_limbusdeck_html(root / path)
            if sha(raw) != entity["source_snapshot_sha256"]:
                raise ValueError(f"Passive article does not match pinned snapshot: {path}")
            passive_articles[path] = identity_passive_articles(raw)
        article = passive_articles[path].get(component["source_text"])
        peer = current_passive_record(component, details)
        if not contextual:
            component["passive"] = refine_passive_requirement(component, article, peer, source, wiki["rules"].get("passive"))
        if not article:
            return None, None
        badges = {normalized(text) for text in article["summary_badges"]}
        for fragment in component["fragments"]:
            if not fragment.get("effect_ids") and normalized(fragment["source_text"]) in badges:
                fragment["unresolved_reason"] = "header_or_execution_metadata"
                fragment["passive_summary_evidence"] = {"source_snapshot_sha256": component["source_snapshot_sha256"],
                                                         "method": "passive_article_summary_badge"}
        return article["body"], corroborated_passive_boundaries(article["body"], peer, source, dictionary)
    if not any(coin["kind"] is None for coin in component.get("coins", ())):
        return None, None
    release = wiki["current_stat_table"]["meta"][0]["datetime"]
    if contextual and len(cards) == 1:
        details, source = wiki["context_current_stat_card"].get(f"{index_name}-{card_id}", ({}, None))
        release = wiki["context_current_stat_table"]["meta"][0]["datetime"]
    if not source:
        return None, None
    fields, evidence = current_catalog_skill_stats(component, card_id, index_entry, {}, details)
    if evidence.get("source_view") != "detail" or not fields.get("coin_kinds"):
        return None, None
    basis = {**source, **evidence, "source_release": release}
    origins = [coin["kind_evidence"] for coin in component["coins"]]
    _supplement_coin_kinds(component["numbers"], fields["coin_kinds"], basis, component["numeric_conflicts"], origins)
    if kinds := component["numbers"]["coin_kinds"]:
        for coin, kind, origin in zip(component["coins"], kinds, origins, strict=True):
            coin.update(kind=kind, kind_evidence=origin)
        component["numerical_evidence"]["coin_kinds"] = {"by_ordinal": origins}
    return None, None


def build_component_completion(root, *, deepen=False, contextual=False, dependent=False, semantic=False):
    """Enrich the latest pinned component run without regenerating its source corpus."""
    from src.mechanics.status_dictionary import load_status_dictionary

    dependent = dependent or semantic
    contextual = contextual or dependent
    deepen = deepen or contextual
    baseline_run = (SEMANTIC_COMPONENT_RUN if semantic else DEPENDENT_COMPONENT_RUN if dependent else CONTEXT_COMPONENT_RUN if contextual
                    else DEEP_COMPONENT_RUN if deepen else CRITICAL_COMPONENT_RUN)
    pinned = root / baseline_run
    loaded = load_component_staging(pinned)
    audit = read_json(pinned / "audit.json")
    tracked = audit["input_sha256"].copy()
    for filename in ("audit.json", "catalog_components.json", "mechanic_effects.jsonl"):
        tracked[(baseline_run / filename).as_posix()] = sha((pinned / filename).read_bytes())
    reviews = {}
    if semantic:
        raw = (root / SEMANTIC_REVIEWS).read_bytes()
        reviews = index_reviews(json.loads(line) for line in raw.splitlines() if line.strip())
        tracked[SEMANTIC_REVIEWS.as_posix()] = sha(raw)
        baseline_cohort = audit["component_completion"]["tracked_residual_cohort"].copy()
        comparison = load_component_staging(root / SEMANTIC_COMPARISON_RUN)
        for filename in ("audit.json", "catalog_components.json", "mechanic_effects.jsonl"):
            path = SEMANTIC_COMPARISON_RUN / filename
            tracked[path.as_posix()] = sha((root / path).read_bytes())
        for source_path in ("scripts/build_catalog_effects_staging.py", "src/mechanics/catalog_semantic_reviews.py",
                            "src/mechanics/catalog_components.py", "src/mechanics/resource_rules.py",
                            "src/mechanics/skill_execution.py", "src/mechanics/recommendation_evidence.py"):
            tracked[source_path] = sha((root / source_path).read_bytes())
    earlier_residual_ids = set()
    if contextual:
        earlier_catalog = DEEP_COMPONENT_RUN / "catalog_components.json"
        tracked[earlier_catalog.as_posix()] = sha((root / earlier_catalog).read_bytes())
        earlier_residual_ids = {
            fragment["fragment_id"] for part in read_json(root / earlier_catalog)["components"]
            for fragment in part["fragments"] if fragment.get("unresolved_reason") in RESIDUAL_ACTION_REASONS
        }
    if dependent:
        previous = CONTEXT_COMPONENT_RUN / "catalog_components.json"
        tracked[previous.as_posix()] = sha((root / previous).read_bytes())
        earlier_residual_ids &= {f["fragment_id"] for part in read_json(root / previous)["components"]
                                for f in part["fragments"] if f.get("unresolved_reason") in RESIDUAL_ACTION_REASONS
                                or f.get("unparsed_source_clauses") or f.get("partial_rule_coverage")}
    wiki, tables = (defaultdict(dict), {}) if dependent else _remaining_numeric_sources(root, tracked, deepen=deepen, contextual=contextual)
    table_cards = {} if deepen else _numeric_table_cards(tables)
    current_cards = {} if dependent else _current_numeric_cards(wiki, tables)
    compact_convention = audit["component_completion"]["compact_stat_convention"] if deepen else _compact_stat_convention(wiki, tables)
    catalog = loaded["catalog"]
    if semantic:
        reuse_exact_reviews(reviews, catalog["components"])
    entities = {(entry["kind"], entry["source_slug"]): entry for entry in catalog["entities"]}
    if semantic:
        reviewed_sources = {(component["source_html"], component["source_snapshot_sha256"])
                            for component in catalog["components"] if component["source_component_key"] in reviews}
        for path, digest in sorted(reviewed_sources):
            if sha(read_limbusdeck_html(root / path)) != digest:
                raise ValueError(f"Semantic review source snapshot mismatch: {path}")
    deck_coin_convention = audit["component_completion"]["deck_coin_convention"] if deepen else _deck_coin_convention(catalog, entities, wiki, current_cards)
    dictionary = load_status_dictionary(root)
    for entity in entities.values():
        dictionary.register_entity(root, entity["source_html"], entity["source_snapshot_sha256"], entity["source_url"])
    units = status_unit_evidence(dictionary.glossary, STATUS_RUN.as_posix())
    names = {name: dictionary.records[next(iter(ids))]["name"] for name, ids in dictionary.names.items() if len(ids) == 1}
    application_axes = paired_application_evidence(catalog["components"]) if deepen else None
    before = {row["effect_id"]: MechanicEffect(**row) for row in loaded["effects"]}
    by_component = defaultdict(list)
    for effect in before.values():
        by_component[effect.source_component_key].append(effect)
    after, residuals, families = {}, defaultdict(Counter), defaultdict(Counter)
    uncovered = Counter()
    numeric = defaultdict(lambda: defaultdict(Counter))
    coin_audit, readiness = defaultdict(Counter), defaultdict(Counter)
    current_coverage = defaultdict(Counter)
    by_entity = defaultdict(list)
    owner_skills = defaultdict(list)
    if deepen:
        for component in catalog["components"]:
            if not component["passive"]:
                owner_skills[component["kind"], component["source_slug"], catalog_name_key(component["name"])].append(
                    component["source_component_key"])
    passive_bodies = {}
    component_progress = defaultdict(Counter)
    context_cohort = Counter()
    context_links = 0
    baseline_gaps = Counter()
    passive_gates = defaultdict(Counter)
    for component in catalog["components"]:
        key = component["source_component_key"]
        entity_key = component["kind"], component["source_slug"]
        by_entity[entity_key].append(component)
        original = [{**fragment, "effect_ids": tuple(fragment.get("effect_ids", ()))} for fragment in component["fragments"]]
        gate_before = (component["passive"] or {}).get("mode")
        interaction_before = component["readiness"].get("critical_groups", {}).get("status_resource_interactions", {}).get("status")
        passive_body = None
        passive_boundaries = None
        if deepen and not dependent:
            passive_body, passive_boundaries = _refine_deep_component_source(root, component, entities[entity_key], wiki,
                                                                              current_cards, passive_bodies, dictionary,
                                                                              contextual=contextual)
        elif dependent and not semantic and component["passive"] and component["kind"] == "identity" and not component["sufficiently_structured"]:
            if entity_key not in passive_bodies:
                source = entities[entity_key]["source_html"]
                passive_bodies[entity_key] = identity_passive_bodies(read_limbusdeck_html(root / source))
            passive_body = passive_bodies[entity_key].get(component["source_text"])
        if not component["passive"]:
            if not deepen:
                _complete_component_numbers(component, entities[entity_key], wiki, table_cards, tables, current_cards,
                                            compact_convention, deck_coin_convention)
            for coin in component.get("coins", ()):
                coin_audit[component["category"]][coin["kind"] or "unknown"] += 1
            for field in ("offense_level", "defense_level", "attack_weight"):
                state = component["numeric_applicability"][field]
                numeric[component["category"]][field][state] += 1
                if state == "applicable" and component["numbers"].get(field) is not None:
                    numeric[component["category"]][field]["applicable_known"] += 1
        prior = by_component[key]
        if deepen and not contextual and interaction_before == "blocked":
            candidate_rows = [row for row in prior if row.effect_type in {"apply", "gain", "consume", "convert", "unknown",
                                                                         "gain_amplification", "amplify_application", "resource_change"}]
            baseline_gaps["missing_typed_interaction"] += not any(row.effect_type != "unknown" for row in candidate_rows)
            baseline_gaps["unknown_recipient"] += any(row.recipient == "unknown" for row in candidate_rows)
            baseline_gaps["unknown_unit"] += any(list(_unresolved_catalog_units(row)) for row in candidate_rows)
            baseline_gaps["unknown_trigger"] += any(row.trigger is None for row in candidate_rows)
            baseline_gaps["missing_or_conflicting_rule_link"] += any(
                not (reference := component.get("effect_references", {}).get(row.effect_id, {})).get("mechanic_definition_id")
                or reference.get("definition_match_status") == "definition_conflict" for row in candidate_rows)
            baseline_gaps["unparsed_action_or_condition"] += any(
                part.get("unresolved_reason") in {"unresolved_action_or_mixed_condition", "ambiguous_text_or_unbound_condition"}
                for part in original)
            baseline_gaps["unresolved_execution"] += any(
                part.get("unresolved_reason") == "execution_operation_requires_component_support" for part in original)
        if not deepen and component["passive"] and component["kind"] == "identity" and any(
            fragment.get("unresolved_reason") in RESIDUAL_ACTION_REASONS for fragment in original
        ):
            entity = entities[entity_key]
            if entity_key not in passive_bodies:
                passive_bodies[entity_key] = identity_passive_bodies(read_limbusdeck_html(root / entity["source_html"]))
            passive_body = passive_bodies[entity_key].get(component["source_text"])
        if semantic:
            refined = apply_reviews(component, prior, reviews.pop(key), dictionary) if key in reviews else prior
            context_links += sum(len(set(part.get("context_for_effect_ids", ())) - set(old.get("context_for_effect_ids", ())))
                                 for part, old in zip(component["fragments"], original, strict=True))
        else:
            refined = complete_source_fragments(component, prior, dictionary, units, names, passive_body=passive_body,
                                            deepen=deepen, application_axes=application_axes, passive_boundaries=passive_boundaries,
                                            contextual=contextual, dependent=dependent,
                                            skill_keys={name: matches[0] for (*owner, name), matches in owner_skills.items()
                                                        if tuple(owner) == entity_key and len(matches) == 1} if dependent else None)
        if deepen:
            if not contextual:
                refined = attach_component_rules(component, refined, dictionary)
            for index, row in enumerate(refined):
                if row == before.get(row.effect_id) or row.mechanics_verified:
                    continue
                conditions = list(row.conditions)
                for position, condition in enumerate(conditions):
                    if condition["condition_type"] != "skill_execution" or not condition.get("replacement_name"):
                        continue
                    matches = owner_skills.get((*entity_key, catalog_name_key(condition["replacement_name"])), ())
                    if len(matches) == 1 and not condition.get("replacement_component_key"):
                        conditions[position] = {**condition, "replacement_component_key": matches[0]}
                if conditions != row.conditions:
                    refined[index] = replace(row, conditions=conditions)
        indexed = {row.effect_id: row for row in refined}
        after.update(indexed)
        if not dependent:
            for reason, counts in _paired_component_residuals(original, component["fragments"], indexed, contextual=contextual).items():
                residuals[reason].update(counts)
        references = component.setdefault("effect_references", {})
        fragment_ids = {}
        for fragment in component["fragments"]:
            fragment_ids.update({identifier: fragment["fragment_id"] for identifier in fragment.get("effect_ids", ())})
        for identifier, effect in indexed.items():
            if effect == before.get(identifier):
                continue
            references[identifier] = {**references.get(identifier, {}), **dictionary.effect_references(effect),
                                      "fragment_id": fragment_ids.get(identifier), "interaction_role": interaction_role(effect)}
            if effect.effect_type == "consume":
                references[identifier].setdefault("actual_spent", None)
        component["mechanic_ids"] = sorted(set(component["component_rule_ids"]) | {
            ref["mechanic_definition_id"] for ref in references.values()
            if ref["mechanic_definition_id"] and ref["definition_match_status"] != "definition_conflict"
        })
        _count_component(component, prior, refined, current_coverage, numeric, uncovered, critical_data=True,
                         preserve_non_residual=True, strict_context=contextual)
        if dependent:
            for reason, counts in _paired_component_residuals(original, component["fragments"], indexed, contextual=True).items():
                residuals[reason].update(counts)
        for family, state in _remaining_family_counts(original, component["fragments"], contextual=contextual):
            families[family][state] += 1
        if contextual:
            eligible = [fragment for fragment in original if fragment["fragment_id"] in earlier_residual_ids]
            for counts in _paired_component_residuals(eligible, component["fragments"], indexed, contextual=True).values():
                context_cohort.update(counts)
        component["readiness"]["critical_groups"] = component_readiness(component, refined, entities[entity_key], deepen=deepen)
        if deepen and interaction_before == "blocked":
            state = component["readiness"]["critical_groups"].get("status_resource_interactions", {}).get("status", "not_applicable")
            component_progress[component["category"]][state] += 1
        if deepen and component["passive"]:
            passive_gates[component["category"]][f"{gate_before or 'unknown'}_to_{component['passive']['mode'] or 'unknown'}"] += 1
        for group, profile in component["readiness"]["critical_groups"].items():
            readiness[group][profile["status"]] += 1
    if reviews:
        raise ValueError(f"Unknown semantic review components: {sorted(reviews)}")
    coverage = audit["coverage"]
    for category, counts in current_coverage.items():
        numeric_baseline = audit["numeric_fields"].get(category, {})
        for field in ("offense_level", "defense_level", "attack_weight", "coin_kinds"):
            if field in numeric_baseline:
                numeric[category][field]["baseline_known"] = numeric_baseline[field]["known"]
        for field in ("after_sufficient", "after_with_typed_effect", "after_fragments_with_typed_effect"):
            coverage[category][f"baseline_{field.removeprefix('after_')}"] = coverage[category][field]
            coverage[category][field] = counts[field]
        audit["numeric_fields"][category] = numeric[category]
    for key, entity in entities.items():
        entity["sufficiently_structured"] = bool(entity["target_standard_verified"] and entity["sinner"]
            and by_entity[key] and all(part["sufficiently_structured"] for part in by_entity[key])
            and all(entity["fields"].get(field) for field in (("hp", "speed_min", "speed_max", "defense_level",
            "physical_resistances") if key[0] == "identity" else ("sin_resource_cost", "sin_resistances", "awakening_sp_cost"))))
        if deepen:
            entity["incomplete_component_keys"] = [part["source_component_key"] for part in by_entity[key]
                                                    if not part["sufficiently_structured"]]
    for kind in ("identity", "ego"):
        coverage[kind]["baseline_sufficient"] = coverage[kind]["after_sufficient"]
        coverage[kind]["after_sufficient"] = sum(entry["sufficiently_structured"] for entry in entities.values() if entry["kind"] == kind)
    paired = sorted(before.keys() & after.keys())
    audit.update(input_sha256=dict(sorted(tracked.items())), fragment_reasons=dict(sorted(uncovered.items())),
                 after=_effect_summary(after.values()), before=_effect_summary(before.values()),
                 paired_before=_effect_summary(before[key] for key in paired), paired_after=_effect_summary(after[key] for key in paired))
    audit["component_completion"] = {
        "baseline_run": baseline_run.as_posix(), "comparable_components": len(catalog["components"]),
        "comparable_fragments": sum(len(component["fragments"]) for component in catalog["components"]),
        "paired_effect_ids": len(paired), "refined_effect_ids": sum(before[key] != after[key] for key in paired),
        "new_typed_effect_ids": sum(row.effect_type != "unknown" for key, row in after.items() if key not in before),
        "residuals": dict(residuals), "residual_families": dict(sorted(families.items())),
        "coin_ordinals_and_kinds": dict(coin_audit), "critical_groups": dict(readiness),
        "compact_stat_convention": compact_convention,
        "deck_coin_convention": deck_coin_convention,
        "optional_numeric_source_errors": dict(wiki["source_errors"]),
    }
    if deepen:
        relations = {row["evidence_effect_id"]: row for row in skill_relations(after.values())
                     if row["evidence_effect_id"] not in before or
                     (semantic and before[row["evidence_effect_id"]] != after[row["evidence_effect_id"]])}
        if semantic:
            catalog["skill_relations"] = [row for row in catalog["skill_relations"]
                                          if before.get(row["evidence_effect_id"]) == after.get(row["evidence_effect_id"])]
        catalog["skill_relations"].extend(relations[key] for key in sorted(relations))
        audit["skill_relations"] = dict(Counter(row["operation"] for row in catalog["skill_relations"]))
        audit["component_completion"].update(blocked_component_transitions=dict(component_progress),
                                              blocked_component_baseline_gaps=dict(baseline_gaps),
                                              passive_gate_transitions=dict(passive_gates), application_axis_controls=application_axes)
    if contextual:
        audit["component_completion"]["tracked_residual_cohort"] = dict(context_cohort)
    if dependent:
        catalog["skill_transition_projection"] = True
        kinds = Counter()
        for key, row in after.items():
            if row == before.get(key):
                continue
            for item in row.conditions:
                if item["condition_type"] == "dependent_action":
                    kinds[item["operation"]] += 1
                elif item["condition_type"] == "skill_execution" and item.get("form_transition"):
                    kinds["scheduled_skill_form" if item.get("scheduled_at") else "skill_form"] += 1
                elif item["condition_type"] in {"source_action_replacement", "source_selector_modifier"}:
                    kinds[item["condition_type"]] += 1
                elif item["condition_type"] == "status_conversion" and "value_transfer" in item:
                    kinds["stock_form_conversion"] += 1
        audit["component_completion"]["dependent_operations"] = dict(sorted(kinds.items()))
        audit["component_completion"]["optional_numeric_source_errors"] = read_json(pinned / "audit.json")["component_completion"]["optional_numeric_source_errors"]
    if semantic:
        reviewed = [part for component in catalog["components"] for part in component["fragments"] if "semantic_review" in part]
        audit["component_completion"]["semantic_reviews"] = {
            "new_addressed_effects": sum(row.semantic_review_status == "source_interpreted" for key, row in after.items()
                                         if key not in before),
            "new_automatic_effects": sum(row.semantic_review_status != "source_interpreted" for key, row in after.items()
                                         if key not in before),
            "refined_effects": sum(before[key] != after[key] for key in paired),
            "reviewed_fragments": len(reviewed),
            "context_bindings": sum(bool(part.get("context_for_effect_ids")) for part in reviewed),
            "new_context_links": context_links,
            "remaining_review_causes": dict(Counter(part["semantic_review"]["cause"] for part in reviewed
                                                     if part["semantic_review"]["remaining"])),
            "baseline_tracked_residual_cohort": baseline_cohort,
        }
        audit["component_completion"]["semantic_delta"] = semantic_review_delta(comparison, catalog, after)
    return [after[key].to_dict() for key in sorted(after)], audit, catalog


def semantic_review_delta(comparison, catalog, effects):
    """Compare the cumulative review manifest to the previous published semantic run."""
    old_effects = {row["effect_id"]: row for row in comparison["effects"]}
    if old_effects.keys() - effects.keys():
        raise ValueError("Semantic run lost effect IDs from the previous published run")
    edited = {key for key in old_effects if old_effects[key] != effects[key].to_dict()}
    if any(old_effects[key]["mechanics_verified"] for key in edited):
        raise ValueError("Semantic run changed independently verified effects")
    new = effects.keys() - old_effects.keys()
    changed_effects = new | edited
    changed = {effects[key].source_component_key for key in changed_effects}
    context_links = 0
    reviewed = 0
    transitions = Counter()
    newly_blocked = []
    for before, after in zip(comparison["catalog"]["components"], catalog["components"], strict=True):
        key = before["source_component_key"]
        if after["source_component_key"] != key:
            raise ValueError(f"Semantic run changed component identity: {key}")
        prior_state = before["readiness"]["critical_groups"].get("status_resource_interactions", {}).get("status")
        state = after["readiness"]["critical_groups"].get("status_resource_interactions", {}).get("status")
        if prior_state == "blocked":
            transitions[state or "not_applicable"] += 1
        elif state == "blocked":
            newly_blocked.append(key)
        for source, current in zip(before["fragments"], after["fragments"], strict=True):
            links = set(current.get("context_for_effect_ids", ())) - set(source.get("context_for_effect_ids", ()))
            context_links += len(links)
            if (links or set(current.get("effect_ids", ())) & changed_effects
                    or source.get("semantic_review") != current.get("semantic_review")):
                changed.add(key)
                reviewed += 1
    return {
        "comparison_run": SEMANTIC_COMPARISON_RUN.as_posix(),
        "new_effects_by_origin": dict(Counter(effects[key].semantic_review_status for key in sorted(new))),
        "refined_effects": len(edited), "context_links": context_links, "reviewed_fragments": reviewed,
        "duplicate_rows_suppressed": sum(any(item["condition_type"] == "source_duplicate_effect"
                                             for item in effects[key].conditions) for key in edited),
        "reviewed_components": len(changed),
        "reviewed_cards": len({(part["kind"], part["source_slug"]) for part in catalog["components"]
                               if part["source_component_key"] in changed}),
        "completed_components": sorted(after["source_component_key"] for before, after in zip(
            comparison["catalog"]["components"], catalog["components"], strict=True
        ) if after["sufficiently_structured"] and not before["sufficiently_structured"]),
        "blocked_component_transitions": dict(sorted(transitions.items())),
        "newly_blocked_components": sorted(newly_blocked),
    }


def build_component_staging(root, *, critical_data=False):
    """Apply the loaded registry to the existing Identity and E.G.O corpus in one run."""
    from src.data_import.ego_threadspin_evidence import load_threadspin_iv_review
    from src.mechanics.ego_selection import LOCAL_REVIEW, sp_cost_evidence
    from src.mechanics.status_dictionary import load_status_dictionary
    from src.recommender.team_mechanical_analysis import POISE_COIN_POWER_EVIDENCE, reviewed_catalog_thresholds

    tracked = {path.as_posix(): sha((root / path).read_bytes()) for path in (
        BUILD_RUN, STATUS_RUN, IDENTITY_INDEX, IDENTITY_SEED, IDENTITY_MAPPING, EGO_CATALOG, IDENTITY_REVIEW,
        EGO_REVIEW, EGO_TIER_AUDIT, LOCAL_REVIEW, VIDEO_REVIEW, POISE_COIN_POWER_EVIDENCE,
        STATUS_RUN.parent / "html/status-dictionary.html.gz",
    )}
    critical = _critical_inputs(root, tracked) if critical_data else {}
    corpus = list(source_files(root, tracked))
    if critical:
        corpus = [(kind, slug, critical["deck_identity"][slug][0], groups, path)
                  if kind == "identity" and not snapshot.get("skills") and slug in critical["deck_identity"]
                  else (kind, slug, snapshot, groups, path) for kind, slug, snapshot, groups, path in corpus]
    dictionary = load_status_dictionary(root)
    for _, _, snapshot, _, _ in corpus:
        source = snapshot["source_snapshot"]
        dictionary.register_entity(root, source["html_file"], source["sha256"], snapshot["source_url"])
    identity_sources = {slug: snapshot for kind, slug, snapshot, _, _ in corpus if kind == "identity"}
    forms = catalog_form_snapshots(identity_sources, dictionary)
    names = tuple(sorted({row["name"] for row in dictionary.records.values()}))
    units = status_unit_evidence(dictionary.glossary, STATUS_RUN.as_posix())
    reviewed_thresholds = reviewed_catalog_thresholds(root)
    identity_index = {item["external_slug"]: item for item in rows(root / IDENTITY_INDEX)}
    seed = {item["id_code"]: item for item in rows(root / IDENTITY_SEED)}
    mappings = {item["source_slug"]: item for item in rows(root / IDENTITY_MAPPING)}
    ego_index = {item["source_slug"]: item for item in rows(root / EGO_CATALOG)}
    identity_reviews = read_json(root / IDENTITY_REVIEW)["records"]
    ego_reviews = read_json(root / EGO_REVIEW)["records"]
    ego_mechanics = read_json(root / LOCAL_REVIEW)
    catalog = {"entities": [], "components": [], "skill_relations": []}
    effects, prior_effects = {}, {}
    category = defaultdict(Counter)
    numeric = defaultdict(lambda: defaultdict(Counter))
    uncovered = Counter()
    archetypes = defaultdict(lambda: {"effects": 0, "components": set(), "entities": set(), "example": None})
    source_only = {"identity": set(), "ego": set()}
    for kind, slug, snapshot, groups, json_path in corpus:
        original_snapshot = snapshot
        source_only[kind].add(slug)
        source = snapshot["source_snapshot"]
        raw = read_limbusdeck_html(root / source["html_file"])
        identity = kind == "identity"
        if identity:
            snapshot = forms[slug]
            if not snapshot.get("alternative_skills"):
                alternatives = visible_identity_form_skills(raw)
                if alternatives:
                    snapshot = {**snapshot, "alternative_skills": list(alternatives)}
            groups = (*groups, ("alternative_skills", "identity_skill", "effects_text"))
        elif snapshot["corrosion"].get("extraction_status") == "absent_in_source":
            snapshot = {**snapshot, "corrosion": None}

        values, skill_numbers, view = catalog_detail_fields(raw, kind, snapshot)
        issues = []
        mapping = mappings.get(slug, {})
        review = {}
        mechanic_review = {}
        tier_exception = None
        iv_source = None
        numerical_evidence = {}
        calculator = {}
        if identity:
            reviewed = identity_reviews.get(slug, {})
            if reviewed.get("source_snapshot") == source and reviewed.get("staging_sha256") == tracked[json_path]:
                review = reviewed["fields"]
            level_review = review.get("source_standard.identity_level", {})
            if view["identity_level"] is None and level_review.get("status") == "verified_target":
                view["identity_level"] = level_review.get("target_value")
                values["level_method"] = "pinned_independent_field_review"
            elif view["identity_level"] is not None:
                values["level_method"] = "shown_base_defense_level"
            if critical:
                calculator = _calculator_levels(slug, skill_numbers, critical.get("deck_control", {}).get("clash-calculator"))
                if view["identity_level"] is None and any(group == "skills" for group, _ in calculator):
                    view["identity_level"] = 65
                    values["level_method"] = "limbusdeck_documented_skill_card_calculator_view"
                defense = critical.get("wiki_index", {}).get("identity-defense")
                if defense and (entry := defense[0].get(catalog_name_key(snapshot["identity_name"]))) and re.fullmatch(r"[+−-]?\d+", entry["Defense Mod"]):
                    from src.mechanics.combat_rules import skill_level

                    delta = int(entry["Defense Mod"].replace("−", "-"))
                    projected = skill_level(65, delta)
                    numerical_evidence["defense_level"] = {**defense[1], "lookup_row": entry,
                        "base_level": 65, "modifier": delta, "method": "verified_rule_M04_projection"}
                    if values["defense_level"] in (None, projected):
                        values.update(defense_level=projected, defense_level_base=65, defense_level_modifier=delta)
                    else:
                        numerical_evidence["defense_level"]["conflict"] = {"display": values["defense_level"], "projection": projected}
            reviewed_values = _reviewed_numeric(values, review, "")
            owner = seed.get(mapping.get("local_id_code"), {}).get("sinner") or identity_index.get(slug, {}).get("sinner")
            if not owner:
                owner = next((name for name in analysis_sinners() if slug.endswith(f"-{name.lower().replace(' ', '-')}")), None)
            label = snapshot["identity_name"]
            if len(snapshot["skills"]) != 3 or not snapshot["passives"] or not snapshot["defense_skills"]:
                issues.append("missing_main_skill_defense_or_passive")
            if any(not row.get("text") for row in (*snapshot["passives"], *snapshot["defense_skills"])):
                issues.append("component_text_missing")
        else:
            index = ego_index.get(slug, {})
            owner, label = index.get("sinner"), snapshot.get("display_name")
            candidate = ego_mechanics.get(slug, {})
            if candidate.get("source_html_sha256") == source["sha256"]:
                mechanic_review = candidate
            wiki_entry = critical.get("wiki_ego", {}).get(slug)
            wiki = wiki_entry[0] if wiki_entry and wiki_entry[0] and catalog_name_key(wiki_entry[0]["display_name"]) == catalog_name_key(label) else None
            reference_cost = _indexed_ego_cost(label, critical)
            sp = sp_cost_evidence(snapshot, mechanic_review, mode_reference=reference_cost)
            values = {"slot": index.get("grade"), "risk_level": index.get("grade"),
                      "sin_resource_cost": snapshot.get("resource_cost") or None,
                      "sin_resistances": snapshot.get("resistance_display") or None,
                      "sanity_display": snapshot.get("sanity_display"), "awakening_sp_cost": sp["awakening"]["cost"],
                      "corrosion_sp_cost": sp["corrosion"]["cost"],
                      "corrosion_presence": "shown" if view["corrosion_section_present"] else "absent_in_snapshot"}
            if slug in ego_reviews:
                review = load_threadspin_iv_review(root / EGO_REVIEW, catalog_path=root / EGO_CATALOG,
                                                    source_slug=slug)["records"][slug]["fields"]
            reviewed_values = {name: row for name, row in review.items() if row["status"] in {"verified_iv", "conflict"}}
            reviewed_values["sp_cost_evidence"] = sp
            if mechanic_review:
                reviewed_values["mechanic_source_review"] = mechanic_review
            if slug in EGO_TIER_EXCEPTIONS:
                tier_exception = {"status": EGO_TIER_EXCEPTIONS[slug], "observed_threadspin": 5,
                                  "source": EGO_TIER_AUDIT.as_posix(), "anchor": "докази-за-записами"}
                issues.append(tier_exception["status"])
            if review.get("corrosion.description_raw", {}).get("status") == "verified_iv" and not view["corrosion_section_present"]:
                values["corrosion_presence"] = "not_applicable"
            for cost in ("awakening_sp_cost", "corrosion_sp_cost"):
                if review.get(cost, {}).get("status") == "verified_iv":
                    values[cost] = review[cost]["iv_value"]
            if reference_cost.get("corrosion") == "N/A" and not view["corrosion_section_present"]:
                values["corrosion_presence"] = "not_applicable"
            if wiki:
                mode_costs = wiki["mode_costs"]
                if mode_costs.get("sin"):
                    numerical_evidence["sin_resource_cost"] = {**wiki_entry[1], "displayed_original": values["sin_resource_cost"],
                                                              "wiki_value": mode_costs["sin"], "scope": "base_ego_use"}
                    if mode_costs["sin"] != values["sin_resource_cost"]:
                        numerical_evidence["sin_resource_cost"]["status"] = "source_conflict"
                if wiki["overclock_cost"]:
                    numerical_evidence["overclock_cost"] = {**wiki_entry[1], "scope": "manual_overclock"}
                    values["overclock_cost"] = wiki["overclock_cost"]
            needs_iv = bool(tier_exception or any(not row.get("description_raw") for row in snapshot["alternative_skills"]))
            if needs_iv and wiki and wiki["passive"] and wiki["passive"]["description_raw"] and wiki["awakening"]["description_raw"] and (
                bool(wiki["corrosion"]) == bool(snapshot["corrosion"]) and
                [catalog_name_key(row["name"]) for row in wiki["alternative_skills"]] ==
                [catalog_name_key(row["name"]) for row in snapshot["alternative_skills"]]
            ):
                iv_source = wiki_entry[1]
                snapshot = {**snapshot, **{group: wiki[group] for group, _, _ in EGO_GROUPS}}
                issues = [issue for issue in issues if not tier_exception or issue != tier_exception["status"]]
            if not snapshot["awakening"].get("description_raw") or not snapshot["passive"].get("description_raw") or any(
                not row.get("description_raw") for row in snapshot["alternative_skills"]
            ) or snapshot["corrosion"] and not snapshot["corrosion"].get("description_raw"):
                issues.append("component_text_missing")
        if unquote(view.get("canonical_url") or "") != unquote(source["url"]):
            issues.append("source_view_url_mismatch")
        standard, target, target_verified = source_standard(kind, view, values, issues)
        if iv_source:
            standard = {"threadspin": 4, "upgrade_method": "explicit_wiki_threadspin_iv_panel"}
            target_verified = True
            if numerical_evidence.get("sin_resource_cost", {}).get("status") == "source_conflict":
                # Keep both prices available for review. The aggregate cost is not a mode-specific IV price.
                values["sin_resource_cost"] = None
        snapshot = {**snapshot, "source_standard": standard, "target_standard": target}
        if iv_source:
            snapshot.update(source_url=iv_source["url"], source_snapshot=iv_source, source_html_sha256=iv_source["sha256"])
        source_record = {"kind": kind, "source_slug": slug, "source_url": source["url"], "source_html": source["html_file"],
                         "source_json": json_path, "source_snapshot_sha256": source["sha256"],
                         "collected_at_utc": source["retrieved_at_utc"], "source_standard": standard,
                         "target_standard": target, "target_standard_verified": target_verified,
                         "tier_exception": tier_exception, "eligible_for_target_interactions": tier_exception is None or iv_source is not None}
        restored_identity = identity and (root / source["html_file"]).suffix == ".gz"
        if restored_identity:
            source_record.update(source_json=None, prior_source_json=json_path)
        entity = {**source_record, "name": label, "sinner": owner, "local_id_code": mapping.get("local_id_code") or None,
                  "mapping_status": mapping.get("mapping_status", "unmapped") if identity else "source_catalog",
                  "fields": values, "source_view": view, "view_issues": issues, "field_reviews": reviewed_values,
                  "numerical_evidence": numerical_evidence, "iv_component_source": iv_source,
                  "restored_playable_source": restored_identity}
        catalog["entities"].append(entity)
        entity_type = "identity" if identity else "ego"
        category[entity_type].update(available=1, before_processed=bool(snapshot.get("skills")) if identity else True,
                                     after_processed=1)
        components = {}
        prior = []
        if identity:
            snapshot = {**snapshot, "skills": [
                {**item, "effects_text": item.get("effects_text") or skill_numbers["skills", index].get("visible_effect_text")}
                for index, item in enumerate(snapshot["skills"])
            ]}
        options = {"named_statuses": names, "include_quantified_status": True, "include_scaling": True,
                   "resource_units": units, "include_fixed_semantics": True, "include_recipient_selections": True}
        recovered = defaultdict(list)
        fake_roster = {slug: {"id_code": slug}}
        snapshots = {slug: snapshot} if identity else {}
        assignments = [] if identity else [{"sinner": owner, "ego_record": {"source_slug": slug, "parsed": snapshot}}]
        if identity:
            for group, source_type, text_key in groups:
                source_before = forms[slug] if group == "alternative_skills" else original_snapshot
                items = group_components(source_before, group)
                prior.extend(component_effects(slug, snapshot, items, group=group,
                                               entity_type=source_type, text_key=text_key, **options))
                if len(items) < len(group_components(snapshot, group)):
                    for effect in component_effects(slug, snapshot, group_components(snapshot, group), group=group,
                                                    entity_type=source_type, text_key=text_key, **options):
                        if int(effect.source_component_key.rsplit(":", 1)[-1]) >= len(items):
                            recovered[effect.source_component_key].append(effect)
            if snapshot["skills"] != original_snapshot["skills"]:
                for effect in component_effects(slug, snapshot, snapshot["skills"], group="skills",
                                                entity_type="identity_skill", text_key="effects_text", **options):
                    index = int(effect.source_component_key.rsplit(":", 1)[-1])
                    if not original_snapshot["skills"][index].get("effects_text"):
                        recovered[effect.source_component_key].append(effect)
            for support in ((), (slug,)):
                prior.extend(row["effect"] for row in _pinned_recipient_evidence(fake_roster, snapshots, support, dictionary, ()))
        else:
            prior.extend(row["effect"] for row in ego_effects(snapshot, mechanic_review if not iv_source else {}, **options))
        resource_entries = []
        execution = []
        for support in (((), (slug,)) if identity else ((),)):
            ammunition = catalog_ammunition_evidence(fake_roster, snapshots, support, assignments, dictionary, include_shared=True)
            resource_entries.extend(row for part in ammunition["components"] for row in part["effects"])
            execution.extend(catalog_execution_evidence(fake_roster, snapshots, support, assignments, dictionary, ammunition)["effects"])
        specialized = {row["effect"]["effect_id"]: row for row in [*resource_entries, *execution]}
        for row in specialized.values():
            effect = MechanicEffect(**row["effect"])
            group, position = effect.source_component_key.rsplit(":", 2)[1:]
            if identity and group == "alternative_skills" and int(position) >= len(forms[slug].get(group) or ()):
                recovered[effect.source_component_key].append(effect)
            else:
                prior.append(effect)
        relations = list(skill_relations(MechanicEffect(**row["effect"]) for row in execution))
        by_target = {row["target_component_key"]: row for row in relations if row["operation"] in {"replace_skill", "follow_up_skill"}
                     and row["target_component_key"]}
        catalog["skill_relations"].extend(relations)
        for group, source_type, text_key in groups:
            for index, item in enumerate(group_components(snapshot, group)):
                key = f"{slug}:{group}:{index}"
                prefix = f"{group}.{index}." if identity or group == "alternative_skills" else f"{group}."
                text = item.get(text_key) or None
                gate = passive_requirement(kind, item, text or "") if group in {"passives", "passive"} else None
                local_stats = skill_numbers.get((group, index), {}) if not iv_source else {}
                numbers, conflicts = _component_numbers(item, local_stats) if not gate else ({}, {})
                field_reviews = _reviewed_numeric(numbers, review, prefix)
                number_sources = {}
                if not gate and critical:
                    if (projection := calculator.get((group, index))) and numbers["offense_level"] in (None, projection["offense_level"]):
                        numbers.update({key: value for key, value in projection.items() if key != "evidence"})
                        number_sources["offense_level"] = projection["evidence"]
                    if identity and (comparison := critical.get("wiki_identity", {}).get(slug)):
                        if supplemental := comparison[0].get(catalog_name_key(item.get("name"))):
                            number_sources.update(_merge_skill_evidence(numbers, supplemental, comparison[1], conflicts))
                    elif not identity and wiki:
                        matches = [row for row in group_components(wiki, group) if catalog_name_key(row.get("name")) == catalog_name_key(item.get("name"))]
                        if len(matches) == 1:
                            number_sources.update(_merge_skill_evidence(numbers, matches[0], wiki_entry[1], conflicts))
                    if identity and numbers["attack_weight"] is None:
                        retained, lineage = _seed_skill_excerpt(seed.get(mapping.get("local_id_code")), group, index, item, numbers)
                        if retained:
                            numbers.update(retained)
                            number_sources["attack_weight"] = lineage
                relation = by_target.get(key)
                if group == "alternative_skills" and not relation:
                    parent_index = next((i for i, parent in enumerate(snapshot.get("skills") or ())
                                         if parent["slot"] == item.get("slot")), None)
                    parent_group = "skills" if identity else "awakening"
                    source_relation = item.get("source_relation_text") if critical_data else None
                    candidates = [f"{slug}:{source_group}:{position}" for source_group in ("defense_skills", "passives")
                                  for position, candidate in enumerate(snapshot.get(source_group) or ())
                                  if source_relation and candidate.get("name") and re.search(
                                      rf"(?<!\w){re.escape(candidate['name'])}(?!\w)", source_relation, re.I)]
                    trigger_key = candidates[0] if len(candidates) == 1 else None
                    anchor = f"{slug}:{parent_group}:{parent_index if identity else 0}" if parent_index is not None or not identity else None
                    relation = {"source_component_key": trigger_key or anchor, "target_component_key": key,
                                "operation": "conditional_alternative" if source_relation else "alternative_available", "trigger": None,
                                "condition": {"source_tab_or_card": item.get("name"), "activation_condition": source_relation,
                                              "trigger_component_key": trigger_key},
                                "evidence_effect_id": None}
                    if trigger_key:
                        relation["source_card_component_key"] = anchor
                    catalog["skill_relations"].append(relation)
                component = {**source_record, "source_component_key": key, "group": group, "source_entity_type": source_type,
                             "category": _source_category(kind, group, item, key, by_target), "name": item.get("name"),
                             "sinner": owner, "source_slot": item.get("slot"), "source_text": text,
                             "extraction_status": item.get("extraction_status", "html_visible" if text else "missing"),
                             "extraction_method": "limbusdeck_pinned_html_and_parsed_snapshot", "numbers": numbers,
                             "source_skill_id": numbers.get("calculator_skill_id"), "numeric_conflicts": conflicts,
                             "field_reviews": field_reviews, "passive": gate,
                             "conditional_skill": relation, "random_target": bool(not identity and not gate and
                                 text and re.search(r"\[Indiscriminate\]|targets randomly", text, re.I))}
                if critical:
                    component["numerical_evidence"] = number_sources
                    component["readiness_enabled"] = True
                if iv_source:
                    component.update(source_url=iv_source["url"], source_html=iv_source["html_file"],
                                     source_snapshot_sha256=iv_source["sha256"], collected_at_utc=iv_source["retrieved_at_utc"],
                                     extraction_method="wiki_explicit_threadspin_iv_panel", source_panel=wiki["wiki_panel_id"],
                                     source_json=None, prior_source_json=json_path)
                component["source_text_available_before"] = bool(text) and (
                    not identity or group != "alternative_skills" or index < len(forms[slug].get(group) or ())
                )
                if group == "skills" and text and not original_snapshot[group][index].get("effects_text"):
                    component["extraction_method"] = "limbusdeck_visible_effect_panel"
                    component["source_text_available_before"] = False
                component["component_rule_ids"] = sorted(dictionary.component_rule_ids.get((key, source["sha256"]), ()))
                html_rows = (item.get("source_rows", ()) if iv_source else _component_effect_rows(raw, item, text)) if text and not gate else ()
                if text and not gate and numbers["coin_count"] is not None and not iv_source:
                    if not html_rows:
                        html_rows = labeled_effect_rows(raw, text, numbers["coin_count"], allow_empty_coins=True)
                    observed_kinds = coin_kinds(html_rows, numbers["coin_count"])
                    if numbers["coin_kinds"] is None:
                        numbers["coin_kinds"] = observed_kinds
                component["fragments"] = source_fragments(key, component, html_rows)
                if critical_data and group in {"awakening", "corrosion", "alternative_skills"} and not identity:
                    component["cost_adjustments"] = list(ego_cost_adjustments(component["fragments"]))
                components[key] = component

        by_component_before = defaultdict(list)
        by_component_after = defaultdict(list)
        for effect in prior:
            component = components[effect.source_component_key]
            before = dictionary.refine_effect(effect, reviewed_thresholds)
            by_component_before[effect.source_component_key].append(before)
            prior_effects[effect.effect_id] = before
        for key, component in components.items():
            fragments = component["fragments"]
            before = by_component_before[key]
            recovered_effects = recovered[key]
            explicit = [*recovered_effects, *explicit_component_actions(
                component, fragments, dictionary, [*before, *recovered_effects], critical_data=critical_data,
                status_units=units,
            )]
            for original in [*before, *explicit]:
                fragment = locate_fragment(original, fragments)
                effect = refine_component_effect(original, component, fragment, dictionary, reviewed_thresholds)
                if effect.effect_id in effects:
                    raise ValueError(f"Duplicate effect ID: {effect.effect_id}")
                effects[effect.effect_id] = effect
                by_component_after[key].append(effect)
                references = dictionary.effect_references(effect)
                if effect.effect_id in specialized:
                    references = {**references, "mechanic_definition_id": specialized[effect.effect_id]["mechanic_definition_id"],
                                  "definition_match_status": "source_component_instruction"}
                if fragment:
                    fragment.setdefault("effect_ids", []).append(effect.effect_id)
                component.setdefault("effect_references", {})[effect.effect_id] = {**references,
                    "fragment_id": fragment["fragment_id"] if fragment else None, "interaction_role": interaction_role(effect)}
                if effect.effect_type == "consume":
                    component["effect_references"][effect.effect_id]["actual_spent"] = None
                identifier = references["mechanic_definition_id"]
                if identifier and effect.effect_type != "unknown" and references["definition_match_status"] != "definition_conflict":
                    coverage = archetypes[identifier]
                    coverage["effects"] += 1
                    coverage["components"].add(key)
                    coverage["entities"].add(slug)
                    if coverage["example"] is None:
                        coverage["example"] = {"effect_id": effect.effect_id, "source_component_key": key,
                                               "source_text": effect.source_text, "source_url": effect.source_url}
            component["mechanic_ids"] = sorted(set(component["component_rule_ids"]) | {
                ref["mechanic_definition_id"] for ref in component.get("effect_references", {}).values()
                if ref["mechanic_definition_id"] and ref["definition_match_status"] != "definition_conflict"
            })
            _count_component(component, before, by_component_after[key], category, numeric, uncovered, critical_data=critical_data)
            catalog["components"].append(component)
        for field, value in values.items():
            numeric[entity_type][field]["eligible"] += 1
            numeric[entity_type][field]["known"] += value is not None and value != {}
        # Whole-entity sufficiency requires every applicable local component and entity fields.
        entity_fields = ("hp", "speed_min", "speed_max", "defense_level", "physical_resistances") if identity else (
            "sin_resource_cost", "sin_resistances", "awakening_sp_cost",
        )
        entity["sufficiently_structured"] = bool(target_verified and owner and all(values[field] for field in entity_fields)
                                                and all(part["sufficiently_structured"] for part in components.values()))
        category[entity_type]["after_sufficient"] += entity["sufficiently_structured"]

    for kind, index in (("identity", identity_index), ("ego", ego_index)):
        missing = sorted(set(index) - source_only[kind])
        category[kind]["available"] += len(missing)
        catalog[f"{kind}_index_only"] = missing
    if critical:
        mapped = {row["local_id_code"] for row in catalog["entities"] if row["kind"] == "identity" and row["local_id_code"]}
        playability_path = INTERIM / "identity_playability_audit_v2.csv"
        tracked[playability_path.as_posix()] = sha((root / playability_path).read_bytes())
        playability = {row["id_code"]: row["playability_status"] for row in rows(root / playability_path)}
        catalog["identity_seed_only"] = [{**{field: row[field] for field in ("id_code", "display_name", "sinner", "source_url")},
                                         "playability_status": playability.get(key, "unknown")}
                                        for key, row in sorted(seed.items()) if key not in mapped]
    audit = {"schema_version": "catalog_components_v1", "coverage": {key: dict(row) for key, row in sorted(category.items())},
             "input_sha256": dict(sorted(tracked.items())), "fragment_reasons": dict(sorted(uncovered.items())),
             "before": _effect_summary(prior_effects.values()), "after": _effect_summary(effects.values()),
             "paired_before": _effect_summary(prior_effects[key] for key in effects if key in prior_effects),
             "paired_after": _effect_summary(effects[key] for key in effects if key in prior_effects),
             "numeric_fields": numeric, "skill_relations": Counter(row["operation"] for row in catalog["skill_relations"]),
             "source_standard": {kind: dict(Counter(str(row["source_standard"]) for row in catalog["entities"] if row["kind"] == kind))
                                 for kind in ("identity", "ego")},
             "archetypes": {key: {**row, "components": len(row["components"]), "entities": len(row["entities"])}
                            for key, row in sorted(archetypes.items())},
             "examples": _published_source_examples(read_json(root / BUILD_RUN), catalog["entities"], catalog["components"],
                                                    read_json(root / VIDEO_REVIEW))}
    if critical:
        audit["critical_completion"] = _critical_delta(root, catalog, effects, numeric, category)
        audit["critical_source_errors"] = critical.get("errors", {})
    return [effects[key].to_dict() for key in sorted(effects)], audit, catalog


def analysis_sinners():
    from src.recommender.ego_recommender import SINNER_KEYS

    return [name.replace("_", " ").title() for name in sorted(SINNER_KEYS)]


def _count_component(component, before, after, categories, numeric, uncovered, *, critical_data=False,
                     preserve_non_residual=False, strict_context=False):
    name = component["category"]
    row = categories[name]
    row.update(available=1, before_processed=int(component["source_text_available_before"]), after_processed=1)
    row["fragments"] += len(component["fragments"])
    known_before = {fragment["fragment_id"] for effect in before if effect.effect_type != "unknown"
                    and (fragment := locate_fragment(effect, component["fragments"]))}
    known_after = {ref["fragment_id"] for effect in after if effect.effect_type != "unknown"
                   and (ref := component["effect_references"][effect.effect_id])["fragment_id"]}
    material_fragments = set()
    represented = {(fragment["coin_index"], fragment["scope"], normalized(fragment["source_text"])):
                   normalized(fragment["source_text"]) for fragment in component["fragments"] if fragment["fragment_id"] in known_after}
    represented.update({effect.effect_id: normalized(effect.source_text) for effect in after if effect.effect_type != "unknown"})
    seen = set()
    for fragment in component["fragments"]:
        key = fragment["fragment_id"]
        row["before_fragments_with_typed_effect"] += key in known_before
        row["after_fragments_with_typed_effect"] += key in known_after
        previous_reason = fragment.pop("unresolved_reason", None) if preserve_non_residual else None
        if previous_reason and previous_reason not in RESIDUAL_ACTION_REASONS:
            applicability = previous_reason
        elif critical_data:
            applicability = residual_fragment_reason(fragment, component, seen, represented)
        else:
            applicability = missing_effect_reason(fragment, component)
        if key not in known_after and not fragment.get("context_for_effect_ids"):
            reason = "only_recipient_or_unknown_operation" if not critical_data and fragment.get("effect_ids") else applicability
            fragment["unresolved_reason"] = reason
            uncovered[reason] += 1
        if not fragment.get("context_for_effect_ids") and applicability not in {"skill_header_only", "coin_metadata_only", "header_or_execution_metadata", "flavor_text",
                                 "condition_or_modifier_of_represented_effect", "duplicate_of_represented_fragment"}:
            material_fragments.add(key)
        seen.add((fragment["coin_index"], fragment["scope"], normalized(fragment["source_text"])))
    for field, value in component["numbers"].items():
        numeric[name][field]["eligible"] += 1
        numeric[name][field]["known"] += value is not None and (field != "coin_kinds" or None not in value)
        if field == "coin_kinds":
            numeric[name][field]["observed_some"] += value is not None
    critical = ("base_power", "coin_power", "coin_count", "sin", "offense_level", "attack_weight", "coin_kinds")
    if component["passive"]:
        def eligible_fragments(effects):
            return {frag["fragment_id"] for effect in effects if effect.effect_type != "unknown"
                    and effect.trigger and effect.recipient != "unknown" and not list(_unresolved_catalog_units(effect))
                    and (frag := locate_fragment(effect, component["fragments"]))}

        ready = component["passive"]["mode"] is not None and bool(material_fragments)
        before_ready = ready and material_fragments <= eligible_fragments(before)
        after_ready = ready and material_fragments <= eligible_fragments(after)
    else:
        if critical_data and component["numbers"].get("defense_type") in {"Guard", "Evade"}:
            critical = tuple("defense_level" if field == "offense_level" else field for field in critical)
        ready = all(component["numbers"][field] is not None for field in critical) and None not in component["numbers"]["coin_kinds"]
        if applicability := component.get("numeric_applicability"):
            if applicability["attack_weight"] == "not_applicable":
                critical = tuple(field for field in critical if field != "attack_weight")
            ready = all(usable_component_number(component, field) for field in critical)
            ready = ready and None not in component["numbers"]["coin_kinds"] and not component["numeric_conflicts"].get("coin_kinds_by_ordinal")
        before_ready, after_ready = ready and material_fragments <= known_before, ready and material_fragments <= known_after
    if critical_data:
        partial = {fragment["fragment_id"] for fragment in component["fragments"] if fragment.get("unparsed_source_clauses")
                   or fragment.get("partial_rule_coverage")}
        if strict_context and component["passive"]:
            contextual_rows = [effect for effect in after if any(
                item["condition_type"] == "source_action_span" for item in effect.conditions)]
            if contextual_rows:
                by_fragment = defaultdict(list)
                for effect in after:
                    if (ref := component["effect_references"][effect.effect_id])["fragment_id"] and effect.effect_type != "unknown":
                        by_fragment[ref["fragment_id"]].append(effect)
                after_ready = ready and all(by_fragment[key] and all(
                    row.trigger and row.recipient != "unknown" and not list(_unresolved_catalog_units(row)) for row in by_fragment[key]
                ) for key in material_fragments)
        if strict_context:
            for effect in after:
                if effect.effect_type == "unknown" or not any(item["condition_type"] == "source_action_span" for item in effect.conditions):
                    continue
                if (list(_unresolved_catalog_units(effect)) or any(item["condition_type"] == "activation_limit"
                        and item.get("period") in {"unknown", None} for item in effect.conditions)) and (
                    ref := component["effect_references"][effect.effect_id]
                )["fragment_id"]:
                    partial.add(ref["fragment_id"])
                    for fragment in component["fragments"]:
                        if fragment["fragment_id"] == ref["fragment_id"]:
                            fragment.setdefault("partial_rule_coverage", True)
                            break
        after_ready = after_ready and not partial
        component["readiness"] = {"numbers": None if component["passive"] else ready,
                                  "uncovered_material_fragments": sorted((material_fragments - known_after) | partial),
                                  "target_standard_recognized": component["target_standard_verified"],
                                  "mechanical_semantics_independently_reviewed": bool(after) and all(row.mechanics_verified for row in after),
                                  "battle_state": "unknown"}
    component["sufficiently_structured"] = bool(after_ready and component["source_text"])
    row["before_sufficient"] += bool(before_ready and component["source_text"])
    row["after_sufficient"] += component["sufficiently_structured"]
    row["before_with_typed_effect"] += bool(known_before)
    row["after_with_typed_effect"] += bool(known_after)
    row["missing_text"] += not component["source_text"]


def _published_definition_links(dataset, effects, dictionary):
    by_slug = defaultdict(list)
    for effect in effects:
        slug = effect.source_component_key.rsplit(":", 2)[0]
        by_slug[effect.source_entity_type.startswith("ego"), slug].append(effect)
    builds = defaultdict(list)
    for member in dataset["build_members"]:
        if member["source_role"] == "Alternative Identities":
            continue
        slug = member["provenance"]["identity_source"]["source_slug"]
        keys = [(False, slug), *((True, item.replace("_", "-")) for item in member["ego_ids"] or [])]
        builds[member["build_id"]].extend(
            {"identity": {"id_code": member["identity_id"], "name": slug}, "effect": effect, "component_name": None}
            for key in keys for effect in by_slug[key] if effect.source_entity_type != "identity_passive"
        )
    samples = {}
    linked_builds = 0
    for build_id, rows in builds.items():
        sources = status_rule_sources(rows, dictionary)
        linked = False
        for row in rows:
            for link in status_rule_dependencies(row["effect"], row["identity"], sources, dictionary):
                linked = True
                key = link["source_mechanic_id"]
                samples.setdefault(key, {"build_id": build_id, "consumer": row["effect"].source_component_key, **link})
        linked_builds += linked
    return {"checked": len(dataset["builds"]), "with_definition_dependencies": linked_builds, "examples": samples}


_GAP_REASONS = (
    "implementation_pending", "insufficient_source", "ambiguous_source", "unknown_required_operation",
    "runtime_input", "not_applicable", "unknown_edge_case",
)
_GAP_IMPACTS = ("team_synergy", "quantitative_precision", "battle_simulation")
_UNSPECIFIED_SOURCE = re.compile(
    r"\b(?:certain|specific|some|select few|special cases?) (?:skills?|coins?|effects?|identities|conditions?|enemies|attacks?)\b|"
    r"\b(?:unknown|unspecified|based on the probabilities listed|amount is determined by the skill)\b", re.I,
)
_QUANTIFIED_OPERATION = re.compile(
    r"(?:^|[:,;]|\b(?:then|and))\s*(?:gain|inflict|apply|lose|heal|consume|spend|restore|reduce|increase|take|deal|"
    r"raise|lower|set|reset)\s+[^.;]*?(?:\d|equal to|by the effect)", re.I,
)
_SYNERGY_VOCABULARY = re.compile(
    r"\b(?:all(?:y|ies|ied)|enemy presence|faction|targeted|recipient|support passive|resource|stock|ammo|rounds?|spend|consume|"
    r"transfer|replenish|retreat|replace|reload|conversion|(?:burn|bleed|poise|sinking|rupture|tremor|charge) (?:potency|count))\b",
    re.I,
)
_QUANTITATIVE_VOCABULARY = re.compile(
    r"\b(?:damage|power|level|speed|resistance|probability|critical|potency|count|stack|shield|hp|sp|amount|heal)\b", re.I,
)
_REVIEWED_GAP_EXAMPLES = {
    ("status:FullReload", "Lose all currently owned Ammo, and reload it back to full"):
        ("implementation_pending", "team_synergy", "ordered_clear_and_refill_from_canonical_capacity"),
    ("status:MeursaultSporeBulletReloading", "Effect applied to Spore Round (Unique Ammo)"):
        ("unknown_required_operation", "team_synergy", "bind_the_two_distinct_reload_pools"),
    ("status:HeishouSupportProtect", "When there are multiple allies that have Assist Defense Stacks, the ally that has the highest Stack has the highest activation priority"):
        ("implementation_pending", "team_synergy", "rank_eligible_allies_by_assist_defense_stack"),
    ("status:HurtNightStiletto", "Turn End: At 2 Stack, replace this effect with Deep Wound next turn"):
        ("insufficient_source", "team_synergy", "deep_wound_initial_stock_after_replacement"),
    ("status:Bullet", "Some attacks cancel if lacking Ammo."):
        ("insufficient_source", "team_synergy", "component_policy_required_for_empty_ammo"),
    ("status:ThePowerOfLoveAndHate", "Resource used by certain skills for additional effects. Its Count can go up to 20. Count lowers by 1 at the end of each turn."):
        ("insufficient_source", "team_synergy", "decay_and_capacity_known_component_spend_scope_partial"),
    ("status:MeursaultSporeBulletLong", "Some attacks cancel if lacking Ammo"):
        ("insufficient_source", "team_synergy", "mid_skill_policy_known_exhaustion_check_across_two_spore_pools_pending"),
    ("status:MeursaultSporeBulletShort", "Some attacks cancel if lacking Ammo"):
        ("insufficient_source", "team_synergy", "mid_skill_policy_known_exhaustion_check_after_buckshot_conversion_pending"),
    ("status:BlackTearsAlly", "Resource used by certain skills for additional effects"):
        ("insufficient_source", "team_synergy", "arcana_pierce_known_component_spend_scope_partial"),
    ("status:LCA_Bullet", "Some attacks cancel if lacking Ammo"):
        ("insufficient_source", "team_synergy", "spending_coins_known_cancellation_and_partial_payment_scope_pending"),
    ("status:SojiRyoshuEntangle", "Gain a different unique effect based on which of The House of Spiders ally was defeated"):
        ("unknown_required_operation", "team_synergy", "death_passives_known_attribution_to_string_severance_pending"),
}


def _grade_uncovered_clause(record, clause):
    identifier = record["mechanic_id"]
    if reviewed := _REVIEWED_GAP_EXAMPLES.get((identifier, clause)):
        reason, impact, basis = reviewed
        return {"mechanic_id": identifier, "clause": clause, "reason": reason, "impact": impact, "basis": basis}
    normalized = clause.strip().lstrip("-·•※ ").strip()
    casefolded = normalized.casefold()
    related = [rule for rule in record["rules"] if rule.get("source_text") == clause]
    blockers = {gap for rule in related for gap in rule.get("blocked_fields", ())}
    if not normalized or re.fullmatch(r"(?:affinity|damage type) tag\b", casefolded):
        reason, basis = "not_applicable", "source_metadata_only"
    elif re.fullmatch(r"(?:current|actual) (?:hp|sp|resource stock|coin outcome)(?: is supplied by the battle)?[.]?", casefolded):
        reason, basis = "runtime_input", "explicit_runtime_value"
    elif any("conflict" in gap or "ambiguous" in gap or "ambiguity" in gap for gap in blockers):
        reason, basis = "ambiguous_source", "matching_rule_gap"
    elif any("exception" in gap or "edge_case" in gap for gap in blockers):
        reason, basis = "unknown_edge_case", "matching_rule_gap"
    elif _UNSPECIFIED_SOURCE.search(normalized) or any(
        token in gap for gap in blockers for token in ("operand_axis", "generated_status_axis", "missing_source", "quantity", "unknown_duration")
    ):
        reason, basis = "insufficient_source", "unspecified_operand_or_scope"
    elif _QUANTIFIED_OPERATION.search(normalized) or re.search(r"\b(?:expires|cannot be staggered|does not trigger)\b", casefolded):
        reason, basis = "implementation_pending", "explicit_operation_in_clause"
    elif related and not blockers:
        reason, basis = "implementation_pending", "matching_structured_rule_without_clause_coverage"
    else:
        reason, basis = "unknown_required_operation", "requires_semantic_review"
    if _SYNERGY_VOCABULARY.search(normalized):
        impact = "team_synergy"
    elif _QUANTITATIVE_VOCABULARY.search(normalized):
        impact = "quantitative_precision"
    else:
        impact = "battle_simulation"
    return {"mechanic_id": identifier, "clause": clause, "reason": reason, "impact": impact, "basis": basis}


def _uncovered_clause_assessment(records):
    entries = [_grade_uncovered_clause(record, clause)
               for record in records for clause in record["definition_profile"]["uncovered_clauses"]]
    counts = Counter((row["reason"], row["impact"]) for row in entries)
    matrix = {reason: {impact: counts[reason, impact] for impact in _GAP_IMPACTS} for reason in _GAP_REASONS}
    return {"method": "provisional_clause_triage", "total": len(entries), "matrix": matrix, "entries": entries}


def audit_mechanic_definitions(root):
    """Measure the dictionary against pinned candidates, using the existing catalog inputs."""
    from src.mechanics.status_dictionary import load_status_dictionary
    from src.recommender.team_mechanical_analysis import reviewed_catalog_thresholds

    dictionary = load_status_dictionary(root)
    glossary_count = len(dictionary.glossary["records"])
    entities = defaultdict(set)
    corpus = list(source_files(root, {}))
    observed_tags, tag_examples, unmet_tags = defaultdict(set), {}, Counter()
    observed_tags["trait"] = set()
    tag_entity_counts = Counter()
    for kind, slug, snapshot, _, _ in corpus:
        if kind == "identity":
            source = snapshot["source_snapshot"]
            path, digest = source["html_file"], source["sha256"]
        else:
            path, digest = EGO_RUN / "html" / f"{slug}.html", snapshot["source_html_sha256"]
        dictionary.register_entity(root, path, digest, snapshot["source_url"])
        if dictionary.entity_keys.get(digest):
            entities[kind].add(slug)
        groups = tuple(group for group, _, _ in IDENTITY_GROUPS) + ("alternative_skills",) if kind == "identity" else (
            tuple(group for group, _, _ in EGO_GROUPS)
        )
        tags = dictionary.catalog_tags(kind, snapshot, groups)
        if tags:
            tag_entity_counts[kind] += 1
        for tag in tags:
            category = tag["category"]
            observed_tags[category].add((tag.get("value", tag["label"].casefold()), tag["mechanic_id"], tag["resolution"]))
            tag_examples.setdefault(category, {"slug": slug, **tag})
            if tag["resolution"] in {"unknown_label", "ambiguous", "definition_conflict", "conflicting_key_and_label"}:
                unmet_tags[(category, tag["label"], tag["resolution"])] += 1

    before = {}
    for run in (PREVIOUS_RUN, PREVIOUS_SCALING_RUN, PREVIOUS_RESOURCE_RUN, PREVIOUS_FIXED_RUN):
        before.update((effect.effect_id, effect) for effect in _pinned_effects(root, run))
    superseded = read_json(root / PREVIOUS_FIXED_RUN / "audit.json")["fixed_semantics"]["superseded_ids"]
    candidates = [effect for key, effect in before.items() if key not in superseded]
    reviews = reviewed_catalog_thresholds(root)
    refined = [dictionary.refine_effect(effect, reviews) for effect in candidates]
    unknown_before, unknown_after, resolved_mechanics = Counter(), Counter(), Counter()
    matched_entities = defaultdict(set)
    matched_count = 0
    unmatched = Counter()
    primary_not_applicable = Counter()
    observed_events = Counter()
    unresolved_events = Counter()
    for initial, effect in zip(candidates, refined, strict=True):
        previous, current = dict(_unknown_units(initial)), dict(_unknown_units(effect))
        unknown_before.update(key[0] for key in previous)
        unknown_after.update(key[0] for key in current)
        resolved_mechanics.update(previous[key] for key in previous.keys() - current.keys())
        refs = dictionary.effect_references(effect)
        if refs["mechanic_definition_id"] or refs["related_definition_ids"]:
            matched_count += 1
            matched_entities["ego" if effect.source_entity_type.startswith("ego") else "identity"].add(
                effect.source_component_key.rsplit(":", 2)[0]
            )
        if refs["definition_match_status"].startswith("not_applicable_"):
            primary_not_applicable[refs["definition_match_status"]] += 1
        elif effect.mechanic and not refs["mechanic_definition_id"]:
            unmatched[effect.mechanic] += 1
        if effect.trigger:
            (observed_events if refs["event_definition_id"] else unresolved_events)[effect.trigger] += 1
    records = list(dictionary.records.values())
    builds = read_json(root / BUILD_RUN)
    build_tags = defaultdict(set)
    for build in builds["builds"]:
        for field in ("target_mechanics", "source_tags", "damage_tags", "source_target_keywords"):
            for value in build.get(field) or ():
                if isinstance(value, str) and (tag := dictionary.classify_tag(value, "build_theme")):
                    build_tags[field].add(tag["value"])
    family_readiness = defaultdict(Counter)
    family_remaining = defaultdict(Counter)
    for row in records:
        for family in row["families"]:
            family_readiness[family][row["readiness"]] += 1
            family_remaining[family].update(row["remaining"])
    prior_rules = dictionary.combat_registry_before
    new_ids = dictionary.records.keys() - prior_rules.keys()
    existing_structured = sorted(key for key, old_rules in prior_rules.items()
                                 if not old_rules and dictionary.records[key]["rules"])
    refined_ids = sorted(key for key, old_rules in prior_rules.items()
                         if old_rules and dictionary.rule_signature(dictionary.records[key]) != old_rules)
    new_structured = sorted(key for key in new_ids if dictionary.records[key]["rules"])
    combat_delta = {"definitions_before": len(prior_rules), "structured_before": sum(bool(rules) for rules in prior_rules.values()),
                    "new_definition_ids": sorted(new_ids), "previously_unstructured_ids": existing_structured,
                    "new_structured_definition_ids": new_structured, "refined_existing_definition_ids": refined_ids,
                    "programmatic_support": dict(Counter(row["definition_profile"]["programmatic_support"] for row in records)),
                    "outstanding_component_fields": dict(Counter(gap for row in records
                                                                 for gap in row["definition_profile"].get("component_scope_gaps", ()))),
                    "outstanding_rule_fields": dict(Counter(gap for row in records for gap in row["remaining"]))}
    ammunition = _audit_ammunition(corpus, dictionary)
    gaps = _uncovered_clause_assessment(records)
    return {"initial_glossary_records": glossary_count, "initial_glossary_with_text": dictionary.glossary_text_count,
            "glossary_descriptions_recovered_from_html": dictionary.decoded_descriptions,
            "initial_glossary_with_unit_evidence": len(dictionary.unit_evidence),
            "initial_glossary_with_structured_rules": 0, "available_definitions": len(records),
            "new_combat_definitions": sum(row["kind"] == "combat" for row in records),
            "new_status_definitions": sum(row["kind"] == "status" for row in records) - glossary_count,
            "definitions_with_structured_rules": sum(bool(row["rules"]) for row in records),
            "registry_readiness": dict(sorted(Counter(row["readiness"] for row in records).items())),
            "uncovered_clause_count": gaps["total"],
            "uncovered_clause_assessment": gaps,
            "behavior_gap_definition_ids": sorted(row["mechanic_id"] for row in records if not row["rules"]),
            "registry_families": dict(sorted(Counter(family for row in records for family in row["families"]).items())),
            "family_readiness": {key: {"total": sum(counts.values()), **counts, "remaining": dict(family_remaining[key].most_common(5))}
                                 for key, counts in sorted(family_readiness.items())},
            "complete_definition_ids": sorted(row["mechanic_id"] for row in records if row["readiness"] == "complete"),
            "tag_coverage": {"entities_with_categorized_tags": tag_entity_counts,
                             "unique_by_category": {key: len(values) for key, values in sorted(observed_tags.items())},
                             "resolved_mechanic_ids": len({key for rows in observed_tags.values() for _, key, _ in rows if key}),
                             "examples": tag_examples,
                             "unresolved": [{"category": key[0], "label": key[1], "status": key[2], "occurrences": count}
                                            for key, count in unmet_tags.most_common()],
                             "build_themes": {key: sorted(values) for key, values in sorted(build_tags.items())}},
            "trigger_references": {"resolved": observed_events, "unresolved": unresolved_events},
            "effect_roles": dict(Counter(effect.effect_type for effect in refined)),
            "definitions_with_new_rules": len(dictionary.rule_extensions),
            "first_structured_rule_definitions": len(dictionary.new_rule_definitions),
            "combat_registry_delta": combat_delta,
            "ammunition": ammunition,
            "definitions_with_known_units": sum(bool(row["units"]) for row in records),
            "source_keys": sum(bool(row["source_key"]) for row in records),
            "html_anchors": sum(bool(row["source_key"] and row["source"].get("html_anchor")) for row in records),
            "icon_urls": sum(bool(row["icon_url"]) for row in records), "snapshot_definition_conflicts": len(dictionary.conflicts),
            "definition_conflicts": list(dictionary.conflicts.values()),
            "entities_with_source_keys": {key: len(values) for key, values in sorted(entities.items())},
            "staged_effects_checked": len(candidates), "effects_with_definition_references": matched_count,
            "unresolved_named_mechanics": {name: count for name, count in unmatched.items() if name != "status"},
            "generic_status_placeholders": unmatched["status"],
            "primary_definition_not_applicable": dict(primary_not_applicable),
            "entities_with_referenced_effects": {key: len(values) for key, values in sorted(matched_entities.items())},
            "effects_with_refined_fields": sum(before_row != after for before_row, after in zip(candidates, refined, strict=True)),
            "unknown_before": unknown_before, "unknown_after": unknown_after,
            "resolved_mechanics": resolved_mechanics, "unresolved_primary_names": dict(unmatched.most_common()),
            "core": {name: dictionary.resolve(name)["units"] for name in CORE_STATUSES},
            "published_builds": _published_definition_links(builds, refined, dictionary)}


def _audit_ammunition(corpus, dictionary):
    pattern = ammunition_pattern(dictionary)
    slugs = defaultdict(set)
    counts, operations = Counter(), Counter()
    by_resource = defaultdict(set)
    examples = {}
    component_references = {}
    all_actions = 0
    unmatched = []
    for kind, slug, snapshot, groups, _ in corpus:
        if kind == "identity" and snapshot.get("alternative_skills"):
            groups = (*groups, ("alternative_skills", "identity_skill", "effects_text"))
        for group, entity_type, text_key in groups:
            for row in ammunition_component_evidence(slug, snapshot, group, group_components(snapshot, group), entity_type,
                                                     text_key, dictionary, pattern):
                key = row["source_component_key"]
                slugs[kind].add(slug)
                counts[audit_group(group, {"type": row["passive_role"]})] += 1
                component_references[key] = {"component_name": row["component_name"], "resource_ids": row["resource_ids"]}
                for reference in row["resource_ids"]:
                    by_resource[reference].add(key)
                if row["unresolved_references"]:
                    unmatched.append({"source_component_key": key, "labels": row["unresolved_references"]})
                all_actions += len(row["effects"])
                for action in row["effects"]:
                    instruction = action["effect"]["conditions"][-1]
                    category = instruction["condition_type"]
                    operations[category] += 1
                    if instruction.get("coin_index") is not None:
                        operations[f"{category}_coin"] += 1
                    if instruction.get("scope") == "skill":
                        operations[f"{category}_skill"] += 1
                    examples.setdefault(instruction.get("outcome") or category, {
                        "source_component_key": key, "mechanic": action["effect"]["mechanic"], **instruction,
                    })
    definitions = [{"id": row["mechanic_id"], "name": row["name"], "referencing_components": len(by_resource[row["mechanic_id"]]),
                    "stock": row.get("resource_profile"), "readiness": row["readiness"]}
                   for row in dictionary.records.values() if "ammunition" in row["families"]]
    return {"definitions": definitions, "entity_counts": {key: len(values) for key, values in sorted(slugs.items())},
            "entity_slugs": {key: sorted(values) for key, values in sorted(slugs.items())},
            "component_counts": dict(sorted(counts.items())), "components": counts.total(),
            "component_references": dict(sorted(component_references.items())),
            "candidate_actions": all_actions, "operations": dict(sorted(operations.items())),
            "unresolved_references": unmatched, "examples": examples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scaling", action="store_true", help="Publish a delta of newly parsed scaling bonuses")
    parser.add_argument("--resource-semantics", action="store_true", help="Publish refined operands and spending bonuses")
    parser.add_argument("--fixed-semantics", action="store_true", help="Publish refined fixed status clauses")
    parser.add_argument("--mechanic-definitions", action="store_true", help="Measure definition coverage without publishing a new run")
    parser.add_argument("--components", action="store_true", help="Publish complete catalog component staging and coverage")
    parser.add_argument("--critical-data", action="store_true", help="Include the pinned critical component source supplements")
    parser.add_argument("--complete-components", action="store_true", help="Enrich the pinned critical run with remaining component evidence")
    parser.add_argument("--deepen-components", action="store_true", help="Enrich the pinned completion run with detailed actions, passive requirements and coin types")
    parser.add_argument("--contextual-components", action="store_true", help="Resolve shared source scope and branches in the pinned component run")
    parser.add_argument("--dependent-components", action="store_true", help="Resolve dependent actions, skill forms and nested selectors")
    parser.add_argument("--semantic-components", action="store_true", help="Apply source-pinned semantic reviews over automatic component staging")
    args = parser.parse_args()
    if args.complete_components or args.deepen_components or args.contextual_components or args.dependent_components or args.semantic_components:
        effects, audit, catalog = build_component_completion(ROOT, deepen=args.deepen_components, contextual=args.contextual_components,
                                                             dependent=args.dependent_components, semantic=args.semantic_components)
        run, created = publish_staging(ROOT, effects, audit, catalog)
        print(f"{'Created' if created else 'Reused'} {run.relative_to(ROOT).as_posix()}")
        print(json.dumps({key: value for key, value in audit["component_completion"].items()
                          if key not in {"compact_stat_convention", "deck_coin_convention", "application_axis_controls"}}, indent=2))
        return
    if args.components:
        effects, audit, catalog = build_component_staging(ROOT, critical_data=args.critical_data)
        run, created = publish_staging(ROOT, effects, audit, catalog)
        print(f"{'Created' if created else 'Reused'} {run.relative_to(ROOT).as_posix()}")
        print(json.dumps({key: audit[key] for key in ("coverage", "before", "after", "fragment_reasons")}, indent=2))
        return
    if args.mechanic_definitions:
        print(json.dumps(audit_mechanic_definitions(ROOT), ensure_ascii=False, indent=2))
        return
    effects, audit = build_staging(ROOT, include_scaling=args.scaling, include_resource_semantics=args.resource_semantics,
                                   include_fixed_semantics=args.fixed_semantics)
    run, created = publish_staging(ROOT, effects, audit)
    print(f"{'Created' if created else 'Reused'} {run.relative_to(ROOT).as_posix()}")
    if args.fixed_semantics:
        print(json.dumps({key: value for key, value in audit["fixed_semantics"].items()
                          if key not in {"published_builds", "superseded_ids", "unresolved_examples"}}, indent=2))
        return
    if args.resource_semantics:
        print(json.dumps({key: value for key, value in audit["resource_semantics"].items()
                          if key != "published_spend_builds"}, indent=2))
        return
    print(json.dumps({key: audit[key] for key in (
        "identity_snapshots", "ego_snapshots", "parser_counts", "existing_poise_run", "new_effects",
        "new_effects_by_status", "new_effects_by_type",
    )}, indent=2))
    if args.scaling:
        print(json.dumps({key: value for key, value in audit["scaling"].items()
                          if key != "unresolved_examples"}, indent=2))


if __name__ == "__main__":
    main()
