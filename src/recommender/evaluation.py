"""
Offline proxy evaluation for combinatorial build recommendations (MVP 0.7.4).

Not supervised ML evaluation — metrics for explainable recommenders without
labeled ground-truth team scores.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from src.recommender.build_profiles import BuildProfile, get_build_profile
from src.recommender.combinatorial_optimizer import OptimizedTeamResult, TeamMemberDetail
from src.recommender.ego_recommender import normalize_sin_name
from src.recommender.quality_aware_recommender import QUALITY_TIER_WEIGHTS, cell_str

# Weights for overall_proxy_score (must sum to 1.0 before penalties)
W_CORE = 0.20
W_SECONDARY = 0.12
W_UNIQUE = 0.12
W_SIN = 0.12
W_EGO = 0.08
W_DIVERSITY = 0.10
W_QUALITY = 0.12
W_EXPLAIN = 0.14
PENALTY_RISK = 0.10
PENALTY_PASSIVE = 0.05


def _clamp01(value: float) -> float:
    if value != value:  # NaN
        return 0.0
    return max(0.0, min(1.0, float(value)))


def _parse_tag_set(raw: str) -> set[str]:
    if not raw or str(raw).strip() in {"", "—", "nan"}:
        return set()
    return {t.strip().lower() for t in str(raw).split(";") if t.strip()}


def _tier_to_quality_weight(tier: str) -> float:
    t = cell_str(tier)
    if t in QUALITY_TIER_WEIGHTS:
        return QUALITY_TIER_WEIGHTS[t]
    if "verified" in t and "high_risk" not in t:
        return 0.9
    if "high_risk" in t:
        return 0.45
    if "medium_risk" in t:
        return 0.65
    return 0.7


def _parse_bool(val: Any) -> bool:
    return str(val).strip().lower() in {"true", "1", "yes"}


@dataclass
class TeamEvaluationInput:
    """Normalized team record for evaluation (from optimizer or CSV)."""

    profile_id: str
    team_rank: int
    team_score: float
    covered_core_tags: set[str] = field(default_factory=set)
    covered_secondary_tags: set[str] = field(default_factory=set)
    covered_unique_mechanics: set[str] = field(default_factory=set)
    sin_generation_summary: str = ""
    ego_recommendation_summary: str = ""
    quality_risk_summary: str = ""
    explanation_uk: str = ""
    passive_uncertainty_penalty: float = 0.0
    quality_risk_penalty: float = 0.0
    score_components: dict[str, float] = field(default_factory=dict)
    members: list[dict[str, Any]] = field(default_factory=list)
    include_ego: bool = True

    @property
    def team_size(self) -> int:
        return len(self.members) or 1


def team_input_from_optimized(result: OptimizedTeamResult, include_ego: bool = True) -> TeamEvaluationInput:
    members = [
        {
            "sinner": m.sinner,
            "quality_tier": m.quality_tier,
            "is_verified": m.is_verified,
            "audit_priority": m.audit_priority,
            "recommended_ego": m.recommended_ego,
            "notes": m.notes,
            "id_code": m.id_code,
        }
        for m in result.member_details
    ]
    return TeamEvaluationInput(
        profile_id=result.profile_id,
        team_rank=result.team_rank,
        team_score=result.team_score,
        covered_core_tags=_parse_tag_set(result.covered_core_tags),
        covered_secondary_tags=_parse_tag_set(result.covered_secondary_tags),
        covered_unique_mechanics=_parse_tag_set(result.covered_unique_mechanics),
        sin_generation_summary=result.sin_generation_summary,
        ego_recommendation_summary=result.ego_recommendation_summary,
        quality_risk_summary=result.quality_risk_summary,
        explanation_uk=result.explanation_uk,
        passive_uncertainty_penalty=result.passive_uncertainty_penalty,
        quality_risk_penalty=result.quality_risk_penalty,
        score_components=dict(result.score_components),
        members=members,
        include_ego=include_ego,
    )


def team_input_from_csv_row(
    summary_row: pd.Series,
    detail_rows: pd.DataFrame,
    include_ego: bool = True,
) -> TeamEvaluationInput:
    members: list[dict[str, Any]] = []
    for _, dr in detail_rows.iterrows():
        members.append(
            {
                "sinner": cell_str(dr.get("sinner")),
                "quality_tier": cell_str(dr.get("quality_tier")),
                "is_verified": _parse_bool(dr.get("is_verified")),
                "audit_priority": cell_str(dr.get("audit_priority")),
                "recommended_ego": cell_str(dr.get("recommended_ego")),
                "notes": cell_str(dr.get("notes")),
                "id_code": cell_str(dr.get("id_code")),
            }
        )
    return TeamEvaluationInput(
        profile_id=cell_str(summary_row.get("profile_id")),
        team_rank=int(summary_row.get("team_rank") or 1),
        team_score=float(summary_row.get("team_score") or 0),
        covered_core_tags=_parse_tag_set(cell_str(summary_row.get("covered_core_tags"))),
        covered_secondary_tags=_parse_tag_set(cell_str(summary_row.get("covered_secondary_tags"))),
        covered_unique_mechanics=_parse_tag_set(cell_str(summary_row.get("covered_unique_mechanics"))),
        sin_generation_summary=cell_str(summary_row.get("sin_generation_summary")),
        ego_recommendation_summary=cell_str(summary_row.get("ego_recommendation_summary")),
        quality_risk_summary=cell_str(summary_row.get("quality_risk_summary")),
        explanation_uk=cell_str(summary_row.get("explanation_uk")),
        passive_uncertainty_penalty=float(summary_row.get("passive_uncertainty_penalty") or 0),
        quality_risk_penalty=float(summary_row.get("quality_risk_penalty") or 0),
        score_components={
            "identity_score_sum": float(summary_row.get("identity_score_sum") or 0),
            "core_tag_coverage_bonus": float(summary_row.get("core_tag_coverage_bonus") or 0),
            "secondary_tag_coverage_bonus": float(summary_row.get("secondary_tag_coverage_bonus") or 0),
            "unique_mechanic_bonus": float(summary_row.get("unique_mechanic_bonus") or 0),
            "sin_resource_coverage_bonus": float(summary_row.get("sin_resource_coverage_bonus") or 0),
            "ego_compatibility_bonus": float(summary_row.get("ego_compatibility_bonus") or 0),
            "sinner_diversity_bonus": float(summary_row.get("sinner_diversity_bonus") or 0),
            "quality_risk_penalty": float(summary_row.get("quality_risk_penalty") or 0),
            "passive_uncertainty_penalty": float(summary_row.get("passive_uncertainty_penalty") or 0),
        },
        members=members,
        include_ego=include_ego,
    )


def compute_core_tag_coverage(team_result: TeamEvaluationInput, profile: BuildProfile) -> float:
    wanted = {t.lower() for t in profile.core_tags}
    if not wanted:
        return 1.0
    return _clamp01(len(team_result.covered_core_tags & wanted) / len(wanted))


def compute_secondary_tag_coverage(team_result: TeamEvaluationInput, profile: BuildProfile) -> float:
    wanted = {t.lower() for t in profile.secondary_tags}
    if not wanted:
        return 1.0
    return _clamp01(len(team_result.covered_secondary_tags & wanted) / len(wanted))


def compute_unique_mechanic_coverage(team_result: TeamEvaluationInput, profile: BuildProfile) -> float:
    wanted = {t.lower() for t in profile.unique_mechanics}
    if not wanted:
        # No unique mechanics defined — use secondary overlap as weak signal or full credit
        return 1.0 if team_result.covered_unique_mechanics else 0.5
    return _clamp01(len(team_result.covered_unique_mechanics & wanted) / len(wanted))


def _parse_useful_sins_covered(summary: str) -> set[str]:
    if "useful_covered=" not in summary:
        return set()
    part = summary.split("useful_covered=", 1)[1]
    part = part.split(";", 1)[0].strip()
    if part in {"", "—"}:
        return set()
    return {normalize_sin_name(s) for s in part.split(",") if s.strip()}


def compute_sin_coverage(team_result: TeamEvaluationInput, profile: BuildProfile) -> float:
    useful = {normalize_sin_name(s) for s in profile.useful_sins}
    useful = {s for s in useful if s}
    if not useful:
        return 1.0
    covered = _parse_useful_sins_covered(team_result.sin_generation_summary)
    if not covered and team_result.covered_core_tags:
        return 0.0
    return _clamp01(len(covered & useful) / len(useful))


def compute_ego_coverage(team_result: TeamEvaluationInput) -> float:
    if not team_result.include_ego:
        return 0.0
    if not team_result.members:
        summary = team_result.ego_recommendation_summary
        if not summary:
            return 0.0
        parts = [p.strip() for p in summary.split(";") if p.strip()]
        with_ego = sum(1 for p in parts if ":" in p and not p.endswith(":—") and ":—" not in p)
        return _clamp01(with_ego / max(len(parts), 1))

    with_ego = sum(
        1
        for m in team_result.members
        if cell_str(m.get("recommended_ego")) and cell_str(m.get("recommended_ego")) != "—"
    )
    return _clamp01(with_ego / team_result.team_size)


def compute_team_diversity(team_result: TeamEvaluationInput) -> float:
    sinners = {cell_str(m.get("sinner")) for m in team_result.members if cell_str(m.get("sinner"))}
    if not sinners:
        return 0.0
    return _clamp01(len(sinners) / team_result.team_size)


def compute_average_identity_quality(team_result: TeamEvaluationInput) -> float:
    if not team_result.members:
        return 0.5
    weights = [_tier_to_quality_weight(m.get("quality_tier", "")) for m in team_result.members]
    return _clamp01(sum(weights) / len(weights))


def _parse_risk_summary(summary: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for key in ("verified", "high_risk_tier", "high_audit", "high_issues_sum"):
        m = re.search(rf"{key}=([\d/]+|\d+)", summary)
        if m:
            val = m.group(1)
            if "/" in val:
                a, _, b = val.partition("/")
                try:
                    out[key] = int(a)
                    out[f"{key}_den"] = int(b)
                except ValueError:
                    pass
            else:
                try:
                    out[key] = int(val)
                except ValueError:
                    pass
    return out


def compute_quality_risk_score(team_result: TeamEvaluationInput) -> float:
    """Higher = more risk (0–1)."""
    risk = 0.0
    n = max(team_result.team_size, 1)

    parsed = _parse_risk_summary(team_result.quality_risk_summary)
    verified_n = parsed.get("verified", 0)
    verified_den = parsed.get("verified_den", n)
    if verified_den > 0:
        risk += (1.0 - verified_n / verified_den) * 0.25

    high_risk = parsed.get("high_risk_tier", 0)
    risk += min(1.0, high_risk / n) * 0.35

    high_audit = parsed.get("high_audit", 0)
    risk += min(1.0, high_audit / n) * 0.2

    high_issues = parsed.get("high_issues_sum", 0)
    risk += min(1.0, high_issues / max(n * 2, 1)) * 0.15

    for m in team_result.members:
        tier = cell_str(m.get("quality_tier"))
        if "high_risk" in tier:
            risk += 0.12
        elif "medium_risk" in tier:
            risk += 0.06
        audit = cell_str(m.get("audit_priority")).lower()
        if audit in {"high", "critical"}:
            risk += 0.08
        notes = cell_str(m.get("notes")).lower()
        if "passive_tags невідомі" in notes or "unknown" in notes:
            risk += 0.04

    penalty_norm = min(1.0, team_result.quality_risk_penalty / max(n * 0.5, 0.5))
    risk = max(risk, penalty_norm * 0.3)

    return _clamp01(risk / 1.5)


def compute_passive_uncertainty_score(team_result: TeamEvaluationInput) -> float:
    """Higher = worse passive uncertainty (0–1)."""
    n = max(team_result.team_size, 1)
    base = min(1.0, team_result.passive_uncertainty_penalty / max(n * 0.4, 0.4))
    for m in team_result.members:
        notes = cell_str(m.get("notes")).lower()
        if "passive proposal" in notes or "passive_tags" in notes:
            base += 0.08
        if "невідом" in notes:
            base += 0.05
    return _clamp01(base)


def compute_explainability_score(team_result: TeamEvaluationInput) -> float:
    checks = 0.0
    total = 4.0
    if team_result.covered_core_tags or team_result.covered_secondary_tags:
        checks += 1.0
    if team_result.score_components:
        checks += 1.0
    if team_result.quality_risk_summary:
        checks += 1.0
    if team_result.explanation_uk and len(team_result.explanation_uk) >= 40:
        checks += 1.0
    if team_result.include_ego:
        total += 1.0
        if team_result.ego_recommendation_summary:
            checks += 1.0
    return _clamp01(checks / total)


def compute_overall_proxy_score(metrics: dict[str, float]) -> float:
    positive = (
        W_CORE * metrics.get("core_tag_coverage", 0)
        + W_SECONDARY * metrics.get("secondary_tag_coverage", 0)
        + W_UNIQUE * metrics.get("unique_mechanic_coverage", 0)
        + W_SIN * metrics.get("sin_coverage", 0)
        + W_EGO * metrics.get("ego_coverage", 0)
        + W_DIVERSITY * metrics.get("team_diversity", 0)
        + W_QUALITY * metrics.get("average_identity_quality", 0)
        + W_EXPLAIN * metrics.get("explainability_score", 0)
    )
    negative = (
        PENALTY_RISK * metrics.get("quality_risk_score", 0)
        + PENALTY_PASSIVE * metrics.get("passive_uncertainty_score", 0)
    )
    raw = 100.0 * (positive - negative)
    return max(0.0, min(100.0, raw))


def _strengths_weaknesses(metrics: dict[str, float], profile: BuildProfile) -> tuple[str, str]:
    strengths: list[str] = []
    weaknesses: list[str] = []

    if metrics["core_tag_coverage"] >= 0.9:
        strengths.append("повне покриття core-тегів")
    elif metrics["core_tag_coverage"] < 0.5:
        weaknesses.append("слабке покриття core-тегів профілю")

    if metrics["secondary_tag_coverage"] >= 0.6:
        strengths.append("добре покриття другорядних тегів")
    elif metrics["secondary_tag_coverage"] < 0.3:
        weaknesses.append("мало другорядних синергій")

    if metrics["unique_mechanic_coverage"] >= 0.5:
        strengths.append("унікальні механіки профілю присутні")
    elif profile.unique_mechanics and metrics["unique_mechanic_coverage"] < 0.25:
        weaknesses.append("мало релевантних unique mechanics")

    if metrics["sin_coverage"] >= 0.75:
        strengths.append("корисні гріхи покриті (proxy)")
    elif metrics["sin_coverage"] < 0.5:
        weaknesses.append("недостатнє покриття useful_sins")

    if metrics["ego_coverage"] >= 0.4:
        strengths.append("є рекомендовані E.G.O (POC)")
    elif metrics.get("include_ego", True) and metrics["ego_coverage"] < 0.2:
        weaknesses.append("мало E.G.O у POC-датасеті")

    if metrics["team_diversity"] >= 0.95:
        strengths.append("різноманітність Sinners")
    elif metrics["team_diversity"] < 0.8:
        weaknesses.append("дублікати або неповна команда")

    if metrics["average_identity_quality"] >= 0.85:
        strengths.append("висока якість identity-даних")
    elif metrics["average_identity_quality"] < 0.65:
        weaknesses.append("багато unverified / medium-risk identity")

    if metrics["quality_risk_score"] >= 0.5:
        weaknesses.append("підвищений quality risk")
    elif metrics["quality_risk_score"] <= 0.2:
        strengths.append("низький quality risk")

    if metrics["passive_uncertainty_score"] >= 0.5:
        weaknesses.append("невизначені passive_tags / proposals")
    elif metrics["passive_uncertainty_score"] <= 0.25:
        strengths.append("пасиви відносно надійні")

    if metrics["explainability_score"] >= 0.8:
        strengths.append("добра пояснюваність виходу")

    return "; ".join(strengths) if strengths else "—", "; ".join(weaknesses) if weaknesses else "—"


@dataclass
class TeamEvaluationMetrics:
    profile_id: str
    team_rank: int
    team_score: float
    core_tag_coverage: float
    secondary_tag_coverage: float
    unique_mechanic_coverage: float
    sin_coverage: float
    ego_coverage: float
    team_diversity: float
    average_identity_quality: float
    quality_risk_score: float
    passive_uncertainty_score: float
    explainability_score: float
    overall_proxy_score: float
    strengths: str
    weaknesses: str
    notes: str

    def to_detail_row(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "team_rank": self.team_rank,
            "team_score": round(self.team_score, 4),
            "overall_proxy_score": round(self.overall_proxy_score, 2),
            "core_tag_coverage": round(self.core_tag_coverage, 4),
            "secondary_tag_coverage": round(self.secondary_tag_coverage, 4),
            "unique_mechanic_coverage": round(self.unique_mechanic_coverage, 4),
            "sin_coverage": round(self.sin_coverage, 4),
            "ego_coverage": round(self.ego_coverage, 4),
            "team_diversity": round(self.team_diversity, 4),
            "average_identity_quality": round(self.average_identity_quality, 4),
            "quality_risk_score": round(self.quality_risk_score, 4),
            "passive_uncertainty_score": round(self.passive_uncertainty_score, 4),
            "explainability_score": round(self.explainability_score, 4),
            "strengths": self.strengths,
            "weaknesses": self.weaknesses,
            "notes": self.notes,
        }


def evaluate_team_recommendation(
    team_result: TeamEvaluationInput | OptimizedTeamResult,
    profile: BuildProfile | str,
) -> TeamEvaluationMetrics:
    if isinstance(profile, str):
        profile = get_build_profile(profile)
    if isinstance(team_result, OptimizedTeamResult):
        inp = team_input_from_optimized(team_result)
    else:
        inp = team_result

    metrics = {
        "core_tag_coverage": compute_core_tag_coverage(inp, profile),
        "secondary_tag_coverage": compute_secondary_tag_coverage(inp, profile),
        "unique_mechanic_coverage": compute_unique_mechanic_coverage(inp, profile),
        "sin_coverage": compute_sin_coverage(inp, profile),
        "ego_coverage": compute_ego_coverage(inp),
        "team_diversity": compute_team_diversity(inp),
        "average_identity_quality": compute_average_identity_quality(inp),
        "quality_risk_score": compute_quality_risk_score(inp),
        "passive_uncertainty_score": compute_passive_uncertainty_score(inp),
        "explainability_score": compute_explainability_score(inp),
        "include_ego": inp.include_ego,
    }
    overall = compute_overall_proxy_score(metrics)
    strengths, weaknesses = _strengths_weaknesses(metrics, profile)

    notes = (
        f"proxy evaluation без ground truth; optimizer team_score={inp.team_score:.2f}; "
        f"overall_proxy={overall:.1f}/100"
    )

    return TeamEvaluationMetrics(
        profile_id=inp.profile_id,
        team_rank=inp.team_rank,
        team_score=inp.team_score,
        core_tag_coverage=metrics["core_tag_coverage"],
        secondary_tag_coverage=metrics["secondary_tag_coverage"],
        unique_mechanic_coverage=metrics["unique_mechanic_coverage"],
        sin_coverage=metrics["sin_coverage"],
        ego_coverage=metrics["ego_coverage"],
        team_diversity=metrics["team_diversity"],
        average_identity_quality=metrics["average_identity_quality"],
        quality_risk_score=metrics["quality_risk_score"],
        passive_uncertainty_score=metrics["passive_uncertainty_score"],
        explainability_score=metrics["explainability_score"],
        overall_proxy_score=overall,
        strengths=strengths,
        weaknesses=weaknesses,
        notes=notes,
    )


@dataclass
class ProfileEvaluationSummary:
    profile_id: str
    profile_name: str
    evaluated_teams: int
    best_team_score: float
    best_overall_proxy_score: float
    avg_overall_proxy_score: float
    avg_core_tag_coverage: float
    avg_secondary_tag_coverage: float
    avg_unique_mechanic_coverage: float
    avg_sin_coverage: float
    avg_ego_coverage: float
    avg_team_diversity: float
    avg_identity_quality: float
    avg_quality_risk_score: float
    avg_passive_uncertainty_score: float
    avg_explainability_score: float
    main_strengths: str
    main_weaknesses: str
    evaluation_notes: str

    def to_summary_row(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "profile_name": self.profile_name,
            "evaluated_teams": self.evaluated_teams,
            "best_team_score": round(self.best_team_score, 4),
            "best_overall_proxy_score": round(self.best_overall_proxy_score, 2),
            "avg_overall_proxy_score": round(self.avg_overall_proxy_score, 2),
            "avg_core_tag_coverage": round(self.avg_core_tag_coverage, 4),
            "avg_secondary_tag_coverage": round(self.avg_secondary_tag_coverage, 4),
            "avg_unique_mechanic_coverage": round(self.avg_unique_mechanic_coverage, 4),
            "avg_sin_coverage": round(self.avg_sin_coverage, 4),
            "avg_ego_coverage": round(self.avg_ego_coverage, 4),
            "avg_team_diversity": round(self.avg_team_diversity, 4),
            "avg_identity_quality": round(self.avg_identity_quality, 4),
            "avg_quality_risk_score": round(self.avg_quality_risk_score, 4),
            "avg_passive_uncertainty_score": round(self.avg_passive_uncertainty_score, 4),
            "avg_explainability_score": round(self.avg_explainability_score, 4),
            "main_strengths": self.main_strengths,
            "main_weaknesses": self.main_weaknesses,
            "evaluation_notes": self.evaluation_notes,
        }


def evaluate_profile_results(
    profile_id: str,
    team_results: list[TeamEvaluationInput | OptimizedTeamResult],
) -> tuple[ProfileEvaluationSummary, list[TeamEvaluationMetrics]]:
    profile = get_build_profile(profile_id)
    team_metrics = [evaluate_team_recommendation(t, profile) for t in team_results]
    if not team_metrics:
        return ProfileEvaluationSummary(
            profile_id=profile_id,
            profile_name=profile.display_name,
            evaluated_teams=0,
            best_team_score=0.0,
            best_overall_proxy_score=0.0,
            avg_overall_proxy_score=0.0,
            avg_core_tag_coverage=0.0,
            avg_secondary_tag_coverage=0.0,
            avg_unique_mechanic_coverage=0.0,
            avg_sin_coverage=0.0,
            avg_ego_coverage=0.0,
            avg_team_diversity=0.0,
            avg_identity_quality=0.0,
            avg_quality_risk_score=0.0,
            avg_passive_uncertainty_score=0.0,
            avg_explainability_score=0.0,
            main_strengths="—",
            main_weaknesses="—",
            evaluation_notes="немає команд для оцінки",
        ), []

    def _avg(attr: str) -> float:
        return sum(getattr(m, attr) for m in team_metrics) / len(team_metrics)

    best_proxy = max(team_metrics, key=lambda m: m.overall_proxy_score)
    best_team = max(team_metrics, key=lambda m: m.team_score)

    all_strengths: list[str] = []
    all_weaknesses: list[str] = []
    for m in team_metrics:
        if m.strengths != "—":
            all_strengths.extend(s.strip() for s in m.strengths.split(";") if s.strip())
        if m.weaknesses != "—":
            all_weaknesses.extend(s.strip() for s in m.weaknesses.split(";") if s.strip())

    from collections import Counter

    top_strengths = [s for s, _ in Counter(all_strengths).most_common(3)]
    top_weaknesses = [w for w, _ in Counter(all_weaknesses).most_common(3)]

    summary = ProfileEvaluationSummary(
        profile_id=profile_id,
        profile_name=profile.display_name,
        evaluated_teams=len(team_metrics),
        best_team_score=best_team.team_score,
        best_overall_proxy_score=best_proxy.overall_proxy_score,
        avg_overall_proxy_score=_avg("overall_proxy_score"),
        avg_core_tag_coverage=_avg("core_tag_coverage"),
        avg_secondary_tag_coverage=_avg("secondary_tag_coverage"),
        avg_unique_mechanic_coverage=_avg("unique_mechanic_coverage"),
        avg_sin_coverage=_avg("sin_coverage"),
        avg_ego_coverage=_avg("ego_coverage"),
        avg_team_diversity=_avg("team_diversity"),
        avg_identity_quality=_avg("average_identity_quality"),
        avg_quality_risk_score=_avg("quality_risk_score"),
        avg_passive_uncertainty_score=_avg("passive_uncertainty_score"),
        avg_explainability_score=_avg("explainability_score"),
        main_strengths="; ".join(top_strengths) if top_strengths else "—",
        main_weaknesses="; ".join(top_weaknesses) if top_weaknesses else "—",
        evaluation_notes=(
            f"оцінено {len(team_metrics)} команд(и); найкращий proxy score={best_proxy.overall_proxy_score:.1f} "
            f"(team_rank={best_proxy.team_rank}); без labeled ground truth"
        ),
    )
    return summary, team_metrics


def load_teams_from_optimization_csv(
    summary_path: Path,
    details_path: Path,
    profile_filter: str | None = None,
    include_ego: bool = True,
) -> dict[str, list[TeamEvaluationInput]]:
    summary_df = pd.read_csv(summary_path, dtype=str).fillna("")
    details_df = pd.read_csv(details_path, dtype=str).fillna("")

    if profile_filter:
        summary_df = summary_df[summary_df["profile_id"] == profile_filter]

    by_profile: dict[str, list[TeamEvaluationInput]] = {}
    for _, srow in summary_df.iterrows():
        pid = cell_str(srow.get("profile_id"))
        trank = int(srow.get("team_rank") or 1)
        mask = (details_df["profile_id"] == pid) & (
            details_df["team_rank"].astype(str) == str(trank)
        )
        drows = details_df[mask]
        inp = team_input_from_csv_row(srow, drows, include_ego=include_ego)
        by_profile.setdefault(pid, []).append(inp)
    return by_profile
