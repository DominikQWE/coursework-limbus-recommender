"""Compose the existing analyses for an explicit 7+5 LimbusDeck roster."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path
from typing import Any

from src.data_import.ego_threadspin_evidence import load_threadspin_iv_review
from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.poise_candidate_adapter import adapt_poise_candidate
from src.recommender.catalog_team_comparison import compare_dependencies
from src.recommender.ego_recommender import (
    SINNER_KEYS,
    assess_ego_compatibility,
    assess_ego_resource_coverage,
)
from src.recommender.playability_filter import get_event_only_ids, load_playability_audit
from src.recommender.support_activation import evaluate_support_activation
from src.recommender.support_effect_utility import build_poise_support_team_features
from src.recommender.team_sin_profile import sinner_name_key, validate_team_sin_roster


ROOT = Path(__file__).resolve().parents[2]
INTERIM = Path("data/interim")
IDENTITY_MAPPING = INTERIM / "limbusdeck_identity_mapping_registry.csv"
UNMATCHED_IDENTITIES = INTERIM / "limbusdeck_unmatched_identity_review.csv"
IDENTITY_SOURCE_INDEX = Path("data/external/limbusdeck/limbusdeck_identities_raw.csv")
IDENTITY_SEED = INTERIM / "identities_seed.csv"
IDENTITY_EVIDENCE = INTERIM / "identity_target_evidence/pilot_660.json"
POISE_EVIDENCE = IDENTITY_EVIDENCE.with_name("poise_2026-12-01.json")
POISE_COIN_POWER_EVIDENCE = IDENTITY_EVIDENCE.with_name("poise_coin_power_2026-12-01.json")
POISE_COIN_POWER_SCALING_EVIDENCE = IDENTITY_EVIDENCE.with_name("poise_coin_power_scaling_2026-12-01.json")
POISE_COIN_POWER_MIXED_EVIDENCE = IDENTITY_EVIDENCE.with_name("poise_coin_power_mixed_2026-12-01.json")
POISE_VIDEO_EVIDENCE = INTERIM / "battle_video_evidence/poise_video_review.json"
SUPPORT_IMPORT = INTERIM / "support_requirements_merged.csv"
PLAYABILITY = INTERIM / "identity_playability_audit_v2.csv"
EGO_EVIDENCE = INTERIM / "ego_threadspin_evidence/pilot_658.json"
EGO_CATALOG = INTERIM / "limbusdeck_ego_catalog_current.csv"
IDENTITY_TARGET = {"identity_level": 65, "identity_uptie": 4}
CURRENT_COMPONENT_RUN = INTERIM / "mechanic_effects_staging/run_catalog_8398cd776ce195a1"

PILOT_ACTIVE = (
    "blade-lineage-mentor-meursault", "blade-lineage-salsu-faust", "lcb-sinner-ryoshu",
    "the-pequod-captain-ishmael", "lcb-sinner-hong-lu", "lcb-sinner-rodion", "lcb-sinner-gregor",
)
PILOT_SUPPORT = (
    "blade-lineage-salsu-don-quixote", "blade-lineage-salsu-yi-sang",
    "lcb-sinner-heathcliff", "lcb-sinner-sinclair", "lcb-sinner-outis",
)
PILOT_EGO = (
    {"sinner": "Faust", "source_slug": "representation-emitter-faust"},
    {"sinner": "Rodion", "source_slug": "4th-match-flame-rodion"},
    {"sinner": "Gregor", "source_slug": "suddenly-one-day-gregor"},
)
PILOT_REPLACEMENT = (
    "blade-lineage-mentor-meursault", "dieci-assoc-south-section-4-director-meursault",
)


def _csv_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _read_index(path: Path, key: str) -> dict[str, dict]:
    rows = {}
    for row in _csv_rows(path):
        identifier = row[key]
        if identifier in rows:
            raise ValueError(f"Ambiguous {key} in {path.name}: {identifier}")
        rows[identifier] = row
    return rows


class _IdentityUnavailable(ValueError):
    def __init__(self, reason: str, slug: str):
        super().__init__(f"{reason}: {slug}")
        self.reason = reason


@dataclass(frozen=True)
class _IdentityCatalog:
    mapping: dict[str, list[dict]]
    seed: dict[str, list[dict]]
    mapped_ids: Counter
    event_only: set[str]
    playability: dict[str, str]

    def resolve(self, slug: str) -> tuple[dict, dict]:
        entries = self.mapping.get(slug, [])
        if not entries or (len(entries) == 1 and entries[0]["mapping_status"] != "mapped"):
            raise _IdentityUnavailable("unresolved_mapping", slug)
        if len(entries) != 1:
            raise _IdentityUnavailable("ambiguous_source_slug", slug)
        entry = entries[0]
        identity_id = entry["local_id_code"]
        matches = self.seed.get(identity_id, [])
        if not identity_id or not matches:
            raise _IdentityUnavailable("unresolved_mapping", slug)
        if len(matches) != 1:
            raise _IdentityUnavailable("ambiguous_identity_id", slug)
        if sinner_name_key(matches[0]["sinner"]) not in SINNER_KEYS:
            raise _IdentityUnavailable("unknown_sinner", slug)
        if identity_id in self.event_only:
            raise _IdentityUnavailable("event_only", slug)
        return entry, matches[0]


def _load_identity_catalog(root: Path) -> _IdentityCatalog:
    mapping, seed = defaultdict(list), defaultdict(list)
    mapped_ids = Counter()
    for row in _csv_rows(root / IDENTITY_MAPPING):
        mapping[row["source_slug"]].append(row)
        if row["mapping_status"] == "mapped":
            mapped_ids[row["local_id_code"]] += 1
    for row in _csv_rows(root / IDENTITY_SEED):
        seed[row["id_code"]].append(row)
    playability = load_playability_audit(root / PLAYABILITY)
    return _IdentityCatalog(mapping, seed, mapped_ids, get_event_only_ids(playability),
                            playability.set_index("id_code")["playability_status"].to_dict())


def _identity_roster(catalog: _IdentityCatalog, active_slugs: Sequence[str], support_slugs: Sequence[str]) -> dict:
    if len(support_slugs) != 5:
        raise ValueError("Exactly 5 support Identities are required")
    slugs = (*active_slugs, *support_slugs)
    roster = {}
    for slug in slugs:
        entry, identity = catalog.resolve(slug)
        identity_id = entry["local_id_code"]
        roster[slug] = {
            "source_slug": slug, "id_code": identity_id,
            "name": entry["identity_name"], "sinner": identity["sinner"],
            "role": "active" if slug in active_slugs else "support",
            "source_url": entry["source_url"], "mapping_basis": entry["mapping_basis"],
            "playability_status": catalog.playability.get(identity_id) or "unknown",
        }
    validate_team_sin_roster([roster[slug] for slug in active_slugs])
    if len({sinner_name_key(roster[slug]["sinner"]) for slug in slugs}) != len(slugs):
        raise ValueError("Active and support slots must use distinct Sinners")
    if {sinner_name_key(row["sinner"]) for row in roster.values()} != SINNER_KEYS:
        raise ValueError("Roster must use the 12 known Sinners")
    return roster


def _identity_inputs(root: Path, roster: dict, registry: dict, source_overrides=None) -> tuple[dict, dict]:
    from src.data_import.limbusdeck_parser import parse_identity_html, read_limbusdeck_html

    if registry["target_standard"] != IDENTITY_TARGET:
        raise ValueError("Identity evidence has an incompatible target standard")
    snapshots, evidence = {}, {}
    for slug, identity in roster.items():
        path = INTERIM / "limbusdeck_batch" / f"{slug}.json"
        staged_sha = None
        try:
            if source_overrides and (source := source_overrides.get(slug)):
                path = Path(source["source_html"])
                html = read_limbusdeck_html(root / path)
                snapshot = parse_identity_html(html.decode("utf-8"), source["source_url"])
                snapshot["source_snapshot"] = {"html_file": path.as_posix(), "sha256": source["source_snapshot_sha256"],
                                               "url": source["source_url"], "retrieved_at_utc": source["collected_at_utc"]}
                snapshot["source_standard"] = source["source_standard"]
            else:
                staged = (root / path).read_bytes()
                staged_sha = hashlib.sha256(staged).hexdigest()
                snapshot = json.loads(staged)
                html = read_limbusdeck_html(root / snapshot["source_snapshot"]["html_file"])
            if snapshot["source_url"] != identity["source_url"] or snapshot["identity_name"] != identity["name"]:
                raise _IdentityUnavailable("snapshot_mapping_mismatch", slug)
            provenance = snapshot["source_snapshot"]
        except FileNotFoundError:
            snapshots[slug] = {"source_url": identity["source_url"], "passives": [], "status": "needs_review"}
            evidence[slug] = {
                "status": "candidate", "target_standard_verified": False, "fields": {},
                "source_snapshot": None, "staging_file": path.as_posix(), "staging_sha256": staged_sha,
                "source_standard": None,
                "source_issue": "local_identity_html_missing" if staged_sha else "local_identity_snapshot_missing",
            }
            continue
        if hashlib.sha256(html).hexdigest() != provenance["sha256"] or provenance["url"] != snapshot["source_url"]:
            raise _IdentityUnavailable("snapshot_provenance_mismatch", slug)
        snapshots[slug] = snapshot

        review = registry["records"].get(slug)
        if review is not None and (
            review["source_slug"] != slug or review["local_id_code"] != identity["id_code"]
            or review["source_snapshot"] != provenance or review["staging_sha256"] != staged_sha
        ):
            raise _IdentityUnavailable("evidence_snapshot_mismatch", slug)
        evidence[slug] = {
            "status": "field_reviewed" if review is not None else "candidate",
            "target_standard_verified": False,
            "source_snapshot": provenance,
            "staging_file": path.as_posix(),
            "staging_sha256": staged_sha,
            "source_standard": snapshot.get("source_standard"),
            "fields": review["fields"] if review is not None else {},
        }
    return snapshots, evidence


def _verified_uptie_value(field: dict, *, key: str | None = None) -> Any:
    if field.get("status") != "verified_target" or field.get("scope") != "uptie":
        return None
    supported = [
        item["value"] for item in field["evidence"]
        if item["identity_uptie"] == IDENTITY_TARGET["identity_uptie"]
    ]
    value = field["target_value"]
    if key is not None:
        value = value.get(key) if isinstance(value, dict) else None
        supported = [item.get(key) if isinstance(item, dict) else None for item in supported]
    return value if supported and all(item == value for item in supported) else None


def reviewed_catalog_thresholds(root):
    from src.mechanics.status_dictionary import normalize_clause

    path = root / POISE_COIN_POWER_EVIDENCE
    if not path.is_file():
        return {}
    registry = json.loads(path.read_bytes())
    if registry["target_standard"] != IDENTITY_TARGET:
        return {}
    values = {}
    for source in registry["records"].values():
        for key, field in source["fields"].items():
            value = _verified_uptie_value(field)
            if not isinstance(value, dict) or not {"amount", "unit", "coin_power"} <= value.keys():
                continue
            if value["unit"] not in {"potency", "count"}:
                continue
            component = key.rsplit(":clause:", 1)[0]
            excerpt = normalize_clause(field["local"]["excerpt"])
            values[component, source["source_snapshot_sha256"], excerpt] = {
                **value, "source": {"basis": "reviewed_component_excerpt", "path": POISE_COIN_POWER_EVIDENCE.as_posix(),
                                    "field": key, "source_ids": [item["source_id"] for item in field["evidence"]]},
            }
    return values


def _reviewed_poise_skills(root: Path, active: dict, identities: dict) -> list[dict]:
    """Project corroborated fields onto pinned candidates for active owners."""
    registry = json.loads((root / POISE_EVIDENCE).read_bytes())
    if registry["target_standard"]["identity_uptie"] != IDENTITY_TARGET["identity_uptie"]:
        raise ValueError("Poise evidence has an incompatible Uptie")
    reviews = []
    for slug in active:
        record = registry["records"].get(slug)
        if record is None:
            continue
        fields = [
            (key, field) for key, field in record["fields"].items()
            if field["cohort"] == "blade_lineage_ally" or (
                field["cohort"] == "self_gain_sample"
                and not field["component_conditions"]
                and _verified_uptie_value(field, key="effect_type") == "gain"
                and _verified_uptie_value(field, key="recipient") == "self"
            )
        ]
        if not fields:
            continue
        identity = identities[slug]
        if record["source_slug"] != slug or any(
            record[key] != identity[key] for key in ("source_snapshot", "staging_file", "staging_sha256")
        ):
            raise _IdentityUnavailable("poise_evidence_snapshot_mismatch", slug)
        reviews.extend((key, field, identity["source_snapshot"]) for key, field in fields)
    if not reviews:
        return []

    inputs = registry["inputs"]
    raw = (root / inputs["poise_effects"]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != inputs["poise_effects_sha256"]:
        raise ValueError("Poise staging hash does not match the evidence registry")
    wanted = {field["effect_id"] for _, field, _ in reviews}
    if len(wanted) != len(reviews):
        raise ValueError("Duplicate Poise effect review")
    staged = {}
    for line in raw.splitlines():
        row = json.loads(line)
        effect_id = row["effect_id"]
        if effect_id in wanted:
            if effect_id in staged:
                raise ValueError(f"Duplicate Poise effect ID: {effect_id}")
            staged[effect_id] = row

    results = []
    for key, field, snapshot in reviews:
        candidate = staged.get(field["effect_id"])
        if candidate is None or candidate["mechanic"] != "Poise" or candidate["source_url"] != snapshot["url"] or any(
            candidate[name] != field[name]
            for name in ("source_component_key", "source_clause_index", "source_url", "source_text")
        ) or candidate["source_snapshot_sha256"] not in (None, snapshot["sha256"]):
            raise ValueError(f"Poise review does not match candidate: {field['effect_id']}")
        corroborated = {}
        effect = dict(candidate)
        if (
            field["extracted_from_source"] is True
            and field["cross_source_checked"] is True
            and field["target_standard_verified"] is True
            and field["classification_status"] == "confirmed"
            and field["semantic_review_status"] == "source_description_corroborated"
            and all(item["source_id"] in registry["sources"] for item in field["evidence"])
            and all(_verified_uptie_value(field, key=name) == candidate[name] for name in ("effect_type", "recipient"))
        ):
            for name in ("potency_delta", "count_delta", "trigger"):
                value = _verified_uptie_value(field, key=name)
                valid = (
                    isinstance(value, str) if name == "trigger" else
                    field["numeric_review_status"] == "corroborated_at_uptie_iv" and type(value) is int and value > 0
                )
                if valid and candidate[name] in (None, value):
                    effect[name] = corroborated[name] = value
            if "trigger" in corroborated:
                for name in ("trigger_scope", "coin_index"):
                    if (value := _verified_uptie_value(field, key=name)) is not None:
                        corroborated[name] = value
            conditions = field["effect_conditions"]
            if conditions and conditions == field["local"]["conditions"] == candidate["conditions"]:
                corroborated["conditions"] = conditions
        if field["cohort"] == "self_gain_sample" and (
            "trigger" not in corroborated
            or not corroborated.keys() & {"potency_delta", "count_delta"}
        ):
            continue
        results.append({
            "effect": MechanicEffect(**effect).to_dict(),
            "base_effect_id": field.get("base_effect_id"),
            "actual_trigger": "unknown",
            "target_selection_status": "unknown",
            "recipient_is_source_allowed": None,
            "source_review": {
                "registry": POISE_EVIDENCE.as_posix(), "field": key, "source_snapshot": snapshot,
                "identity_uptie": IDENTITY_TARGET["identity_uptie"] if corroborated else None,
                "identity_level": None, "corroborated_fields": corroborated,
                "sources": [
                    {"url": registry["sources"][item["source_id"]]["url"], "locator": item["locator"]}
                    for item in field["evidence"] if item["source_id"] in registry["sources"]
                ],
            },
        })
    return results


def _poise_video_evidence(root: Path) -> list[dict]:
    """Return reference observations only when the original video matches its SHA."""
    try:
        registry = json.loads((root / POISE_VIDEO_EVIDENCE).read_bytes())
    except FileNotFoundError:
        return []
    results = []
    for record in registry["videos"]:
        try:
            digest = hashlib.sha256()
            with (root / record["path"]).open("rb") as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                    digest.update(chunk)
            integrity = "sha256_match" if digest.hexdigest() == record["sha256"] else "sha256_mismatch"
        except FileNotFoundError:
            integrity = "file_missing"
        except OSError:
            integrity = "file_unreadable"
        results.append({
            **record,
            "file_integrity": integrity,
            "observations": record["observations"] if integrity == "sha256_match" else [],
        })
    return results


def _poise_coin_power_benefits(root, candidate_path, active, snapshots, identities, reviewed_skills):
    """Link Coin Power dependencies to reviewed self-gains of the same owner and unit."""
    gains = defaultdict(list)
    for row in reviewed_skills:
        effect = row["effect"]
        if effect["effect_type"] == "gain" and effect["recipient"] == "self":
            slug = effect["source_component_key"].split(":", 1)[0]
            for unit in ("potency", "count"):
                if effect[f"{unit}_delta"] is not None:
                    gains[slug, unit].append(effect["effect_id"])

    registries = {}
    for path in (POISE_COIN_POWER_EVIDENCE, POISE_COIN_POWER_SCALING_EVIDENCE, POISE_COIN_POWER_MIXED_EVIDENCE):
        try:
            registries[path] = json.loads((root / path).read_bytes())
        except FileNotFoundError:
            registries[path] = {"records": {}, "sources": {}}
    results = {}
    with (root / candidate_path).open(encoding="utf-8") as stream:
        for line in stream:
            row = json.loads(line)
            slug = row["source_slug"]
            if slug not in active or row["source_group"] not in {"skills", "defense_skills"}:
                continue
            effect = adapt_poise_candidate(row)
            if effect.effect_type != "conditional_benefit" or effect.other_value_unit != "coin_power":
                continue
            _, group, index = effect.source_component_key.split(":")
            text_key = "effects_text" if group == "skills" else "text"
            components = snapshots[slug].get(group) or []
            if int(index) >= len(components):
                continue
            component = components[int(index)]
            if effect.source_url != snapshots[slug]["source_url"] or effect.source_text not in (component.get(text_key) or ""):
                continue
            if effect.effect_id in results:
                raise ValueError(f"Duplicate Poise Coin Power effect: {effect.effect_id}")

            condition = effect.conditions[0]
            kind = condition["condition_type"]
            mixed = "operands" in condition
            scaling = kind in {"self_status_scaling", "status_sum_scaling"}
            poise_unit = condition["operands"][0]["unit"] if mixed else condition["unit"]
            if kind == "status_sum_scaling":
                registry_path = POISE_COIN_POWER_MIXED_EVIDENCE
            elif scaling:
                registry_path = POISE_COIN_POWER_SCALING_EVIDENCE
            else:
                registry_path = POISE_COIN_POWER_EVIDENCE
            review = registries[registry_path]
            snapshot = identities[slug]["source_snapshot"]
            record = review["records"].get(slug, {})
            field = record.get("fields", {}).get(effect.effect_id, {})
            value = _verified_uptie_value(field)
            source_review = None
            parameter_keys = ("step", "bonus_per_step", "max_bonus")
            if (
                (scaling or not mixed)
                and isinstance(value, dict)
                and snapshot is not None
                and record["source_snapshot_sha256"] == snapshot["sha256"]
                and field["local"] == {"path": f"{group}.{index}.{text_key}", "excerpt": effect.source_text}
                and all(entry["source_id"] in review["sources"] for entry in field["evidence"])
            ):
                if scaling:
                    parameters = {key: condition[key] for key in parameter_keys}
                    operands = {"operands": condition["operands"]} if mixed else {"unit": poise_unit}
                    if mixed and "max_bonus" not in value:
                        # The two sources can corroborate the step while the cap is in conflict.
                        parameters.pop("max_bonus")
                    expected = {**parameters, **operands, "trigger": effect.trigger, "trigger_scope": "skill"}
                    fields = expected if value == expected and all(type(value[key]) is int for key in parameters) else None
                elif (value.get("amount") == condition["amount"] and value.get("unit") == poise_unit
                      and type(value.get("coin_power")) is int and value["coin_power"] > 0):
                    effect = replace(effect, other_value=value["coin_power"])
                    fields = {"conditions": effect.conditions, "other_value": effect.other_value}
                else:
                    fields = None
                if fields is not None:
                    source_review = {
                        "registry": registry_path.as_posix(), "field": effect.effect_id,
                        "source_snapshot": snapshot, "identity_uptie": IDENTITY_TARGET["identity_uptie"],
                        "identity_level": None, "corroborated_fields": fields,
                        "sources": [
                            {"url": review["sources"][entry["source_id"]]["url"], "locator": entry["locator"]}
                            for entry in field["evidence"] if entry["identity_uptie"] == IDENTITY_TARGET["identity_uptie"]
                        ],
                    }
            if scaling:
                verified_fields = source_review["corroborated_fields"] if source_review else {}
                projected = {**condition, **{key: verified_fields.get(key) for key in parameter_keys}}
                if source_review is None:
                    poise_unit = None
                    if not mixed:
                        projected["unit"] = None
                effect = replace(effect, conditions=[projected])
            results[effect.effect_id] = {
                "effect": effect.to_dict(), "component_name": component["name"], "source_review": source_review,
                "self_gain_effect_ids": gains.get((slug, poise_unit), []),
                "threshold_evaluation_timing": condition.get("evaluation_timing"),
                "activation": "unknown",
            }
    return list(results.values())


def _support_passives(roster: dict, snapshots: dict, evidence: dict, imported: dict) -> list[dict]:
    report = []
    for slug, identity in roster.items():
        passives = [
            (index, passive) for index, passive in enumerate(snapshots[slug].get("passives") or [])
            if passive["type"] == "support"
        ]
        for index, passive in passives or [(None, {})]:
            name = passive.get("name")
            text = passive.get("text")
            fields = evidence[slug]["fields"]
            field_id = f"passives.{index}.effects.activation" if index is not None else None
            field = fields.get(field_id, {})
            local = field.get("local", {})
            requirement = None
            if local.get("path") == f"passives.{index}.text" and local.get("excerpt") and local["excerpt"] in (text or ""):
                requirement = _verified_uptie_value(field)
            legacy = imported.get(identity["id_code"])
            conflict = fields.get(f"passives.{index}.imported_support_requirement")
            observation = None
            if name and legacy and legacy["support_passive_name"] == name:
                observation = {
                    "sin": legacy["sin"], "amount": legacy["amount"],
                    "activation_type": legacy["activation_type"], "source_url": legacy["source_url"],
                    "path": SUPPORT_IMPORT.as_posix(), "status": "conflict" if conflict else "candidate",
                }
            if identity["role"] == "active":
                activation = {"status": "not_applicable", "reason": "owner_in_active_roster"}
            elif requirement is None:
                activation = {"status": "unknown", "reason": "support_requirement_unverified"}
            else:
                activation = evaluate_support_activation(
                    [{"sin": requirement["sin"], "amount": requirement["amount"]}],
                    requirement["activation_type"], "single", owned_resources=None,
                )
            report.append({
                "source_slug": slug, "role": identity["role"], "passive_name": name,
                "source_component_key": f"{slug}:passives:{index}" if index is not None else None,
                "source_text": text,
                "verified_requirement": requirement,
                "evidence_field": field_id if requirement is not None else None,
                "legacy_observation": observation,
                "resource_activation": activation,
                "actual_trigger": "not_applicable" if identity["role"] == "active" else "unknown",
            })
    return report


def _verified_affinity_inputs(evidence: dict) -> dict:
    snapshots = {}
    for slug, review in evidence.items():
        fields = review["fields"]
        if not fields:
            continue
        snapshots[slug] = {
            "skills": [
                {"slot": index + 1, "sin": _verified_uptie_value(fields.get(f"skills.{index}.sin", {}))}
                for index in range(3)
            ],
            "defense_skills": [
                {"name": fields.get(path.replace(".sin", ".name"), {}).get("target_value"),
                 "sin": _verified_uptie_value(field)}
                for path, field in fields.items() if path.startswith("defense_skills.") and path.endswith(".sin")
            ],
        }
    return snapshots


class MechanicalSearchInputs:
    """Reuse validated input files within one batch of candidate analyses."""

    def __init__(self, root: Path = ROOT, component_run: Path = CURRENT_COMPONENT_RUN):
        from src.mechanics.catalog_components import load_component_staging
        from src.mechanics.status_dictionary import load_status_dictionary

        self.root = root
        self.component_run = component_run
        self.staging = load_component_staging(root / component_run)
        self.manifest = hashlib.sha256((root / component_run / "audit.json").read_bytes()).hexdigest()
        self.definitions = load_status_dictionary(root)
        self.identity_registry = json.loads((root / IDENTITY_EVIDENCE).read_bytes())
        self.ego_registry = json.loads((root / EGO_EVIDENCE).read_bytes())
        self.support_import = _read_index(root / SUPPORT_IMPORT, "id_code")
        self.snapshots = {}
        self.identity_evidence = {}
        self.ego_evidence = {}

    def identity_inputs(self, roster, source_overrides):
        missing = {slug: row for slug, row in roster.items() if slug not in self.snapshots}
        if missing:
            snapshots, evidence = _identity_inputs(self.root, missing, self.identity_registry, source_overrides)
            self.snapshots.update(snapshots)
            self.identity_evidence.update(evidence)
        return ({key: self.snapshots[key] for key in roster}, {key: self.identity_evidence[key] for key in roster})


def analyze_team(
    active_slugs: Sequence[str], support_slugs: Sequence[str], ego_selections: Sequence[dict], *, root: Path = ROOT,
    _catalog: _IdentityCatalog | None = None,
    include_reviewed_poise: bool = False,
    include_catalog_effects: bool = False,
    include_comparison_evidence: bool = False,
    component_run: Path | None = None,
    battle_context: dict | None = None,
    include_team_mechanics: bool = False,
    _search_inputs: MechanicalSearchInputs | None = None,
) -> dict:
    """Analyze a given roster and loadout using the local, pinned evidence pilots."""
    if include_team_mechanics and component_run is None:
        raise ValueError("Team mechanics requires a pinned component run")
    catalog = _catalog or _load_identity_catalog(root)
    component_staging, source_overrides = None, {}
    if component_run is not None:
        from src.mechanics.catalog_components import load_component_staging

        component_staging = _search_inputs.staging if _search_inputs else load_component_staging(root / component_run)
        source_overrides = {entry["source_slug"]: entry for entry in component_staging["catalog"]["entities"]
                            if entry["kind"] == "identity" and entry.get("restored_playable_source")}
        catalog = replace(catalog, mapping=dict(catalog.mapping), seed=dict(catalog.seed), playability=dict(catalog.playability))
        for slug, entry in source_overrides.items():
            if slug in catalog.mapping:
                continue
            source_id = f"limbusdeck:{slug}"
            catalog.mapping[slug] = [{"mapping_status": "mapped", "local_id_code": source_id, "identity_name": entry["name"],
                                      "source_url": entry["source_url"], "mapping_basis": "released_limbusdeck_card"}]
            catalog.seed[source_id] = [{"sinner": entry["sinner"]}]
            catalog.playability[source_id] = "source_catalog"
    roster = _identity_roster(catalog, active_slugs, support_slugs)
    registry = _search_inputs.identity_registry if _search_inputs else json.loads((root / IDENTITY_EVIDENCE).read_bytes())
    snapshots, identity_evidence = (_search_inputs.identity_inputs(roster, source_overrides) if _search_inputs
                                    else _identity_inputs(root, roster, registry, source_overrides))
    active = {slug: roster[slug]["sinner"] for slug in active_slugs}
    support = {slug: roster[slug]["sinner"] for slug in support_slugs}

    poise = {} if _search_inputs else build_poise_support_team_features(
        snapshots, active_sinners_by_slug=active, support_sinners_by_slug=support, owned_resources=None,
    )
    for link in poise.get("interactions", ()):
        link["actual_trigger"] = "unknown"
    if include_reviewed_poise:
        poise["reviewed_skill_effects"] = _reviewed_poise_skills(root, active, identity_evidence)
        poise["battle_video_evidence"] = _poise_video_evidence(root)
        poise["conditional_skill_benefits"] = _poise_coin_power_benefits(
            root, registry["inputs"]["poise"], active, snapshots, identity_evidence, poise["reviewed_skill_effects"],
        )
    imported = _search_inputs.support_import if _search_inputs else _read_index(root / SUPPORT_IMPORT, "id_code")
    passives = _support_passives(roster, snapshots, identity_evidence, imported)

    assignments, ego_evidence = [], {}
    for selection in ego_selections:
        slug = selection["source_slug"]
        if slug not in ego_evidence:
            cached = _search_inputs.ego_evidence if _search_inputs else ego_evidence
            if slug not in cached:
                review = load_threadspin_iv_review(root / EGO_EVIDENCE, catalog_path=root / EGO_CATALOG, source_slug=slug)
                cached[slug] = review["records"][slug]
            ego_evidence[slug] = cached[slug]
        assignments.append({
            "sinner": selection["sinner"], "slot": selection.get("slot"),
            "ego_record": ego_evidence[slug]["staging"],
        })
    ego = assess_ego_compatibility(snapshots, assignments, active_sinners_by_slug=active)
    ego["threadspin_evidence"] = {
        slug: {key: value for key, value in record.items() if key != "staging"}
        for slug, record in ego_evidence.items()
    }

    confirmed_sin = assess_ego_resource_coverage(
        _verified_affinity_inputs(identity_evidence), {}, active_sinners_by_slug=active,
    )["team"]["source_coverage"]
    for entry in ego["resource_coverage"]:
        coverage = entry["report"]
        coverage["team"]["affinity_evidence_status"] = "candidate"
        required = coverage["required_sin_coverage"]
        coverage["verified_affinity_for_displayed_cost"] = (
            {sin: confirmed_sin["basic_skills_s1_s3"]["sin_affinity_coverage"][sin] for sin in required}
            if required is not None else None
        )
    sin = {
        "catalog_affinity_coverage_status": "candidate",
        "verified_target_affinity_coverage": confirmed_sin,
        "current_shared_stock": None,
    }
    if not assignments:
        sin["catalog_team_evidence"] = assess_ego_resource_coverage(
            snapshots, {}, active_sinners_by_slug=active,
        )["team"]
    report = {
        "roster": {"active": [roster[slug] for slug in active], "support": [roster[slug] for slug in support]},
        "structure": {
            "roster_status": "valid", "active_count": len(active), "support_count": len(support),
            "distinct_sinners": len(roster), "ego_equipment_status": ego["equipment"]["status"],
            "playability_status_counts": dict(Counter(row["playability_status"] for row in roster.values())),
        },
        "poise": poise,
        "support_passives": passives,
        "ego": ego,
        "sin": sin,
        "evidence": {
            "identity_target": IDENTITY_TARGET,
            "identity_registry": IDENTITY_EVIDENCE.as_posix(), "identity_sources": registry["sources"],
            "identities": identity_evidence,
            "identity_mapping": IDENTITY_MAPPING.as_posix(), "playability_audit": PLAYABILITY.as_posix(),
            "ego_registry": EGO_EVIDENCE.as_posix(), "ego_catalog": EGO_CATALOG.as_posix(),
        },
        "blockers": [
            "Невідомі запас Sin, вибрані навички для Resonance, SP і Poise можливих отримувачів.",
            "Автоматичний пошук Poise-зв’язків охоплює Nightly Stroll і Bestow. Для інших зв’язків потрібні перевірені правила.",
            "Для кандидатних Support Passive потрібні докази ресурсних вимог на Uptie IV за конкретним компонентом.",
            "Для перевірки використання E.G.O потрібні вартість за Threadspin і режимом, правила SP та стан бою.",
            "Доступність Identity та E.G.O в колекції гравця і вимоги прогресу невідомі.",
        ],
    }
    if include_catalog_effects or include_comparison_evidence or component_run is not None:
        from src.mechanics.recommendation_evidence import (
            CATALOG_EFFECT_PREFIXES, catalog_ammunition_evidence, catalog_execution_evidence, catalog_status_evidence, catalog_tag_evidence,
            catalog_form_snapshots, referenced_definitions,
        )
        from src.mechanics.scaling_effect_candidates import STATUS_DICTIONARY, status_unit_evidence
        from src.mechanics.status_dictionary import load_status_dictionary
        from src.recommender.support_team_evidence import CONTROL_RUN, _status_data

        if _search_inputs:
            dictionary, dictionary_path = _search_inputs.definitions.glossary, _search_inputs.definitions.path
        elif (root / STATUS_DICTIONARY).is_file():
            dictionary = json.loads((root / STATUS_DICTIONARY).read_bytes())
            dictionary_path = STATUS_DICTIONARY
        else:
            dictionary = _status_data(root)
            dictionary_path = CONTROL_RUN / "status_definitions.json"
        valid_assignments = [
            assignment for assignment, equipment in zip(assignments, ego["equipment"]["assignments"], strict=True)
            if equipment["status"] == "valid"
        ]
        definitions = _search_inputs.definitions if _search_inputs else load_status_dictionary(root, dictionary, dictionary_path)
        for snapshot in snapshots.values():
            source = snapshot.get("source_snapshot") or {}
            if source.get("sha256") not in definitions.entity_sources:
                definitions.register_entity(root, source.get("html_file"), source.get("sha256"), snapshot.get("source_url"))
        if valid_assignments:
            ego_registry = _search_inputs.ego_registry if _search_inputs else json.loads((root / EGO_EVIDENCE).read_bytes())
            staging_path = (root / EGO_EVIDENCE.parent / ego_registry["staging_run"]).resolve().relative_to(root.resolve())
            for assignment in valid_assignments:
                stored = assignment["ego_record"]
                source = ego_evidence[stored["source_slug"]]["snapshot"]
                if source["source_html_sha256"] not in definitions.entity_sources:
                    definitions.register_entity(root, staging_path / source["html_path"], source["source_html_sha256"],
                                                source["source_url"])
        catalog_snapshots = snapshots if _search_inputs else catalog_form_snapshots(snapshots, definitions)
        staged_observations = None
        catalog_assignments = valid_assignments
        if component_run is not None:
            from src.mechanics.catalog_components import staged_team_components

            staged_observations, component_report = staged_team_components(
                component_staging, roster, catalog_snapshots, valid_assignments, battle_context,
            )
            report["catalog_components"] = {"run": component_run.as_posix(), **component_report}
            excluded_egos = {entry["source_slug"] for entry in component_report["entities"]
                             if entry["kind"] == "ego" and (entry["tier_exception"] or entry.get("iv_component_source"))}
            catalog_assignments = [entry for entry in valid_assignments if entry["ego_record"]["source_slug"] not in excluded_egos]
        block = catalog_status_evidence(
            roster, catalog_snapshots, active_slugs=active_slugs, support_slugs=support_slugs,
            ego_assignments=catalog_assignments,
            named_statuses=tuple(row["name"] for row in dictionary["records"]),
            resource_units=status_unit_evidence(dictionary, dictionary_path.as_posix()),
            include_base_effects=include_comparison_evidence or component_run is not None, dictionary=definitions,
            reviewed_thresholds=None if _search_inputs else reviewed_catalog_thresholds(root),
            staged_observations=staged_observations,
            staged_entities=component_report["entities"] if component_run is not None else (),
            recipient_facts=(battle_context or {}).get("recipient_facts"),
            source_condition_facts=(battle_context or {}).get("source_condition_facts"),
        )
        if include_comparison_evidence:
            report["comparison_status_evidence"] = block
        if _search_inputs:
            report["catalog_status_evidence"] = block
        elif include_catalog_effects or component_run is not None:
            effects = block["effects"] if component_run is not None else [row for row in block["effects"] if row.get("shared_resource_rule_link")
                       or row["effect"]["effect_id"].startswith(CATALOG_EFFECT_PREFIXES)]
            ammunition = catalog_ammunition_evidence(roster, catalog_snapshots, support_slugs, catalog_assignments, definitions, include_shared=True)
            report["catalog_status_evidence"] = {**block, "effects": effects, "status": "candidate" if effects else "unknown",
                                                 "mechanic_definitions": referenced_definitions(effects, block["mechanic_definitions"]),
                                                 "resource_evidence": ammunition,
                                                 "tag_evidence": catalog_tag_evidence(
                                                     catalog_snapshots, support_slugs, catalog_assignments, definitions,
                                                 ),
                                                 "execution_evidence": catalog_execution_evidence(
                                                     roster, catalog_snapshots, support_slugs, catalog_assignments, definitions, ammunition,
                                                 )}
    if include_team_mechanics:
        from src.mechanics.team_interactions import project_team_interactions

        manifest = _search_inputs.manifest if _search_inputs else hashlib.sha256((root / component_run / "audit.json").read_bytes()).hexdigest()
        report["team_mechanics"] = project_team_interactions(report, definitions, battle_context or {}, manifest_sha256=manifest)
    return report


def _field_changes(before: dict, after: dict) -> dict:
    return {
        key: {"before": before.get(key), "after": after.get(key)}
        for key in dict.fromkeys((*before, *after)) if before.get(key) != after.get(key)
    }


def _poise_pairs(report: dict) -> dict:
    pairs = {}
    for row in report["interactions"]:
        effect = row["provenance"]["support_effect"] or {}
        key = (
            row["support_identity"]["slug"], effect.get("source_component_key"), "Poise",
            effect.get("effect_type"), (row["rule"] or {}).get("required_gain_unit"),
            sinner_name_key(row["recipient_identity"]["sinner"]),
        )
        if key in pairs:
            raise ValueError(f"Ambiguous Poise pair: {key}")
        pairs[key] = row
    return pairs


def _poise_comparison(before: dict, after: dict) -> dict:
    old_pairs, new_pairs = _poise_pairs(before), _poise_pairs(after)
    links = {"removed": [], "added": [], "retained": []}
    pair_changes = []
    uncertain = {"new": [], "cleared": []}
    for key in dict.fromkeys((*old_pairs, *new_pairs)):
        old, new = old_pairs.get(key), new_pairs.get(key)
        pair_id = dict(zip(("support_slug", "passive_component_key", "mechanic", "effect_type",
                            "gain_unit", "recipient_sinner"), key, strict=True))
        old_status = old["status"] if old is not None else None
        new_status = new["status"] if new is not None else None
        old_slug = old["recipient_identity"]["slug"] if old is not None else None
        new_slug = new["recipient_identity"]["slug"] if new is not None else None
        retained = old_status == new_status == "potential" and old_slug == new_slug
        if retained:
            links["retained"].append({**pair_id, "recipient_slug": old_slug})
        else:
            if old_status == "potential":
                links["removed"].append({**pair_id, "recipient_slug": old_slug})
            if new_status == "potential":
                links["added"].append({**pair_id, "recipient_slug": new_slug})

        if old != new:
            annotation = "potential_evidence_lost" if (old_status, new_status) == ("potential", "unknown") else None
            pair_changes.append({
                "pair_id": pair_id, "status_changed": old_status != new_status,
                "interpretation": annotation, "before": old, "after": new,
            })
            if new_status == "unknown" and old_status != "unknown":
                uncertain["new"].append(pair_id)
            if old_status == "unknown" and new_status in {"potential", "not_applicable"}:
                uncertain["cleared"].append(pair_id)

    return {
        "potential_links": links,
        "pair_changes": pair_changes,
        "uncertainty": uncertain,
        "features": _field_changes(before["features"], after["features"]),
    }


def _catalog_sin_team(report: dict) -> dict:
    coverage = report["ego"]["resource_coverage"]
    return coverage[0]["report"]["team"] if coverage else report["sin"]["catalog_team_evidence"]


def _sin_coverage_changes(before: dict, after: dict) -> dict:
    return {
        "before": before, "after": after,
        "basic_affinity_changes": _field_changes(
            before["basic_skills_s1_s3"]["sin_affinity_coverage"], after["basic_skills_s1_s3"]["sin_affinity_coverage"],
        ),
        "defense_affinity_changes": _field_changes(
            before["defense_skills"]["sin_affinity_coverage"], after["defense_skills"]["sin_affinity_coverage"],
        ),
        "defense_generation_changes": _field_changes(
            {key: value for key, value in before["defense_skills"].items() if key != "sin_affinity_coverage"},
            {key: value for key, value in after["defense_skills"].items() if key != "sin_affinity_coverage"},
        ),
        "other_source_changes": _field_changes(before["other_sources"], after["other_sources"]),
    }


def _ego_comparison(before: dict, after: dict) -> dict:
    def resource_view(entry):
        report = entry["report"]
        return {key: report[key] for key in (
            "ego", "required_sin_coverage", "verified_affinity_for_displayed_cost", "resource_payment", "actual_use",
        )}

    old_equipment, new_equipment = before["equipment"], after["equipment"]
    assignments = []
    for index, (old, new, old_cost, new_cost) in enumerate(zip(
        old_equipment["assignments"], new_equipment["assignments"],
        before["resource_coverage"], after["resource_coverage"], strict=True,
    )):
        old_resources, new_resources = resource_view(old_cost), resource_view(new_cost)
        assignments.append({
            "assignment_index": index, "equipment_before": old, "equipment_after": new,
            "equipment_changes": _field_changes(old, new),
            "resources_before": old_resources, "resources_after": new_resources,
            "resource_changes": _field_changes(old_resources, new_resources),
        })
    return {
        "equipment_status": {"before": old_equipment["status"], "after": new_equipment["status"]},
        "slot_conflicts": {"before": old_equipment["slot_conflicts"], "after": new_equipment["slot_conflicts"]},
        "assignments": assignments,
        "threadspin_evidence": before["threadspin_evidence"],
        "threadspin_evidence_changes": _field_changes(before["threadspin_evidence"], after["threadspin_evidence"]),
    }


def compare_identity_replacement(
    active_slugs: Sequence[str], support_slugs: Sequence[str], ego_selections: Sequence[dict],
    outgoing_slug: str, incoming_slug: str, *, root: Path = ROOT,
    _catalog: _IdentityCatalog | None = None, _baseline: dict | None = None,
    include_mechanical_comparison: bool = False, owned_resources: dict | None = None,
    unavailable_ego: bool = False,
) -> dict:
    """Compare the same 7+5 loadout with one active Identity changed in place."""
    if outgoing_slug not in active_slugs:
        raise ValueError("Replacement must target an active Identity")
    catalog = _catalog or _load_identity_catalog(root)
    before = _baseline
    if before is None or (include_mechanical_comparison and "comparison_status_evidence" not in before):
        before = analyze_team(active_slugs, support_slugs, ego_selections, root=root, _catalog=catalog,
                              include_comparison_evidence=include_mechanical_comparison)
    deployment_index = active_slugs.index(outgoing_slug)
    after_slugs = list(active_slugs)
    after_slugs[deployment_index] = incoming_slug
    after = before if outgoing_slug == incoming_slug else analyze_team(
        after_slugs, support_slugs, ego_selections, root=root, _catalog=catalog,
        include_comparison_evidence=include_mechanical_comparison,
    )
    old_identity = before["roster"]["active"][deployment_index]
    new_identity = after["roster"]["active"][deployment_index]
    if sinner_name_key(old_identity["sinner"]) != sinner_name_key(new_identity["sinner"]):
        raise ValueError("Replacement Identity must belong to the same Sinner")

    old_team, new_team = _catalog_sin_team(before), _catalog_sin_team(after)
    old_evidence, new_evidence = before["evidence"], after["evidence"]
    changed = outgoing_slug != incoming_slug
    replacement = None
    if changed:
        replacement = {
            "deployment_index": deployment_index, "before": old_identity, "after": new_identity,
            "identity_evidence_status": {
                "before": old_evidence["identities"][outgoing_slug]["status"],
                "after": new_evidence["identities"][incoming_slug]["status"],
            },
        }
    result = {
        "replacement": replacement,
        "roster": {"before": before["roster"], "after": after["roster"]},
        "structure": {"before": before["structure"], "after": after["structure"]},
        "poise": _poise_comparison(before["poise"], after["poise"]),
        "sin": {
            "catalog_candidate": _sin_coverage_changes(old_team["source_coverage"], new_team["source_coverage"]),
            "verified_target": _sin_coverage_changes(
                before["sin"]["verified_target_affinity_coverage"], after["sin"]["verified_target_affinity_coverage"],
            ),
            "substituted_skill_sources": {
                "before": old_team["identities"][deployment_index], "after": new_team["identities"][deployment_index],
            } if changed else None,
            "current_shared_stock": {"before": before["sin"]["current_shared_stock"], "after": after["sin"]["current_shared_stock"]},
        },
        "ego": _ego_comparison(before["ego"], after["ego"]),
        "evidence": {
            **{key: value for key, value in old_evidence.items() if key != "identities"},
            "identities": old_evidence["identities"] | new_evidence["identities"],
        },
        "blockers": before["blockers"],
    }
    if include_mechanical_comparison:
        result["mechanical_comparison"] = compare_team_alternatives(
            before, after, deployment_index=deployment_index, owned_resources=owned_resources,
            unavailable_ego=unavailable_ego,
        )["mechanical_comparison"]
    return result


def _catalog_owners(catalog: _IdentityCatalog, root: Path) -> dict[str, set[str]]:
    owners = defaultdict(set)
    for slug, entries in catalog.mapping.items():
        for entry in entries:
            owners[slug].update(sinner_name_key(row["sinner"]) for row in catalog.seed.get(entry["local_id_code"], []))
    # Explicit owner labels can surface unresolved rows for diagnostics.
    for path, key in ((UNMATCHED_IDENTITIES, "source_slug"), (IDENTITY_SOURCE_INDEX, "external_slug")):
        if (root / path).is_file():
            for row in _csv_rows(root / path):
                if row[key] in catalog.mapping:
                    owners[row[key]].add(sinner_name_key(row["sinner"]))
    return {slug: names & SINNER_KEYS for slug, names in owners.items()}


def _replacement_summary(comparison: dict) -> dict:
    features = comparison["poise"]["features"]
    candidate_sin = comparison["sin"]["catalog_candidate"]
    verified_sin = comparison["sin"]["verified_target"]
    identity = comparison["replacement"]["after"]
    source = comparison["evidence"]["identities"][identity["source_slug"]]
    transition_count = len(comparison["poise"]["uncertainty"]["new"])
    verified_affinities = [
        {"source": group, "sin": sin}
        for group in ("basic_affinity_changes", "defense_affinity_changes")
        for sin, change in verified_sin[group].items() if change["after"] == "present"
    ]
    uncertainty = list(comparison["blockers"])
    if source.get("source_issue"):
        uncertainty.insert(0, "Бракує локального JSON або HTML Identity. Дані її механік залишаються невідомими.")
    if source["status"] == "candidate":
        uncertainty.insert(0, "Для альтернативи бракує польових доказів Level 65 / Uptie IV.")
    if transition_count:
        uncertainty.insert(0, f"Пар Poise, що перейшли в unknown: {transition_count}. Фактичне спрацювання невідоме.")
    return {
        "change": f'{comparison["replacement"]["before"]["name"]} → {identity["name"]}',
        "retained": "Збережено порядок решти активних Identity, п’ять слотів підтримки та призначення E.G.O.",
        "verified_affinities_added": verified_affinities,
        "candidate_observations": {
            "poise_potency": features.get("potential_poise_potency_interactions"),
            "poise_count": features.get("potential_poise_count_interactions"),
            "attack_affinity_changes": candidate_sin["basic_affinity_changes"],
            "defense_affinity_changes": candidate_sin["defense_affinity_changes"],
        },
        "uncertainty": uncertainty,
    }


def find_identity_replacements(
    active_slugs: Sequence[str], support_slugs: Sequence[str], ego_selections: Sequence[dict],
    outgoing_slug: str, *, fixed_identity_ids: Sequence[str] = (), root: Path = ROOT,
) -> dict:
    """Return local same-Sinner replacements with their individual comparison reports.

    Fixed picks are active seed ``id_code`` values, as in the existing optimizer.
    Resolve the catalog and analyze the original roster once for this search.
    """
    if outgoing_slug not in active_slugs:
        raise ValueError("Replacement must target an active Identity")
    catalog = _load_identity_catalog(root)
    baseline = analyze_team(active_slugs, support_slugs, ego_selections, root=root, _catalog=catalog)
    active = baseline["roster"]["active"]
    original = active[active_slugs.index(outgoing_slug)]
    fixed = set(fixed_identity_ids)
    if unknown := fixed - {identity["id_code"] for identity in active}:
        raise ValueError(f"Fixed Identity IDs must be active: {', '.join(sorted(unknown))}")
    if original["id_code"] in fixed:
        raise ValueError(f"Replacement slot is fixed: {original['id_code']}")
    if ego_selections and baseline["structure"]["ego_equipment_status"] != "valid":
        issues = sorted({issue for assignment in baseline["ego"]["equipment"]["assignments"]
                         for issue in (*assignment["violations"], *assignment["unknown"])})
        raise ValueError(f"Baseline E.G.O assignments must be structurally valid: {', '.join(issues)}")

    sinner = sinner_name_key(original["sinner"])
    owners = _catalog_owners(catalog, root)
    slugs = sorted(slug for slug, names in owners.items() if sinner in names and slug != outgoing_slug)
    alternatives, rejected = [], []
    for slug in slugs:
        try:
            entry, identity = catalog.resolve(slug)
            if catalog.mapped_ids[identity["id_code"]] != 1:
                raise _IdentityUnavailable("ambiguous_identity_id", slug)
            if len(owners[slug]) != 1:
                raise _IdentityUnavailable("ambiguous_sinner", slug)
            comparison = compare_identity_replacement(
                active_slugs, support_slugs, ego_selections, outgoing_slug, slug,
                root=root, _catalog=catalog, _baseline=baseline,
            )
        except _IdentityUnavailable as error:
            rejected.append({"source_slug": slug, "reason": error.reason})
            continue

        ego_status = comparison["ego"]["equipment_status"]["after"]
        if ego_selections and ego_status == "invalid":
            rejected.append({
                "source_slug": slug, "reason": "invalid_ego_assignment",
                "violations": [row["equipment_after"] for row in comparison["ego"]["assignments"]
                               if row["equipment_after"]["violations"]],
            })
            continue
        alternatives.append({
            "source_slug": slug, "name": entry["identity_name"],
            "status": "valid" if not ego_selections or ego_status == "valid" else "unknown",
            "summary": _replacement_summary(comparison), "comparison": comparison,
        })

    return {
        "original_identity": original, "fixed_identity_ids": sorted(fixed),
        "catalog_sources": [path.as_posix() for path in (IDENTITY_MAPPING, IDENTITY_SEED, PLAYABILITY,
                                                          UNMATCHED_IDENTITIES, IDENTITY_SOURCE_INDEX)
                            if (root / path).is_file()],
        "order": "source_slug",
        "counts": {"found": len(slugs), "admissible": sum(row["status"] == "valid" for row in alternatives),
                   "rejected": len(rejected), "unresolved": sum(row["status"] == "unknown" for row in alternatives)},
        "alternatives": alternatives, "rejected": rejected,
    }


def _criteria_structure(report: dict) -> dict:
    structure, equipment = report["structure"], report["ego"]["equipment"]
    statuses = (structure["roster_status"], equipment["status"])
    status = "unknown"
    if "invalid" in statuses:
        status = "invalid"
    elif statuses[0] == "valid" and (statuses[1] == "valid" or not equipment["assignments"]):
        status = "valid"
    return {"status": status, "roster": structure, "equipment": equipment}


def _criteria_poise(report: dict) -> dict:
    observations = {"poise_potency": [], "poise_count": [], "unknown_interactions": []}
    for key, row in _poise_pairs(report["poise"]).items():
        if row["status"] == "potential":
            group = key[4]
        elif row["status"] == "unknown":
            group = "unknown_interactions"
        else:
            continue
        provenance = row["provenance"]
        support = provenance["support_effect"] or {}
        observations[group].append({
            "pair_id": key, "recipient_slug": row["recipient_identity"]["slug"],
            "verification_status": row["verification_status"], "reason": row["reason"],
            "resource_activation": row["resource_activation"],
            "recipient_selection": row["recipient_selection"], "actual_trigger": row["actual_trigger"],
            "active_snapshot": provenance["active_snapshot"],
            "support_snapshot": provenance["support_snapshot"],
            "support_effect_id": support.get("effect_id"),
            "skill_effect_ids": [item["effect"]["effect_id"] for item in provenance["matching_skill_effects"]],
        })
    return observations


def _criteria_sin(report: dict, index: int) -> dict:
    team = _catalog_sin_team(report)
    basic = "basic_skills_s1_s3"
    affinity = "sin_affinity_coverage"
    return {
        "candidate_team_coverage": team["source_coverage"][basic][affinity],
        "verified_team_coverage": report["sin"]["verified_target_affinity_coverage"][basic][affinity],
        "candidate_slot_skills": team["identities"][index]["skills"],
        "current_shared_stock": report["sin"]["current_shared_stock"],
        "assignments": [{key: row["report"][key] for key in (
            "ego", "required_sin_coverage", "verified_affinity_for_displayed_cost", "resource_payment",
        )} for row in report["ego"]["resource_coverage"]],
    }


def _candidate_required_coverage(view: dict) -> dict:
    return {row["ego"]["slug"]: row["required_sin_coverage"] for row in view["assignments"]}


def _criteria_identity(review: dict) -> dict:
    return {
        **{key: value for key, value in review.items() if key != "fields"},
        "field_statuses": {path: field["status"] for path, field in review["fields"].items()},
    }


def _descriptive_criterion(first: Any, second: Any, *, source: str, reason: str) -> dict:
    return {
        "role": "descriptive", "source": source, "advantage_rule": None,
        "status": "equal" if first and first == second else "insufficient_evidence",
        "comparison_scope": "recorded_observations_only", "reason": reason,
        "observations": {"first": first, "second": second},
    }


def compare_team_alternatives(first: dict, second: dict, *, deployment_index: int,
                              owned_resources: dict | None = None, unavailable_ego: bool = False) -> dict:
    """Compare two analyze_team reports for the same active slot and fixed 7+5 context.

    E.G.O assignment differences are supported for explicit feasibility checks.
    Equality on a descriptive criterion refers to observed evidence only.
    """
    first_active, second_active = first["roster"]["active"], second["roster"]["active"]
    if not 0 <= deployment_index < len(first_active) or not 0 <= deployment_index < len(second_active):
        raise ValueError("Comparison must target an active deployment index")
    index = deployment_index
    first_identity, second_identity = first_active[index], second_active[index]
    if (sinner_name_key(first_identity["sinner"]) != sinner_name_key(second_identity["sinner"])
        or first_active[:index] != second_active[:index] or first_active[index + 1:] != second_active[index + 1:]
        or first["roster"]["support"] != second["roster"]["support"]):
        raise ValueError("Comparison requires the same Sinner slot and the same remaining roster")

    first_structure, second_structure = _criteria_structure(first), _criteria_structure(second)
    statuses = first_structure["status"], second_structure["status"]
    feasibility = {
        ("valid", "invalid"): "first_advantage", ("invalid", "valid"): "second_advantage",
        ("valid", "valid"): "equal", ("invalid", "invalid"): "equal",
    }.get(statuses, "insufficient_evidence")
    criteria = {"structure": {
        "role": "feasibility", "source": "7+5 roster and E.G.O equipment validators",
        "advantage_rule": "known_valid_over_known_invalid",
        "comparison_scope": "structural_status_only", "status": feasibility,
        "reason": "structural_status_unresolved" if "unknown" in statuses else "known_validator_results",
        "observations": {"first": first_structure, "second": second_structure},
    }}

    first_poise, second_poise = _criteria_poise(first), _criteria_poise(second)
    for unit in ("poise_potency", "poise_count"):
        criteria[unit] = _descriptive_criterion(
            first_poise[unit], second_poise[unit], source="Poise potential links for the named gain unit",
            reason="discovered_links_do_not_establish_activation_or_combat_benefit",
        )
    criteria["unknown_interactions"] = _descriptive_criterion(
        first_poise["unknown_interactions"], second_poise["unknown_interactions"],
        source="Poise pairs with status unknown and their evidence gaps",
        reason="unresolved_pairs_describe_evidence_coverage",
    )
    poise_diff = _poise_comparison(first["poise"], second["poise"])
    for row in poise_diff["pair_changes"]:
        old, new = row["before"], row["after"]
        if old and new and {old["status"], new["status"]} == {"potential", "unknown"}:
            group = row["pair_id"]["gain_unit"]
            criteria[group].setdefault("potential_unknown_transitions", []).append({
                "pair_id": row["pair_id"], "first": old["status"], "second": new["status"],
                "reason": "difference_in_evidence_for_potential_link",
            })

    first_sin, second_sin = _criteria_sin(first, index), _criteria_sin(second, index)
    first_loadout, second_loadout = (
        Counter((sinner_name_key(row["assigned_sinner"] or ""), row["ego_id"], row["slot"])
                for row in structure["equipment"]["assignments"])
        for structure in (first_structure, second_structure)
    )
    sin_reason = "required_sin_at_threadspin_iv_unverified"
    if first_loadout != second_loadout:
        sin_reason = "different_ego_assignments"
    elif not first_loadout:
        sin_reason = "required_sin_unspecified"
    first_coverage = _candidate_required_coverage(first_sin)
    second_coverage = _candidate_required_coverage(second_sin)
    candidate_status = "insufficient_evidence"
    if (first_loadout and first_loadout == second_loadout and statuses == ("valid", "valid")
        and first_coverage and second_coverage
        and all(coverage and all(value in {"present", "absent"} for value in coverage.values())
                for coverage in (*first_coverage.values(), *second_coverage.values()))):
        candidate_status = "equal" if first_coverage == second_coverage else "different"
    criteria["required_sin_s1_s3"] = {
        "role": "descriptive", "source": "candidate E.G.O costs and candidate or target-verified attack affinities",
        "advantage_rule": None, "comparison_scope": "attack_affinity_presence_only",
        "status": "insufficient_evidence", "reason": sin_reason,
        "candidate_required_coverage_relation": candidate_status,
        "candidate_team_coverage_changes": _field_changes(
            first_sin["candidate_team_coverage"], second_sin["candidate_team_coverage"],
        ),
        "verified_team_coverage_changes": _field_changes(
            first_sin["verified_team_coverage"], second_sin["verified_team_coverage"],
        ),
        "observations": {"first": first_sin, "second": second_sin},
    }
    criteria["identity_target_evidence"] = _descriptive_criterion(
        _criteria_identity(first["evidence"]["identities"][first_identity["source_slug"]]),
        _criteria_identity(second["evidence"]["identities"][second_identity["source_slug"]]),
        source="active slot field evidence and snapshot lineage",
        reason="target_standard_coverage_describes_reliability",
    )
    criteria["identity_target_evidence"]["registry"] = {
        label: report["evidence"]["identity_registry"]
        for label, report in (("first", first), ("second", second))
    }
    result = {
        "deployment_index": index, "identity_target": IDENTITY_TARGET,
        "identities": {"first": first_identity, "second": second_identity},
        "criteria": criteria,
        "conclusion": "structural_exclusion" if feasibility in {"first_advantage", "second_advantage"}
        else "no_justified_preference",
        "pareto": {"status": "insufficient_evidence", "strict_dominance": None,
                   "reason": "directional_mechanical_criteria_unavailable"},
    }
    if "comparison_status_evidence" in first and "comparison_status_evidence" in second:
        comparison = compare_dependencies(
            first, second, shared_context=statuses == ("valid", "valid") and first_loadout == second_loadout
            and not unavailable_ego, poise_diff=poise_diff, identities=(first_identity, second_identity),
            stock=owned_resources,
        )
        public_statuses = {side: "unknown" if unavailable_ego and status == "valid" else status
                           for side, status in zip(("first", "second"), statuses, strict=True)}
        result["mechanical_comparison"] = {
            **comparison, "structural_compatibility": public_statuses,
            "structural_preference": feasibility if not unavailable_ego and result["conclusion"] == "structural_exclusion"
            else None,
        }
        if comparison["preferred"]:
            result["conclusion"] = "local_mechanical_preference"
            result["pareto"]["reason"] = "local_preference_limited_to_compared_dependencies"
    return result


def _criteria_pilot(root: Path = ROOT) -> dict:
    predecessor = INTERIM / "team_mechanical_analysis/pilot_663.json"
    raw = (root / predecessor).read_bytes()
    original = PILOT_REPLACEMENT[0]
    index = PILOT_ACTIVE.index(original)
    slugs = [original, *(row["source_slug"] for row in json.loads(raw)["alternatives"])]
    catalog = _load_identity_catalog(root)
    reports = {}
    for slug in slugs:
        active = list(PILOT_ACTIVE)
        active[index] = slug
        reports[slug] = analyze_team(active, PILOT_SUPPORT, PILOT_EGO, root=root, _catalog=catalog)

    dieci = PILOT_REPLACEMENT[1]
    pairs = {
        "mentor_vs_dieci": (original, dieci),
        "same_coverage_different_evidence": (dieci, "dead-rabbits-boss-meursault"),
        "different_candidate_affinities": ("cinq-assoc-west-section-3-meursault", "r-corp-4th-pack-rhino-meursault"),
        "identical": (dieci, dieci),
    }
    controls = {name: compare_team_alternatives(reports[first], reports[second], deployment_index=index)
                for name, (first, second) in pairs.items()}
    conflict = (*PILOT_EGO, *({"sinner": "Faust", "source_slug": slug}
                             for slug in ("hollow-faust", "everlasting-faust")))
    invalid = analyze_team(PILOT_ACTIVE, PILOT_SUPPORT, conflict, root=root, _catalog=catalog)
    controls["ego_slot_conflict"] = compare_team_alternatives(reports[original], invalid, deployment_index=index)
    conclusions = Counter(
        compare_team_alternatives(first, second, deployment_index=index)["conclusion"]
        for first, second in combinations(reports.values(), 2)
    )
    return {
        "source": {"path": predecessor.as_posix(), "sha256": hashlib.sha256(raw).hexdigest()},
        "alternatives": slugs[1:], "pair_conclusions": dict(conclusions), "controls": controls,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the local team analysis, comparison or replacement search.")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--compare-pilot", action="store_true", help="Compare the control replacement from pilot 662")
    modes.add_argument("--search-pilot", action="store_true", help="Find local candidates for the Meursault slot in pilot 663")
    modes.add_argument("--criteria-pilot", action="store_true", help="Compare control candidates from pilot 663")
    parser.add_argument("--output", type=Path, help="Write the report to a new file")
    parser.add_argument("--component-run", type=Path, help="Use a pinned catalog staging run in the 7+5 pilot")
    parser.add_argument("--team-mechanics", action="store_true", help="Include the structured team mechanics result")
    parser.add_argument("--battle-context", type=Path, help="Read explicit scenario facts from JSON for --team-mechanics")
    args = parser.parse_args()
    if (args.team_mechanics and not args.component_run) or (args.battle_context and not args.team_mechanics):
        parser.error("--team-mechanics requires --component-run and is required for --battle-context")
    if args.component_run and (args.compare_pilot or args.search_pilot or args.criteria_pilot):
        parser.error("--component-run is available for the 7+5 analysis pilot")
    if args.criteria_pilot:
        result = _criteria_pilot()
    elif args.search_pilot:
        result = find_identity_replacements(PILOT_ACTIVE, PILOT_SUPPORT, PILOT_EGO, PILOT_REPLACEMENT[0])
    elif args.compare_pilot:
        result = compare_identity_replacement(PILOT_ACTIVE, PILOT_SUPPORT, PILOT_EGO, *PILOT_REPLACEMENT)
    else:
        context = json.loads(args.battle_context.read_bytes()) if args.battle_context else None
        result = analyze_team(PILOT_ACTIVE, PILOT_SUPPORT, PILOT_EGO, component_run=args.component_run,
                              include_team_mechanics=args.team_mechanics, battle_context=context)
    report = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is None:
        print(report)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8") as stream:
            stream.write(report + "\n")


if __name__ == "__main__":
    main()
