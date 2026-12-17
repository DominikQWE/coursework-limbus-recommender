"""
Quality-aware identity recommender over frozen identities_seed (MVP 0.7.0).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.recommender.build_profiles import (
    LOVE_HATE_TAG_BLOCKLIST,
    BuildProfile,
    get_build_profile,
)
from src.recommender.ego_recommender import (
    EgoTeamRecommendation,
    load_ego_dataset,
    recommend_ego_for_team,
)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
INTERIM = PROJECT_ROOT / "data" / "interim"

SEED_PATH = INTERIM / "identities_seed.csv"
QUALITY_REPORT_PATH = INTERIM / "identity_dataset_final_report.csv"
PASSIVE_PROPOSALS_PATH = INTERIM / "identity_passive_tag_proposals.csv"

UNKNOWN_MARKERS = frozenset(
    {
        "UNKNOWN",
        "UNKNOWN_FROM_SOURCE",
        "UNKNOWN_FROM_SCREENSHOT",
        "UNKNOWN_OR_NOT_APPLICABLE",
    }
)

TAG_FIELDS = (
    "status_tags",
    "passive_tags",
    "ego_focus",
    "skill_1_effect_tags",
    "skill_2_effect_tags",
    "skill_3_effect_tags",
    "defense_skill_effect_tags",
)

ATTACK_TYPE_FIELDS = ("skill_1_attack_type", "skill_2_attack_type", "skill_3_attack_type")
SIN_FIELDS = ("skill_1_sin", "skill_2_sin", "skill_3_sin")

QUALITY_TIER_WEIGHTS: dict[str, float] = {
    "verified_clean": 1.0,
    "verified_needs_minor_cleanup": 0.95,
    "unverified_low_risk": 0.85,
    "unverified_medium_risk": 0.65,
    "unverified_high_risk": 0.45,
}

# Scoring weights
W_CORE = 3.0
W_SECONDARY = 1.5
W_SIN = 1.0
W_ATTACK = 1.0
W_PASSIVE = 2.0
W_UNIQUE = 2.5
W_ARCHETYPE = 2.0
VERIFICATION_BONUS = 1.0
PENALTY_SCALE = 2.0
HIGH_ISSUE_PENALTY = 0.12
MEDIUM_ISSUE_PENALTY = 0.04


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


def load_identity_dataset(path: Path | None = None) -> pd.DataFrame:
    p = path or SEED_PATH
    if not p.is_file():
        raise FileNotFoundError(f"Identity seed not found: {p}")
    return pd.read_csv(p, dtype=str).fillna("")


def load_quality_report(path: Path | None = None) -> pd.DataFrame:
    p = path or QUALITY_REPORT_PATH
    if not p.is_file():
        raise FileNotFoundError(f"Quality report not found: {p}")
    return pd.read_csv(p, dtype=str).fillna("")


def load_passive_proposals(path: Path | None = None) -> set[str]:
    p = path or PASSIVE_PROPOSALS_PATH
    if not p.is_file():
        return set()
    df = pd.read_csv(p, dtype=str).fillna("")
    ids: set[str] = set()
    for _, row in df.iterrows():
        if cell_str(row.get("proposed_added_tags")):
            ids.add(cell_str(row.get("id_code")))
    return ids


def is_verified_row(row: pd.Series) -> bool:
    return cell_str(row.get("is_verified")).lower() in {"true", "1", "yes"}


def passive_tags_unknown(passive_raw: str) -> bool:
    p = cell_str(passive_raw)
    if not p:
        return True
    return p.upper() in UNKNOWN_MARKERS


def get_identity_quality_weight(
    row: pd.Series,
    quality_row: pd.Series | None,
) -> float:
    tier = cell_str(quality_row.get("quality_tier")) if quality_row is not None else ""
    if tier in QUALITY_TIER_WEIGHTS:
        return QUALITY_TIER_WEIGHTS[tier]
    if is_verified_row(row):
        return 0.95
    return 0.65


def get_passive_quality_weight(
    row: pd.Series,
    passive_proposal_ids: set[str],
) -> float:
    passive_raw = cell_str(row.get("passive_tags"))
    if passive_tags_unknown(passive_raw):
        return 0.2
    id_code = cell_str(row.get("id_code"))
    if id_code in passive_proposal_ids:
        return 0.5
    return 1.0


def collect_identity_tags(row: pd.Series, profile: BuildProfile) -> set[str]:
    tags: set[str] = set()
    for field_name in TAG_FIELDS:
        tags |= parse_semicolon_tags(cell_str(row.get(field_name)))
    if profile.profile_id == "charge":
        tags -= LOVE_HATE_TAG_BLOCKLIST
    return tags


def collect_attack_types(row: pd.Series) -> set[str]:
    out: set[str] = set()
    for f in ATTACK_TYPE_FIELDS:
        v = cell_str(row.get(f))
        if v and v.upper() not in UNKNOWN_MARKERS:
            out.add(v)
    return out


def collect_sins(row: pd.Series) -> set[str]:
    out: set[str] = set()
    for f in SIN_FIELDS:
        v = cell_str(row.get(f))
        if v and v.upper() not in UNKNOWN_MARKERS:
            out.add(v)
    return out


def match_tags(pool: set[str], wanted: tuple[str, ...], profile: BuildProfile) -> list[str]:
    matched: list[str] = []
    for t in wanted:
        tl = t.lower()
        if profile.profile_id == "charge" and tl in LOVE_HATE_TAG_BLOCKLIST:
            continue
        if tl in pool:
            matched.append(tl)
    return matched


def quality_penalty(quality_row: pd.Series | None, quality_weight: float) -> float:
    penalty = (1.0 - quality_weight) * PENALTY_SCALE
    if quality_row is not None:
        try:
            penalty += float(quality_row.get("high_issues") or 0) * HIGH_ISSUE_PENALTY
            penalty += float(quality_row.get("medium_issues") or 0) * MEDIUM_ISSUE_PENALTY
        except ValueError:
            pass
    return penalty


@dataclass
class IdentityScoreResult:
    id_code: str
    display_name: str
    sinner: str
    archetype: str
    total_score: float
    matched_core_tags: list[str] = field(default_factory=list)
    matched_secondary_tags: list[str] = field(default_factory=list)
    matched_passive_tags: list[str] = field(default_factory=list)
    matched_unique_mechanics: list[str] = field(default_factory=list)
    matched_attack_types: list[str] = field(default_factory=list)
    matched_sins: list[str] = field(default_factory=list)
    quality_tier: str = ""
    is_verified: bool = False
    audit_priority: str = ""
    explanation: str = ""
    source_url: str = ""

    def to_recommendation_dict(self, rank: int) -> dict[str, Any]:
        return {
            "rank": rank,
            "id_code": self.id_code,
            "display_name": self.display_name,
            "sinner": self.sinner,
            "archetype": self.archetype,
            "total_score": round(self.total_score, 4),
            "matched_core_tags": ";".join(self.matched_core_tags),
            "matched_secondary_tags": ";".join(self.matched_secondary_tags),
            "matched_passive_tags": ";".join(self.matched_passive_tags),
            "matched_unique_mechanics": ";".join(self.matched_unique_mechanics),
            "matched_attack_types": ";".join(self.matched_attack_types),
            "matched_sins": ";".join(self.matched_sins),
            "quality_tier": self.quality_tier,
            "is_verified": str(self.is_verified),
            "audit_priority": self.audit_priority,
            "explanation": self.explanation,
            "source_url": self.source_url,
        }


def score_identity_for_profile(
    row: pd.Series,
    profile: BuildProfile,
    quality_row: pd.Series | None,
    passive_proposal_ids: set[str],
) -> IdentityScoreResult:
    id_code = cell_str(row.get("id_code"))
    tag_pool = collect_identity_tags(row, profile)
    passive_pool = parse_semicolon_tags(cell_str(row.get("passive_tags")))
    if profile.profile_id == "charge":
        passive_pool -= LOVE_HATE_TAG_BLOCKLIST

    matched_core = match_tags(tag_pool, profile.core_tags, profile)
    matched_secondary = match_tags(tag_pool, profile.secondary_tags, profile)
    matched_passive = match_tags(passive_pool, profile.passive_tags, profile)
    matched_unique = match_tags(tag_pool | passive_pool, profile.unique_mechanics, profile)

    attack_types = collect_attack_types(row)
    sins = collect_sins(row)
    profile_attacks = {a for a in profile.useful_attack_types}
    profile_sins = {s for s in profile.useful_sins}
    matched_attacks = sorted(attack_types & profile_attacks)
    matched_sins = sorted(sins & profile_sins)

    core_score = len(matched_core) * W_CORE
    secondary_score = len(matched_secondary) * W_SECONDARY
    sin_score = len(matched_sins) * W_SIN
    attack_score = len(matched_attacks) * W_ATTACK

    pq_weight = get_passive_quality_weight(row, passive_proposal_ids)
    passive_score = len(matched_passive) * W_PASSIVE * pq_weight
    unique_score = len(matched_unique) * W_UNIQUE

    archetype_bonus = 0.0
    arch = cell_str(row.get("archetype")).lower()
    if arch == profile.profile_id:
        archetype_bonus = W_ARCHETYPE

    verified = is_verified_row(row)
    verification_bonus = VERIFICATION_BONUS if verified else 0.0

    q_weight = get_identity_quality_weight(row, quality_row)
    penalty = quality_penalty(quality_row, q_weight)

    total = (
        core_score
        + secondary_score
        + sin_score
        + attack_score
        + passive_score
        + unique_score
        + archetype_bonus
        + verification_bonus
        - penalty
    )

    tier = cell_str(quality_row.get("quality_tier")) if quality_row is not None else ""
    audit_pri = cell_str(quality_row.get("audit_priority")) if quality_row is not None else ""

    parts: list[str] = []
    if matched_core:
        parts.append(f"ядро: {', '.join(matched_core)}")
    if matched_secondary:
        parts.append(f"другорядні: {', '.join(matched_secondary)}")
    if matched_passive:
        parts.append(f"пасиви (вага {pq_weight:.1f}): {', '.join(matched_passive)}")
    if matched_unique:
        parts.append(f"унікальні механіки: {', '.join(matched_unique)}")
    if verified:
        parts.append("перевірено вручну (+bonus)")
    if tier:
        parts.append(f"якість: {tier} (вага {q_weight:.2f})")
    if passive_tags_unknown(cell_str(row.get("passive_tags"))):
        parts.append("passive_tags невідомі — знижена вага пасивів")

    explanation = "; ".join(parts) if parts else "слабкий збіг з профілем"

    return IdentityScoreResult(
        id_code=id_code,
        display_name=cell_str(row.get("display_name")),
        sinner=cell_str(row.get("sinner")),
        archetype=cell_str(row.get("archetype")),
        total_score=total,
        matched_core_tags=matched_core,
        matched_secondary_tags=matched_secondary,
        matched_passive_tags=matched_passive,
        matched_unique_mechanics=matched_unique,
        matched_attack_types=matched_attacks,
        matched_sins=matched_sins,
        quality_tier=tier,
        is_verified=verified,
        audit_priority=audit_pri,
        explanation=explanation,
        source_url=cell_str(row.get("source_url")),
    )


class QualityAwareRecommender:
    def __init__(
        self,
        identities: pd.DataFrame | None = None,
        quality: pd.DataFrame | None = None,
        passive_proposal_ids: set[str] | None = None,
    ) -> None:
        self.identities = identities if identities is not None else load_identity_dataset()
        self.quality = quality if quality is not None else load_quality_report()
        self._quality_by_id = self.quality.set_index("id_code", drop=False)
        self.passive_proposal_ids = (
            passive_proposal_ids
            if passive_proposal_ids is not None
            else load_passive_proposals()
        )

    def _quality_for(self, id_code: str) -> pd.Series | None:
        if id_code in self._quality_by_id.index:
            return self._quality_by_id.loc[id_code]
        return None

    def recommend_identities(
        self,
        build_profile_id: str,
        top_n: int = 10,
        sinner: str | None = None,
        require_verified: bool = False,
        allow_unverified: bool = True,
    ) -> list[dict[str, Any]]:
        profile = get_build_profile(build_profile_id)
        results: list[IdentityScoreResult] = []

        for _, row in self.identities.iterrows():
            verified = is_verified_row(row)
            if require_verified and not verified:
                continue
            if not allow_unverified and not verified:
                continue
            if sinner and cell_str(row.get("sinner")) != sinner:
                continue

            qrow = self._quality_for(cell_str(row.get("id_code")))
            scored = score_identity_for_profile(
                row, profile, qrow, self.passive_proposal_ids
            )
            if scored.total_score > 0 or matched_any(scored):
                results.append(scored)

        results.sort(key=lambda r: r.total_score, reverse=True)
        return [r.to_recommendation_dict(i + 1) for i, r in enumerate(results[:top_n])]

    def recommend_team(
        self,
        profile_id: str,
        team_size: int = 6,
        require_verified: bool = False,
        allow_unverified: bool = True,
        include_ego: bool = False,
        ego_top_n: int = 2,
    ) -> TeamRecommendation:
        return recommend_team(
            self,
            profile_id,
            team_size=team_size,
            require_verified=require_verified,
            allow_unverified=allow_unverified,
            include_ego=include_ego,
            ego_top_n=ego_top_n,
        )


def matched_any(scored: IdentityScoreResult) -> bool:
    return bool(
        scored.matched_core_tags
        or scored.matched_secondary_tags
        or scored.matched_passive_tags
        or scored.matched_unique_mechanics
    )


@dataclass
class TeamRecommendation:
    members: list[dict[str, Any]]
    total_score: float
    covered_core_tags: list[str]
    covered_secondary_tags: list[str]
    sin_coverage: list[str]
    attack_type_coverage: list[str]
    quality_risk_summary: str
    explanation: str
    ego_recommendations: list[dict[str, Any]] = field(default_factory=list)
    team_sin_generation: dict[str, Any] = field(default_factory=dict)
    ego_resource_coverage: str = ""
    ego_synergy_summary: str = ""
    ego_per_member: list[dict[str, Any]] = field(default_factory=list)

    def to_summary_dict(self, profile_id: str) -> dict[str, Any]:
        member_codes = ";".join(m["id_code"] for m in self.members)
        member_names = ";".join(m["display_name"] for m in self.members)
        return {
            "rank": 0,
            "id_code": f"team_{profile_id}",
            "display_name": f"Команда ({profile_id})",
            "sinner": member_names,
            "archetype": profile_id,
            "total_score": round(self.total_score, 4),
            "matched_core_tags": ";".join(self.covered_core_tags),
            "matched_secondary_tags": ";".join(self.covered_secondary_tags),
            "matched_passive_tags": "",
            "matched_unique_mechanics": "",
            "matched_attack_types": ";".join(self.attack_type_coverage),
            "matched_sins": ";".join(self.sin_coverage),
            "quality_tier": self.quality_risk_summary,
            "is_verified": "",
            "audit_priority": "",
            "explanation": self.explanation,
            "source_url": member_codes,
        }


def recommend_team(
    recommender: QualityAwareRecommender,
    profile_id: str,
    team_size: int = 6,
    require_verified: bool = False,
    allow_unverified: bool = True,
    include_ego: bool = False,
    ego_top_n: int = 2,
) -> TeamRecommendation:
    profile = get_build_profile(profile_id)
    ranked = recommender.recommend_identities(
        build_profile_id=profile_id,
        top_n=len(recommender.identities),
        require_verified=require_verified,
        allow_unverified=allow_unverified,
    )

    picked: list[dict[str, Any]] = []
    used_sinners: set[str] = set()

    for rec in ranked:
        s = cell_str(rec.get("sinner"))
        if s in used_sinners:
            continue
        used_sinners.add(s)
        rec = dict(rec)
        rec["rank"] = len(picked) + 1
        picked.append(rec)
        if len(picked) >= team_size:
            break

    if len(picked) < team_size:
        for rec in ranked:
            if rec in picked:
                continue
            rec = dict(rec)
            rec["rank"] = len(picked) + 1
            picked.append(rec)
            if len(picked) >= team_size:
                break

    core_cov: set[str] = set()
    sec_cov: set[str] = set()
    sin_cov: set[str] = set()
    atk_cov: set[str] = set()
    total = 0.0
    high_risk = 0
    verified_n = 0

    for m in picked:
        total += float(m.get("total_score") or 0)
        core_cov |= set(str(m.get("matched_core_tags") or "").split(";")) - {""}
        sec_cov |= set(str(m.get("matched_secondary_tags") or "").split(";")) - {""}
        sin_cov |= set(str(m.get("matched_sins") or "").split(";")) - {""}
        atk_cov |= set(str(m.get("matched_attack_types") or "").split(";")) - {""}
        tier = cell_str(m.get("quality_tier"))
        if "high_risk" in tier:
            high_risk += 1
        if str(m.get("is_verified")).lower() == "true":
            verified_n += 1

    risk_summary = f"verified={verified_n}/{len(picked)}; high_risk={high_risk}/{len(picked)}"
    explanation = (
        f"Команда з {len(picked)} ідентичностей для профілю {profile.display_name}; "
        f"покриття ядра: {', '.join(sorted(core_cov)) or '—'}; "
        f"гріхи: {', '.join(sorted(sin_cov)) or '—'}; {risk_summary}"
    )

    ego_recs: list[dict[str, Any]] = []
    team_sin_gen: dict[str, Any] = {}
    ego_res_cov = ""
    ego_syn = ""
    ego_per_member: list[dict[str, Any]] = []

    if include_ego:
        ego_df = load_ego_dataset()
        if not ego_df.empty:
            team_rows: list[pd.Series] = []
            for m in picked:
                idc = cell_str(m.get("id_code"))
                if idc in recommender.identities["id_code"].values:
                    team_rows.append(
                        recommender.identities[
                            recommender.identities["id_code"] == idc
                        ].iloc[0]
                    )
            if team_rows:
                ego_team: EgoTeamRecommendation = recommend_ego_for_team(
                    team_rows,
                    profile,
                    ego_df,
                    top_n_per_sinner=ego_top_n,
                )
                ego_recs = ego_team.ego_recommendations
                team_sin_gen = ego_team.team_sin_generation.to_dict()
                ego_res_cov = ego_team.ego_resource_coverage
                ego_syn = ego_team.ego_synergy_summary
                ego_per_member = ego_team.per_member
                explanation += f"; E.G.O: {ego_syn}"

    return TeamRecommendation(
        members=picked,
        total_score=total,
        covered_core_tags=sorted(core_cov),
        covered_secondary_tags=sorted(sec_cov),
        sin_coverage=sorted(sin_cov),
        attack_type_coverage=sorted(atk_cov),
        quality_risk_summary=risk_summary,
        explanation=explanation,
        ego_recommendations=ego_recs,
        team_sin_generation=team_sin_gen,
        ego_resource_coverage=ego_res_cov,
        ego_synergy_summary=ego_syn,
        ego_per_member=ego_per_member,
    )
