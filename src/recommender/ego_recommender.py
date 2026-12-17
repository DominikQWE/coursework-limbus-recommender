"""
E.G.O recommendation layer for quality-aware build recommender (MVP 0.7.2).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.recommender.build_profiles import (
    LOVE_HATE_TAG_BLOCKLIST,
    BuildProfile,
    get_build_profile,
)
from src.recommender.team_sin_profile import sinner_name_key, validate_team_sin_roster

UNKNOWN_MARKERS = frozenset(
    {
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)


def cell_str(val: Any) -> str:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return ""
    return str(val).strip()


def parse_semicolon_tags(tag_str: str) -> set[str]:
    out: set[str] = set()
    for part in str(tag_str).split(";"):
        t = part.strip().lower().replace(" ", "_")
        if not t or t.upper() in UNKNOWN_MARKERS:
            continue
        out.add(t)
    return out

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INTERIM = PROJECT_ROOT / "data" / "interim"

EGO_SEED_PATH = INTERIM / "ego_seed.csv"
EGO_AUTO_PATH = INTERIM / "ego_seed_auto.csv"

EGO_GRADES = ("ZAYIN", "TETH", "HE", "WAW", "ALEPH")
SINNER_KEYS = frozenset({
    "yi sang", "faust", "don quixote", "ryoshu", "meursault", "hong lu",
    "heathcliff", "ishmael", "rodion", "sinclair", "outis", "gregor",
})

SIN_KEYS: tuple[str, ...] = (
    "wrath",
    "lust",
    "sloth",
    "gluttony",
    "gloom",
    "pride",
    "envy",
)

SIN_TITLE = {s: s.capitalize() for s in SIN_KEYS}

EGO_TAG_FIELDS = (
    "effect_tags",
    "resource_tags",
    "synergy_tags",
    "status_tags",
    "unique_mechanics",
)

EGO_TEXT_FIELDS = (
    "awakening_effect_text",
    "corrosion_effect_text",
    "passive_text",
)

UNKNOWN = "UNKNOWN_FROM_SOURCE"

W_EGO_CORE = 2.5
W_EGO_SECONDARY = 1.2
W_EGO_PASSIVE = 1.5
W_EGO_UNIQUE = 2.0
W_EGO_SIN_AFFINITY = 1.5
W_EGO_ATTACK = 1.0
W_EGO_RESOURCE = 2.0
EGO_VERIFIED_BONUS = 0.5
EGO_UNKNOWN_PENALTY = 0.15


def normalize_sin_name(raw: str) -> str:
    s = cell_str(raw).lower()
    if not s or s.upper() in UNKNOWN_MARKERS:
        return ""
    if s in SIN_KEYS:
        return s
    t = cell_str(raw).strip()
    if t in SIN_TITLE.values():
        return t.lower()
    return s


def parse_sin_resource_cost(raw: str) -> dict[str, int]:
    """Parse wrath:1;sloth:3 into full sin dict with zeros."""
    out = {s: 0 for s in SIN_KEYS}
    text = cell_str(raw)
    if not text or text.upper() in UNKNOWN_MARKERS:
        return out
    for part in text.split(";"):
        part = part.strip()
        if not part or ":" not in part:
            continue
        key, _, val = part.partition(":")
        sin = normalize_sin_name(key)
        if sin not in SIN_KEYS:
            continue
        try:
            out[sin] = max(0, int(val.strip()))
        except ValueError:
            continue
    return out


def parse_ego_tags(row: pd.Series) -> set[str]:
    tags: set[str] = set()
    for field_name in EGO_TAG_FIELDS:
        tags |= parse_semicolon_tags(cell_str(row.get(field_name)))
    for field_name in EGO_TEXT_FIELDS:
        text = cell_str(row.get(field_name))
        if text and text.upper() not in UNKNOWN_MARKERS:
            tags |= parse_semicolon_tags(text)
    return tags


def is_ego_verified(row: pd.Series) -> bool:
    return cell_str(row.get("is_verified")).lower() in {"true", "1", "yes"}


def count_unknown_ego_fields(row: pd.Series) -> int:
    n = 0
    check_fields = (
        "sin_affinity",
        "attack_type",
        "awakening_effect_text",
        "corrosion_effect_text",
        "passive_text",
        "sin_resource_cost",
    ) + EGO_TAG_FIELDS
    for f in check_fields:
        v = cell_str(row.get(f))
        if not v or v.upper() in UNKNOWN_MARKERS:
            n += 1
    return n


def load_ego_dataset(
    seed_path: Path | None = None,
    auto_path: Path | None = None,
) -> pd.DataFrame:
    """Verified seed first; auto fills gaps. Verified wins on duplicate ego_id_code."""
    seed_p = seed_path or EGO_SEED_PATH
    auto_p = auto_path or EGO_AUTO_PATH
    frames: list[pd.DataFrame] = []

    if seed_p.is_file():
        seed_df = pd.read_csv(seed_p, dtype=str).fillna("")
        if len(seed_df) > 0:
            frames.append(seed_df)
    if auto_p.is_file():
        auto_df = pd.read_csv(auto_p, dtype=str).fillna("")
        if len(auto_df) > 0:
            frames.append(auto_df)

    if not frames:
        return pd.DataFrame()

    combined = pd.concat(frames, ignore_index=True)
    if "ego_id_code" not in combined.columns:
        return combined

    def _verified_sort_val(row: pd.Series) -> int:
        return 0 if is_ego_verified(row) else 1

    combined["_sort_v"] = combined.apply(_verified_sort_val, axis=1)
    combined = combined.sort_values(["ego_id_code", "_sort_v"])
    combined = combined.drop_duplicates(subset=["ego_id_code"], keep="first")
    combined = combined.drop(columns=["_sort_v"], errors="ignore")
    return combined.reset_index(drop=True)


@dataclass
class TeamSinGeneration:
    sin_generation_counts: dict[str, int] = field(default_factory=dict)
    covered_sins: list[str] = field(default_factory=list)
    missing_sins_for_ego: dict[str, list[str]] = field(default_factory=dict)
    resource_match_score: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "sin_generation_counts": self.sin_generation_counts,
            "covered_sins": self.covered_sins,
            "missing_sins_for_ego": self.missing_sins_for_ego,
            "resource_match_score": round(self.resource_match_score, 4),
        }


def estimate_team_sin_generation(team_identity_rows: Sequence[pd.Series | dict]) -> TeamSinGeneration:
    """Proxy: count sin appearances across team skill slots (not exact combat SP)."""
    counts = {s: 0 for s in SIN_KEYS}
    for row in team_identity_rows:
        for field in ("skill_1_sin", "skill_2_sin", "skill_3_sin"):
            sin = normalize_sin_name(cell_str(row.get(field)))
            if sin in SIN_KEYS:
                counts[sin] += 1

    covered = [s for s, c in counts.items() if c > 0]
    return TeamSinGeneration(
        sin_generation_counts=counts,
        covered_sins=sorted(covered),
        missing_sins_for_ego={},
        resource_match_score=0.0,
    )


def _single_ego_label(
    values: Iterable[Any], normalize: Callable[[str], str], allowed: Collection[str]
) -> str | None:
    labels = {
        normalize(value) for value in map(cell_str, values)
        if value and value.upper() not in UNKNOWN_MARKERS
    }
    if len(labels) == 1:
        label = next(iter(labels))
        if label in allowed:
            return label
    return None


def assess_ego_equipment(
    assignments: Sequence[dict],
    *,
    active_sinners_by_slug: dict[str, str],
) -> dict:
    """Validate the explicit assignments in a seven-active-Sinner roster.

    Each assignment supplies a `sinner` and an `ego_record` (staging payload
    or catalog/seed row). An omitted `slot` uses the record's resolved grade.
    The verdict covers owner, active roster membership, and slot occupancy.
    Player collection and mandatory/default ZAYIN behavior remain separate.
    """
    slugs, sinners = validate_team_sin_roster([
        {"id_code": slug, "sinner": sinner} for slug, sinner in active_sinners_by_slug.items()
    ])
    active = {sinner_name_key(sinner): slug for slug, sinner in zip(slugs, sinners)}
    slots = defaultdict(list)
    rows = []

    for index, assignment in enumerate(assignments):
        record = assignment.get("ego_record") or {}
        parsed = record.get("parsed")
        parsed = parsed if isinstance(parsed, dict) else {}
        metadata = record.get("index_metadata")
        metadata = metadata if isinstance(metadata, dict) else {}
        owners = {
            "index": metadata.get("sinner"), "record": record.get("sinner"), "detail": parsed.get("sinner"),
        }
        grades = {
            "index": metadata.get("grade"), "record": record.get("grade"),
            "detail": parsed.get("grade"), "seed": record.get("ego_risk_level"),
        }
        owner = _single_ego_label(owners.values(), sinner_name_key, SINNER_KEYS)
        grade = _single_ego_label(grades.values(), str.upper, EGO_GRADES)
        collection_issues = record.get("collection_issues") or ()
        if "index_name_mismatch" in collection_issues:
            owner = grade = None
        assigned_sinner = assignment.get("sinner")
        assignee = _single_ego_label((assigned_sinner,), sinner_name_key, SINNER_KEYS)
        requested_slot = assignment.get("slot")
        slot = (
            grade if requested_slot is None
            else _single_ego_label((requested_slot,), str.upper, EGO_GRADES)
        )
        seed_slot = _single_ego_label((record.get("ego_slot"),), str.upper, EGO_GRADES)
        ego_id = cell_str(record.get("source_slug") or record.get("ego_id_code")) or None

        violations = []
        if owner and owner not in active:
            violations.append("owner_not_active")
        if assignee and assignee not in active:
            violations.append("assignee_not_active")
        if owner and assignee and owner != assignee:
            violations.append("owner_mismatch")
        if grade and slot and grade != slot:
            violations.append("grade_slot_mismatch")

        unknown = []
        if not ego_id or ego_id.upper() in UNKNOWN_MARKERS:
            unknown.append("ego_identifier_unknown")
        if owner is None:
            unknown.append("owner_unknown_or_conflicting")
        if assignee is None:
            unknown.append("assignee_unknown")
        if grade is None:
            unknown.append("grade_unknown_or_conflicting")
        if requested_slot is not None and slot is None:
            unknown.append("slot_unknown")
        if seed_slot and grade and seed_slot != grade:
            unknown.append("seed_slot_conflicts_with_grade")

        if violations:
            status = "invalid"
        elif unknown:
            status = "unknown"
        else:
            status = "valid"
            slots[assignee, slot].append(index)

        rows.append({
            "ego_id": ego_id,
            "assigned_sinner": assigned_sinner,
            "active_identity_slug": active.get(assignee),
            "owner": owner,
            "grade": grade,
            "slot": slot,
            "status": status,
            "violations": violations,
            "unknown": unknown,
            "provenance": {
                "owner_labels": owners,
                "grade_labels": grades,
                "seed_slot": record.get("ego_slot"),
                "source_url": parsed.get("source_url") or record.get("source_url"),
                "source_html_sha256": parsed.get("source_html_sha256"),
                "collected_at_utc": record.get("collected_at_utc"),
                "collection_status": record.get("collection_status"),
                "collection_issues": record.get("collection_issues"),
                "source_standard": parsed.get("source_standard", record.get("source_standard")),
                "mechanics_verified": parsed.get("mechanics_verified", record.get("mechanics_verified")),
                "catalog_threadspin_iv_verified": record.get("threadspin_iv_verified"),
                "seed_is_verified": record.get("is_verified"),
            },
        })

    conflicts = []
    for (sinner, slot), indices in slots.items():
        if len(indices) > 1:
            conflicts.append({"sinner": sinner, "slot": slot, "assignment_indices": indices})
            for index in indices:
                rows[index]["status"] = "invalid"
                rows[index]["violations"].append("slot_conflict")

    statuses = {row["status"] for row in rows}
    status = "invalid" if "invalid" in statuses else "valid" if statuses == {"valid"} else "unknown"
    return {
        "status": status,
        "assignments": rows,
        "slot_conflicts": conflicts,
        "player_availability": "unknown",
        "rules": {
            "one_ego_per_grade_per_sinner": {
                "grades": EGO_GRADES,
                "client_build_id": "26652290",
                "client_asset": "LimbusCompany_Data/sharedassets2.assets",
                "slot_object_prefix": "FormationEgoSlot_",
                "cross_check_url": "https://limbuscompany.wiki.gg/wiki/E.G.O/Gameplay",
            },
            "mandatory_base_ego": "unknown",
            "base_ego_reset_notice": "https://lcna.whosmalikx.com/notices/2025-06-30-2025-july-3rd-scheduled-update-notice/",
        },
    }


def _attack_sin_evidence(snapshot: dict) -> tuple[dict, list[dict], bool]:
    skills = snapshot.get("skills")
    skills = skills if isinstance(skills, list) else []
    row = {}
    evidence = []
    for slot in (1, 2, 3):
        candidates = [
            {"name": skill.get("name"), "sin": skill.get("sin")}
            for skill in skills
            if isinstance(skill, dict) and type(skill.get("slot")) is int and skill["slot"] == slot
        ]
        sin = normalize_sin_name(candidates[0]["sin"]) if len(candidates) == 1 else None
        sin = sin if sin in SIN_KEYS else None
        row[f"skill_{slot}_sin"] = sin
        evidence.append({"slot": slot, "sin": sin, "source_skills": candidates})

    complete = (
        len(skills) == 3
        and all(row.values())
        and not snapshot.get("collection_issues")
        and snapshot.get("status") != "needs_review"
    )
    return row, evidence, complete


def _defense_sin_evidence(snapshot: dict, slug: str) -> list[dict]:
    cards = snapshot.get("defense_skills")
    if not isinstance(cards, list):
        return []

    evidence = []
    for index, card in enumerate(cards):
        if not isinstance(card, dict):
            continue
        name = " ".join(cell_str(card.get("name")).casefold().split())
        text = " ".join(cell_str(card.get("text")).casefold().split())
        header = text.partition(" base power ")[0]
        prefix, separator, kind = header.rpartition(f" {name} ")
        header_sin = ""
        if name and separator and kind in {
            "guard", "evade", "counter", "clashable guard", "clashable counter", "power counter",
        }:
            header_sin = normalize_sin_name(prefix)
        structured_sin = normalize_sin_name(card.get("sin"))
        sin = structured_sin or header_sin
        if sin not in SIN_KEYS or (structured_sin and header_sin and structured_sin != header_sin):
            sin = None
        evidence.append({
            "source_component_key": f"{slug}:defense_skills:{index}",
            "name": card.get("name"),
            "sin": sin,
            "source_sin": card.get("sin"),
            "source_text": card.get("text"),
        })
    return evidence


def assess_ego_resource_coverage(
    identity_snapshots: dict[str, dict],
    ego_record: dict,
    *,
    active_sinners_by_slug: dict[str, str],
) -> dict:
    """Compare a staged or parsed E.G.O cost with seven active Identities.

    The existing sin_coverage and required_sin_coverage refer to S1–S3.
    Defense cards, including alternates listed with them by the source, are
    reported as separate affinity evidence. Resource payment requires a known
    shared Sin stock and a confirmed cost for the intended E.G.O use.
    """
    identity_ids, sinners = validate_team_sin_roster([
        {"id_code": slug, "sinner": sinner} for slug, sinner in active_sinners_by_slug.items()
    ])
    rows = []
    identities = []
    for slug, sinner in zip(identity_ids, sinners):
        snapshot = identity_snapshots.get(slug) or {}
        row, skill_evidence, complete = _attack_sin_evidence(snapshot)
        rows.append(row)
        identities.append({
            "slug": slug,
            "sinner": sinner,
            "skills": skill_evidence,
            "defense_skills": _defense_sin_evidence(snapshot, slug),
            "attack_sin_coverage_complete": complete,
            "provenance": {
                key: snapshot.get(key) for key in (
                    "source_url", "source_snapshot", "source_standard", "target_standard",
                    "target_standard_verified_by_page", "status", "collection_issues",
                )
            },
        })

    represented_sins = estimate_team_sin_generation(rows).covered_sins
    complete = all(identity["attack_sin_coverage_complete"] for identity in identities)
    coverage = dict.fromkeys(SIN_KEYS, "absent" if complete else "unknown")
    coverage.update(dict.fromkeys(represented_sins, "present"))
    defense_coverage = dict.fromkeys(SIN_KEYS, "unknown")
    for identity in identities:
        for card in identity["defense_skills"]:
            if card["sin"] is not None:
                defense_coverage[card["sin"]] = "present"

    parsed = ego_record.get("parsed", ego_record) or {}
    reported_cost = parsed.get("resource_cost")
    issues = ego_record.get("collection_issues") or []
    warnings = parsed.get("extraction_warnings") or []
    cost = None
    if (
        isinstance(reported_cost, dict)
        and reported_cost
        and all(sin in SIN_KEYS and type(amount) is int and amount > 0 for sin, amount in reported_cost.items())
        and "resource_cost_index_mismatch" not in issues
        and not {"resource_cost_missing", "missing_section:hero"}.intersection(warnings)
    ):
        cost = reported_cost.copy()

    metadata = ego_record.get("index_metadata") or {}
    return {
        "ego": {
            "slug": ego_record.get("source_slug"),
            "name": parsed.get("display_name") or metadata.get("display_name"),
            "sinner": metadata.get("sinner"),
            "grade": metadata.get("grade"),
            "resource_cost": cost,
            "resource_cost_status": "candidate" if cost is not None else "unknown",
            "sanity_display": parsed.get("sanity_display"),
            "source_standard": parsed.get("source_standard"),
            "mechanics_verified": parsed.get("mechanics_verified"),
            "provenance": {
                "source_url": parsed.get("source_url"),
                "source_html_sha256": parsed.get("source_html_sha256"),
                "collected_at_utc": ego_record.get("collected_at_utc"),
                "collection_status": ego_record.get("collection_status"),
                "collection_issues": ego_record.get("collection_issues"),
                "extraction_warnings": parsed.get("extraction_warnings"),
                "reported_resource_cost": reported_cost,
            },
        },
        "team": {
            "scope": "active_attack_skills_s1_s3",
            "attack_sin_coverage_complete": complete,
            "sin_coverage": coverage,
            "source_coverage": {
                "basic_skills_s1_s3": {"sin_affinity_coverage": coverage.copy()},
                "defense_skills": {
                    "sin_affinity_coverage": defense_coverage,
                    "generation_status": "unknown",
                    "generation_reason": "defense_generation_unverified_for_snapshot_skills",
                    "rule_evidence": {
                        "source_url": "https://limbuscompany.wiki.gg/wiki/Skills#Defense_Skills",
                        "verification_status": "secondary_source",
                        "trigger": "affinity_defense_skill_actually_used",
                        "exclusion": "defending_against_empty_enemy_slot",
                    },
                },
                "other_sources": {
                    "status": "unknown",
                    "reason": "structured_resource_source_coverage_unavailable",
                },
            },
            "identities": identities,
        },
        "required_sin_coverage": {sin: coverage[sin] for sin in cost} if cost is not None else None,
        "resource_payment": {
            "status": "unknown",
            "current_sin_stock": None,
            "reason": "cost_unavailable" if cost is None else "confirmed_cost_and_current_stock_required",
        },
        "actual_use": {
            "status": "unknown",
            "required_context": [
                "confirmed_resource_cost_and_threadspin",
                "eligible_active_owner_and_equipped_slot",
                "current_shared_sin_stock",
                "verified_sanity_and_usage_rules",
                "current_sanity_and_battle_state",
            ],
        },
    }


def assess_ego_compatibility(
    identity_snapshots: dict[str, dict],
    assignments: Sequence[dict],
    *,
    active_sinners_by_slug: dict[str, str],
) -> dict:
    """Report loadout equipment and per-assignment resource evidence.

    Each resource report references the corresponding row in
    equipment["assignments"] by index. Coverage is diagnostic even for
    invalid or unresolved assignments. The resource reports describe each
    cost independently because they share no supplied battle stock.
    """
    equipment = assess_ego_equipment(assignments, active_sinners_by_slug=active_sinners_by_slug)
    return {
        "equipment": equipment,
        "resource_coverage": [
            {
                "assignment_index": index,
                "report": assess_ego_resource_coverage(
                    identity_snapshots,
                    assignment.get("ego_record") or {},
                    active_sinners_by_slug=active_sinners_by_slug,
                ),
            }
            for index, assignment in enumerate(assignments)
        ],
    }


def resource_feasibility(
    ego_cost: dict[str, int],
    team_counts: dict[str, int],
) -> tuple[float, list[str]]:
    """Fraction of E.G.O sin requirements met by team skill sin proxy."""
    required = {s: c for s, c in ego_cost.items() if c > 0}
    if not required:
        return 1.0, []
    missing: list[str] = []
    satisfied = 0
    for sin, need in required.items():
        have = team_counts.get(sin, 0)
        if have >= need:
            satisfied += 1
        else:
            missing.append(sin)
    score = satisfied / len(required)
    return score, missing


@dataclass
class EgoScoreResult:
    ego_id_code: str
    ego_name: str
    sinner: str
    total_score: float
    matched_core_tags: list[str] = field(default_factory=list)
    matched_secondary_tags: list[str] = field(default_factory=list)
    matched_status_tags: list[str] = field(default_factory=list)
    matched_unique_mechanics: list[str] = field(default_factory=list)
    matched_sins: list[str] = field(default_factory=list)
    matched_attack_types: list[str] = field(default_factory=list)
    sin_resource_cost: str = ""
    resource_match_score: float = 0.0
    missing_sins: list[str] = field(default_factory=list)
    is_verified: bool = False
    unknown_field_count: int = 0
    warnings: list[str] = field(default_factory=list)
    explanation: str = ""
    source_url: str = ""

    def to_recommendation_dict(self, rank: int, identity_id_code: str = "") -> dict[str, Any]:
        return {
            "rank": rank,
            "identity_id_code": identity_id_code,
            "ego_id_code": self.ego_id_code,
            "ego_name": self.ego_name,
            "sinner": self.sinner,
            "total_score": round(self.total_score, 4),
            "matched_core_tags": ";".join(self.matched_core_tags),
            "matched_secondary_tags": ";".join(self.matched_secondary_tags),
            "matched_status_tags": ";".join(self.matched_status_tags),
            "matched_unique_mechanics": ";".join(self.matched_unique_mechanics),
            "matched_sins": ";".join(self.matched_sins),
            "matched_attack_types": ";".join(self.matched_attack_types),
            "sin_resource_cost": self.sin_resource_cost,
            "resource_match_score": round(self.resource_match_score, 4),
            "missing_sins": ";".join(self.missing_sins),
            "is_verified": str(self.is_verified),
            "unknown_field_count": self.unknown_field_count,
            "warnings": ";".join(self.warnings),
            "explanation": self.explanation,
            "source_url": self.source_url,
        }


def _match_profile_tags(pool: set[str], wanted: tuple[str, ...], profile: BuildProfile) -> list[str]:
    matched: list[str] = []
    for t in wanted:
        tl = t.lower()
        if profile.profile_id == "charge" and tl in LOVE_HATE_TAG_BLOCKLIST:
            continue
        if tl in pool:
            matched.append(tl)
    return matched


def score_ego_for_profile(
    ego_row: pd.Series,
    profile: BuildProfile,
    team_sin: TeamSinGeneration | None = None,
) -> EgoScoreResult:
    tag_pool = parse_ego_tags(ego_row)
    if profile.profile_id == "charge":
        tag_pool -= LOVE_HATE_TAG_BLOCKLIST

    matched_core = _match_profile_tags(tag_pool, profile.core_tags, profile)
    matched_secondary = _match_profile_tags(tag_pool, profile.secondary_tags, profile)
    matched_passive = _match_profile_tags(tag_pool, profile.passive_tags, profile)
    matched_unique = _match_profile_tags(tag_pool, profile.unique_mechanics, profile)
    status_wanted = tuple(
        t for t in profile.core_tags + profile.secondary_tags if "count" in t or t in tag_pool
    )[:8]
    matched_status = _match_profile_tags(tag_pool, status_wanted, profile)

    ego_sin = normalize_sin_name(cell_str(ego_row.get("sin_affinity")))
    profile_sins = {normalize_sin_name(s) for s in profile.useful_sins}
    profile_sins = {s for s in profile_sins if s in SIN_KEYS}
    matched_sins = [ego_sin] if ego_sin in profile_sins else []

    atk = cell_str(ego_row.get("attack_type")).lower()
    if atk in UNKNOWN_MARKERS:
        atk = ""
    profile_atks = {a.lower() for a in profile.useful_attack_types}
    matched_atk = [atk] if atk and atk in profile_atks else []

    cost_raw = cell_str(ego_row.get("sin_resource_cost"))
    cost_dict = parse_sin_resource_cost(cost_raw)
    res_score = 1.0
    missing: list[str] = []
    if team_sin is not None:
        res_score, missing = resource_feasibility(cost_dict, team_sin.sin_generation_counts)

    core_score = len(matched_core) * W_EGO_CORE
    secondary_score = len(matched_secondary) * W_EGO_SECONDARY
    passive_score = len(matched_passive) * W_EGO_PASSIVE
    unique_score = len(matched_unique) * W_EGO_UNIQUE
    sin_score = len(matched_sins) * W_EGO_SIN_AFFINITY
    atk_score = len(matched_atk) * W_EGO_ATTACK
    resource_score = res_score * W_EGO_RESOURCE

    verified = is_ego_verified(ego_row)
    verified_bonus = EGO_VERIFIED_BONUS if verified else 0.0

    unknown_n = count_unknown_ego_fields(ego_row)
    unknown_penalty = unknown_n * EGO_UNKNOWN_PENALTY

    total = (
        core_score
        + secondary_score
        + passive_score
        + unique_score
        + sin_score
        + atk_score
        + resource_score
        + verified_bonus
        - unknown_penalty
    )

    warnings: list[str] = []
    if unknown_n >= 3:
        warnings.append("багато полів UNKNOWN_FROM_SOURCE")
    if atk == "" or cell_str(ego_row.get("attack_type")).upper() in UNKNOWN_MARKERS:
        warnings.append("attack_type невідомий")
    if cell_str(ego_row.get("corrosion_effect_text")).upper() in UNKNOWN_MARKERS:
        warnings.append("corrosion невідома")
    if cell_str(ego_row.get("passive_text")).upper() in UNKNOWN_MARKERS:
        warnings.append("passive невідомий")
    if missing:
        warnings.append(f"бракує гріхів команди: {', '.join(missing)}")

    parts: list[str] = []
    if matched_core:
        parts.append(f"ядро: {', '.join(matched_core)}")
    if matched_sins:
        parts.append(f"афінність: {', '.join(matched_sins)}")
    if cost_raw and cost_raw.upper() not in UNKNOWN_MARKERS:
        parts.append(f"вартість: {cost_raw}")
    parts.append(f"ресурси (proxy): {res_score:.0%}")
    if verified:
        parts.append("verified E.G.O")
    if warnings:
        parts.append(f"увага: {'; '.join(warnings[:2])}")

    return EgoScoreResult(
        ego_id_code=cell_str(ego_row.get("ego_id_code")),
        ego_name=cell_str(ego_row.get("ego_name")),
        sinner=cell_str(ego_row.get("sinner")),
        total_score=total,
        matched_core_tags=matched_core,
        matched_secondary_tags=matched_secondary,
        matched_status_tags=matched_status,
        matched_unique_mechanics=matched_unique,
        matched_sins=matched_sins,
        matched_attack_types=matched_atk,
        sin_resource_cost=cost_raw,
        resource_match_score=res_score,
        missing_sins=missing,
        is_verified=verified,
        unknown_field_count=unknown_n,
        warnings=warnings,
        explanation="; ".join(parts) if parts else "слабкий збіг E.G.O",
        source_url=cell_str(ego_row.get("source_url")),
    )


def recommend_ego_for_identity(
    identity_row: pd.Series,
    profile: BuildProfile | str,
    ego_df: pd.DataFrame,
    top_n: int = 3,
    team_sin: TeamSinGeneration | None = None,
) -> list[dict[str, Any]]:
    if isinstance(profile, str):
        profile = get_build_profile(profile)
    if ego_df is None or ego_df.empty:
        return []

    sinner = cell_str(identity_row.get("sinner"))
    id_code = cell_str(identity_row.get("id_code"))
    subset = ego_df[ego_df["sinner"].astype(str).str.strip() == sinner]
    if subset.empty:
        return []

    results: list[EgoScoreResult] = []
    for _, ego_row in subset.iterrows():
        scored = score_ego_for_profile(ego_row, profile, team_sin)
        if scored.total_score > 0 or scored.matched_core_tags:
            results.append(scored)

    results.sort(key=lambda r: r.total_score, reverse=True)
    return [
        r.to_recommendation_dict(i + 1, identity_id_code=id_code)
        for i, r in enumerate(results[:top_n])
    ]


@dataclass
class EgoTeamRecommendation:
    per_member: list[dict[str, Any]]
    team_sin_generation: TeamSinGeneration
    ego_resource_coverage: str
    ego_synergy_summary: str
    ego_recommendations: list[dict[str, Any]] = field(default_factory=list)


def recommend_ego_for_team(
    team_identity_rows: list[pd.Series],
    profile: BuildProfile | str,
    ego_df: pd.DataFrame,
    top_n_per_sinner: int = 2,
) -> EgoTeamRecommendation:
    if isinstance(profile, str):
        profile = get_build_profile(profile)

    team_sin = estimate_team_sin_generation(team_identity_rows)
    per_member: list[dict[str, Any]] = []
    all_ego_recs: list[dict[str, Any]] = []

    for row in team_identity_rows:
        recs = recommend_ego_for_identity(
            row, profile, ego_df, top_n=top_n_per_sinner, team_sin=team_sin
        )
        per_member.append(
            {
                "identity_id_code": cell_str(row.get("id_code")),
                "display_name": cell_str(row.get("display_name")),
                "sinner": cell_str(row.get("sinner")),
                "ego_options": recs,
            }
        )
        all_ego_recs.extend(recs)

    # Aggregate resource coverage for team vs union of ego costs
    ego_costs_union = {s: 0 for s in SIN_KEYS}
    for rec in all_ego_recs:
        cost = parse_sin_resource_cost(str(rec.get("sin_resource_cost", "")))
        for s, v in cost.items():
            ego_costs_union[s] = max(ego_costs_union[s], v)

    team_res_score, team_missing = resource_feasibility(
        ego_costs_union, team_sin.sin_generation_counts
    )
    team_sin.resource_match_score = team_res_score
    team_sin.missing_sins_for_ego = {"team_union": team_missing}

    core_union: set[str] = set()
    for rec in all_ego_recs:
        core_union |= set(str(rec.get("matched_core_tags", "")).split(";")) - {""}

    profile_core = {t.lower() for t in profile.core_tags}
    overlap = sorted(core_union & profile_core)

    ego_resource_coverage = (
        f"proxy_match={team_res_score:.0%}; team_sin_counts="
        f"{ {k: v for k, v in team_sin.sin_generation_counts.items() if v} }; "
        f"missing={team_missing or '—'}"
    )
    ego_synergy_summary = (
        f"E.G.O з профілем {profile.display_name}: спільні core-теги {', '.join(overlap) or '—'}; "
        f"рекомендацій E.G.O: {len(all_ego_recs)}"
    )

    return EgoTeamRecommendation(
        per_member=per_member,
        team_sin_generation=team_sin,
        ego_resource_coverage=ego_resource_coverage,
        ego_synergy_summary=ego_synergy_summary,
        ego_recommendations=all_ego_recs,
    )
