"""
Combinatorial build optimizer (MVP 0.7.3).

Heuristic team selection over a candidate pool using beam search and
team-level nonlinear synergy scoring. Suitable for domains where element
combinations interact nonlinearly and no ground-truth numeric target exists.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from src.recommender.playability_filter import (
    load_playability_audit,
    get_event_only_ids,
    validate_playability_coverage,
)
from src.recommender.build_profiles import (
    LOVE_HATE_TAG_BLOCKLIST,
    BuildProfile,
    get_build_profile,
)
from src.recommender.ego_recommender import (
    SIN_KEYS,
    load_ego_dataset,
    normalize_sin_name,
    recommend_ego_for_identity,
    score_ego_for_profile,
    estimate_team_sin_generation,
)
from src.recommender.quality_aware_recommender import (
    QualityAwareRecommender,
    UNKNOWN_MARKERS,
    cell_str,
    collect_identity_tags,
    is_verified_row,
    matched_any,
    parse_semicolon_tags,
    passive_tags_unknown,
    score_identity_for_profile,
)

# Team-level bonus / penalty weights
W_CORE_COVERAGE = 4.0
W_SECONDARY_COVERAGE = 2.0
W_UNIQUE_MECHANIC = 2.5
W_SIN_COVERAGE = 1.5
W_EGO_COMPAT = 1.2
W_SINNER_DIVERSITY = 0.5
W_QUALITY_RISK = 1.0
W_PASSIVE_UNCERTAINTY = 0.8

DEFAULT_BEAM_WIDTH = 25


@dataclass
class TeamMemberDetail:
    id_code: str
    display_name: str
    sinner: str
    archetype: str
    individual_score: float
    quality_tier: str
    is_verified: bool
    audit_priority: str
    matched_core_tags: list[str]
    matched_secondary_tags: list[str]
    matched_unique_mechanics: list[str]
    recommended_ego: str = ""
    ego_score: float = 0.0
    ego_cost: str = ""
    notes: str = ""


@dataclass
class OptimizedTeamResult:
    team_rank: int
    profile_id: str
    profile_name: str
    team_score: float
    identity_score_sum: float
    core_tag_coverage_bonus: float
    secondary_tag_coverage_bonus: float
    unique_mechanic_bonus: float
    sin_resource_coverage_bonus: float
    ego_compatibility_bonus: float
    sinner_diversity_bonus: float
    quality_risk_penalty: float
    passive_uncertainty_penalty: float
    team_members: str
    covered_core_tags: str
    covered_secondary_tags: str
    covered_unique_mechanics: str
    sin_generation_summary: str
    ego_recommendation_summary: str
    quality_risk_summary: str
    explanation_uk: str
    member_details: list[TeamMemberDetail] = field(default_factory=list)
    score_components: dict[str, float] = field(default_factory=dict)

    def to_summary_row(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "profile_name": self.profile_name,
            "team_rank": self.team_rank,
            "team_score": round(self.team_score, 4),
            "team_members": self.team_members,
            "identity_score_sum": round(self.identity_score_sum, 4),
            "core_tag_coverage_bonus": round(self.core_tag_coverage_bonus, 4),
            "secondary_tag_coverage_bonus": round(self.secondary_tag_coverage_bonus, 4),
            "unique_mechanic_bonus": round(self.unique_mechanic_bonus, 4),
            "sin_resource_coverage_bonus": round(self.sin_resource_coverage_bonus, 4),
            "ego_compatibility_bonus": round(self.ego_compatibility_bonus, 4),
            "sinner_diversity_bonus": round(self.sinner_diversity_bonus, 4),
            "quality_risk_penalty": round(self.quality_risk_penalty, 4),
            "passive_uncertainty_penalty": round(self.passive_uncertainty_penalty, 4),
            "covered_core_tags": self.covered_core_tags,
            "covered_secondary_tags": self.covered_secondary_tags,
            "covered_unique_mechanics": self.covered_unique_mechanics,
            "sin_generation_summary": self.sin_generation_summary,
            "ego_recommendation_summary": self.ego_recommendation_summary,
            "quality_risk_summary": self.quality_risk_summary,
            "explanation_uk": self.explanation_uk,
        }


def compute_team_tag_coverage(
    team_rows: list[pd.Series],
    profile: BuildProfile,
) -> tuple[set[str], set[str]]:
    """Union of core and secondary profile tags covered by the team."""
    tag_pool: set[str] = set()
    for row in team_rows:
        tag_pool |= collect_identity_tags(row, profile)
        tag_pool |= parse_semicolon_tags(cell_str(row.get("passive_tags")))
        if profile.profile_id == "charge":
            tag_pool -= LOVE_HATE_TAG_BLOCKLIST

    core_cov = {t.lower() for t in profile.core_tags if t.lower() in tag_pool}
    sec_cov = {t.lower() for t in profile.secondary_tags if t.lower() in tag_pool}
    return core_cov, sec_cov


def compute_team_unique_mechanics(
    team_rows: list[pd.Series],
    profile: BuildProfile,
) -> set[str]:
    wanted = {t.lower() for t in profile.unique_mechanics}
    if not wanted:
        return set()
    found: set[str] = set()
    for row in team_rows:
        tags = collect_identity_tags(row, profile) | parse_semicolon_tags(
            cell_str(row.get("passive_tags"))
        )
        if profile.profile_id == "charge":
            tags -= LOVE_HATE_TAG_BLOCKLIST
        found |= wanted & tags
    return found


def compute_team_sin_coverage(
    team_rows: list[pd.Series],
    profile: BuildProfile,
) -> tuple[dict[str, int], list[str], float]:
    """Proxy sin counts and coverage of profile useful_sins."""
    team_sin = estimate_team_sin_generation(team_rows)
    counts = team_sin.sin_generation_counts
    useful = {normalize_sin_name(s) for s in profile.useful_sins}
    useful = {s for s in useful if s in SIN_KEYS}
    if not useful:
        return counts, [], 0.0
    covered_useful = [s for s in useful if counts.get(s, 0) > 0]
    bonus = len(covered_useful) / len(useful) * W_SIN_COVERAGE * len(useful)
    return counts, sorted(covered_useful), bonus


def compute_team_quality_risk(
    team_rows: list[pd.Series],
    recommender: QualityAwareRecommender,
) -> tuple[float, str]:
    high_risk = 0
    high_audit = 0
    high_issues_sum = 0
    verified_n = 0
    for row in team_rows:
        id_code = cell_str(row.get("id_code"))
        qrow = recommender._quality_for(id_code)
        tier = cell_str(qrow.get("quality_tier")) if qrow is not None else ""
        if "high_risk" in tier:
            high_risk += 1
        audit = cell_str(qrow.get("audit_priority")) if qrow is not None else ""
        if audit.lower() in {"high", "critical"}:
            high_audit += 1
        if qrow is not None:
            try:
                high_issues_sum += int(qrow.get("high_issues") or 0)
            except ValueError:
                pass
        if is_verified_row(row):
            verified_n += 1

    penalty = (
        high_risk * 0.35
        + high_audit * 0.25
        + high_issues_sum * 0.08
    ) * W_QUALITY_RISK
    summary = (
        f"verified={verified_n}/{len(team_rows)}; "
        f"high_risk_tier={high_risk}; high_audit={high_audit}; "
        f"high_issues_sum={high_issues_sum}"
    )
    return penalty, summary


def compute_passive_uncertainty_penalty(
    team_rows: list[pd.Series],
    passive_proposal_ids: set[str],
) -> float:
    penalty = 0.0
    for row in team_rows:
        if passive_tags_unknown(cell_str(row.get("passive_tags"))):
            penalty += 0.4
        id_code = cell_str(row.get("id_code"))
        if id_code in passive_proposal_ids:
            penalty += 0.25
    return penalty * W_PASSIVE_UNCERTAINTY


def _ego_bonus_for_team(
    team_rows: list[pd.Series],
    profile: BuildProfile,
    ego_df: pd.DataFrame,
) -> tuple[float, str, list[dict[str, Any]]]:
    if ego_df.empty:
        return 0.0, "E.G.O датасет порожній", []

    team_sin = estimate_team_sin_generation(team_rows)
    total_ego = 0.0
    summaries: list[str] = []
    per_member_ego: list[dict[str, Any]] = []

    for row in team_rows:
        recs = recommend_ego_for_identity(
            row, profile, ego_df, top_n=1, team_sin=team_sin
        )
        if recs:
            best = recs[0]
            total_ego += float(best.get("total_score") or 0)
            summaries.append(
                f"{cell_str(row.get('sinner'))}:{best.get('ego_name', '')}"
            )
            per_member_ego.append(best)
        else:
            summaries.append(f"{cell_str(row.get('sinner'))}:—")

    bonus = total_ego * W_EGO_COMPAT / max(len(team_rows), 1)
    summary = "; ".join(summaries) if summaries else "немає E.G.O для команди"
    return bonus, summary, per_member_ego


def score_team_combination(
    team_rows: list[pd.Series],
    profile: BuildProfile,
    recommender: QualityAwareRecommender,
    include_ego: bool = True,
    ego_df: pd.DataFrame | None = None,
    identity_scores: list[float] | None = None,
) -> tuple[float, dict[str, float], dict[str, Any]]:
    """
    Score a team with nonlinear synergy components.
    Returns (team_score, score_components, metadata).
    """
    if not team_rows:
        return 0.0, {}, {}

    if identity_scores is None:
        identity_scores = []
        for row in team_rows:
            qrow = recommender._quality_for(cell_str(row.get("id_code")))
            scored = score_identity_for_profile(
                row, profile, qrow, recommender.passive_proposal_ids
            )
            identity_scores.append(scored.total_score)

    identity_score_sum = sum(identity_scores)

    core_cov, sec_cov = compute_team_tag_coverage(team_rows, profile)
    unique_cov = compute_team_unique_mechanics(team_rows, profile)

    n_core = len(profile.core_tags) or 1
    n_sec = len(profile.secondary_tags) or 1
    n_unique = len(profile.unique_mechanics) or 1

    core_bonus = (len(core_cov) / n_core) * W_CORE_COVERAGE * len(profile.core_tags)
    sec_bonus = (len(sec_cov) / n_sec) * W_SECONDARY_COVERAGE * min(len(profile.secondary_tags), 6)
    unique_bonus = (len(unique_cov) / n_unique) * W_UNIQUE_MECHANIC * len(profile.unique_mechanics)

    _, covered_useful, sin_bonus = compute_team_sin_coverage(team_rows, profile)
    team_sin = estimate_team_sin_generation(team_rows)

    ego_bonus = 0.0
    ego_summary = "E.G.O не враховано"
    ego_per_member: list[dict[str, Any]] = []
    if include_ego:
        if ego_df is None:
            ego_df = load_ego_dataset()
        ego_bonus, ego_summary, ego_per_member = _ego_bonus_for_team(
            team_rows, profile, ego_df
        )

    sinners = {cell_str(r.get("sinner")) for r in team_rows}
    diversity_bonus = len(sinners) * W_SINNER_DIVERSITY

    quality_penalty, quality_summary = compute_team_quality_risk(team_rows, recommender)
    passive_penalty = compute_passive_uncertainty_penalty(
        team_rows, recommender.passive_proposal_ids
    )

    team_score = (
        identity_score_sum
        + core_bonus
        + sec_bonus
        + unique_bonus
        + sin_bonus
        + ego_bonus
        + diversity_bonus
        - quality_penalty
        - passive_penalty
    )

    components = {
        "identity_score_sum": identity_score_sum,
        "core_tag_coverage_bonus": core_bonus,
        "secondary_tag_coverage_bonus": sec_bonus,
        "unique_mechanic_bonus": unique_bonus,
        "sin_resource_coverage_bonus": sin_bonus,
        "ego_compatibility_bonus": ego_bonus,
        "sinner_diversity_bonus": diversity_bonus,
        "quality_risk_penalty": quality_penalty,
        "passive_uncertainty_penalty": passive_penalty,
    }

    sin_counts_active = {k: v for k, v in team_sin.sin_generation_counts.items() if v}
    metadata = {
        "core_cov": core_cov,
        "sec_cov": sec_cov,
        "unique_cov": unique_cov,
        "covered_useful_sins": covered_useful,
        "sin_counts": sin_counts_active,
        "quality_summary": quality_summary,
        "ego_summary": ego_summary,
        "ego_per_member": ego_per_member,
        "identity_scores": identity_scores,
    }
    return team_score, components, metadata


def explain_team_score(
    team_rows: list[pd.Series],
    profile: BuildProfile,
    score_components: dict[str, float],
    metadata: dict[str, Any],
    team_score: float,
    include_ego: bool,
) -> str:
    """Ukrainian explanation for why this team was selected."""
    parts: list[str] = []
    parts.append(
        f"Команда для профілю «{profile.display_name}» з {len(team_rows)} ідентичностей; "
        f"загальний score={team_score:.2f}."
    )

    core = metadata.get("core_cov", set())
    if core:
        parts.append(f"Покрито ядро: {', '.join(sorted(core))}.")
    else:
        parts.append("Ядро профілю покрито частково або слабко.")

    sec = metadata.get("sec_cov", set())
    if sec:
        parts.append(f"Другорядні теги: {', '.join(sorted(sec))}.")

    unique = metadata.get("unique_cov", set())
    if unique:
        parts.append(f"Унікальні механіки: {', '.join(sorted(unique))}.")

    useful_sins = metadata.get("covered_useful_sins", [])
    sin_counts = metadata.get("sin_counts", {})
    if useful_sins:
        parts.append(
            f"Проксі гріхів команди: {', '.join(useful_sins)} "
            f"(лічильники skill sin: {sin_counts})."
        )
    else:
        parts.append("Корисні гріхи профілю покриті слабко (проксі за skill slots).")

    if include_ego:
        ego_sum = metadata.get("ego_summary", "")
        if ego_sum and "порожній" not in ego_sum:
            parts.append(f"E.G.O: {ego_sum}.")
            ego_recs = metadata.get("ego_per_member", [])
            feasible = [e for e in ego_recs if float(e.get("resource_match_score") or 0) >= 0.5]
            if feasible:
                parts.append(
                    f"Ресурси E.G.O здаються виконуваними (proxy) для {len(feasible)} учасників."
                )
            elif ego_recs:
                parts.append("Ресурси E.G.O частково невідомі або бракує гріхів команди.")
        else:
            parts.append("E.G.O для цієї команди недоступні в POC-датасеті.")

    risk = metadata.get("quality_summary", "")
    if risk:
        parts.append(f"Ризики якості: {risk}.")

    if score_components.get("passive_uncertainty_penalty", 0) > 0.5:
        parts.append(
            "Є невідомі passive_tags або незастосовані passive proposals — штраф за невизначеність."
        )

    return " ".join(parts)


def _build_member_details(
    team_rows: list[pd.Series],
    profile: BuildProfile,
    recommender: QualityAwareRecommender,
    ego_df: pd.DataFrame | None,
    include_ego: bool,
) -> list[TeamMemberDetail]:
    details: list[TeamMemberDetail] = []
    team_sin = estimate_team_sin_generation(team_rows) if include_ego else None

    for row in team_rows:
        id_code = cell_str(row.get("id_code"))
        qrow = recommender._quality_for(id_code)
        scored = score_identity_for_profile(
            row, profile, qrow, recommender.passive_proposal_ids
        )
        tier = cell_str(qrow.get("quality_tier")) if qrow is not None else ""
        audit = cell_str(qrow.get("audit_priority")) if qrow is not None else ""

        ego_name = ""
        ego_score = 0.0
        ego_cost = ""
        notes_parts: list[str] = []

        if passive_tags_unknown(cell_str(row.get("passive_tags"))):
            notes_parts.append("passive_tags невідомі")
        if id_code in recommender.passive_proposal_ids:
            notes_parts.append("є passive proposal")

        if include_ego and ego_df is not None and not ego_df.empty:
            recs = recommend_ego_for_identity(
                row, profile, ego_df, top_n=1, team_sin=team_sin
            )
            if recs:
                best = recs[0]
                ego_name = str(best.get("ego_name", ""))
                ego_score = float(best.get("total_score") or 0)
                ego_cost = str(best.get("sin_resource_cost", ""))
                if best.get("warnings"):
                    notes_parts.append(str(best.get("warnings")))

        details.append(
            TeamMemberDetail(
                id_code=id_code,
                display_name=scored.display_name,
                sinner=scored.sinner,
                archetype=scored.archetype,
                individual_score=scored.total_score,
                quality_tier=tier,
                is_verified=scored.is_verified,
                audit_priority=audit,
                matched_core_tags=scored.matched_core_tags,
                matched_secondary_tags=scored.matched_secondary_tags,
                matched_unique_mechanics=scored.matched_unique_mechanics,
                recommended_ego=ego_name,
                ego_score=ego_score,
                ego_cost=ego_cost,
                notes="; ".join(notes_parts),
            )
        )
    return details



def _beam_search_teams(
    candidates: list[tuple[Any, pd.Series, float]],
    profile: BuildProfile,
    recommender: QualityAwareRecommender,
    team_size: int,
    beam_width: int,
    include_ego: bool,
    ego_df: pd.DataFrame | None,
    fixed_candidates: list[tuple[Any, pd.Series, float]] | None = None,
) -> list[tuple[list[pd.Series], float, dict[str, float], dict[str, Any]]]:
    """Beam search with optional preselected identities."""

    fixed_candidates = fixed_candidates or []

    fixed_rows = [row for _, row, _ in fixed_candidates]
    fixed_scores = [score for _, _, score in fixed_candidates]

    if len(fixed_rows) > team_size:
        raise ValueError(
            "Number of fixed identities exceeds team_size"
        )

    fixed_sinners = [cell_str(row.get("sinner")) for row in fixed_rows]
    fixed_ids = [cell_str(row.get("id_code")) for row in fixed_rows]

    if len(set(fixed_sinners)) != len(fixed_sinners):
        raise ValueError("Fixed identities contain duplicate sinners")

    if len(set(fixed_ids)) != len(fixed_ids):
        raise ValueError("Fixed identities contain duplicate id_codes")

    beam: list[tuple[list[pd.Series], list[float]]] = [
        (fixed_rows, fixed_scores)
    ]

    remaining_slots = team_size - len(fixed_rows)

    for _step in range(remaining_slots):
        next_beam: list[
            tuple[list[pd.Series], list[float], float]
        ] = []

        for team_rows, id_scores in beam:
            used_sinners = {
                cell_str(r.get("sinner")) for r in team_rows
            }
            used_ids = {
                cell_str(r.get("id_code")) for r in team_rows
            }

            for _scored, row, ind_score in candidates:
                sinner = cell_str(row.get("sinner"))
                id_code = cell_str(row.get("id_code"))

                if sinner in used_sinners or id_code in used_ids:
                    continue

                new_rows = team_rows + [row]
                new_scores = id_scores + [ind_score]

                ts, _, _ = score_team_combination(
                    new_rows,
                    profile,
                    recommender,
                    include_ego=include_ego,
                    ego_df=ego_df,
                    identity_scores=new_scores,
                )

                next_beam.append((new_rows, new_scores, ts))

        if not next_beam:
            break

        next_beam.sort(key=lambda x: x[2], reverse=True)

        beam = [
            (rows, scores)
            for rows, scores, _ in next_beam[:beam_width]
        ]

    results: list[
        tuple[
            list[pd.Series],
            float,
            dict[str, float],
            dict[str, Any],
        ]
    ] = []

    for team_rows, id_scores in beam:
        if len(team_rows) < team_size:
            continue

        ts, comp, meta = score_team_combination(
            team_rows,
            profile,
            recommender,
            include_ego=include_ego,
            ego_df=ego_df,
            identity_scores=id_scores,
        )

        results.append((team_rows, ts, comp, meta))

    results.sort(key=lambda x: x[1], reverse=True)

    return results



def _greedy_team(
    candidates: list[tuple[Any, pd.Series, float]],
    profile: BuildProfile,
    recommender: QualityAwareRecommender,
    team_size: int,
    include_ego: bool,
    ego_df: pd.DataFrame | None,
) -> list[tuple[list[pd.Series], float, dict[str, float], dict[str, Any]]]:
    team_rows: list[pd.Series] = []
    id_scores: list[float] = []
    used_sinners: set[str] = set()

    for _ in range(team_size):
        best_row: pd.Series | None = None
        best_score = -1e9
        best_ind = 0.0
        for _scored, row, ind_score in candidates:
            sinner = cell_str(row.get("sinner"))
            if sinner in used_sinners:
                continue
            trial = team_rows + [row]
            trial_scores = id_scores + [ind_score]
            ts, _, _ = score_team_combination(
                trial,
                profile,
                recommender,
                include_ego=include_ego,
                ego_df=ego_df,
                identity_scores=trial_scores,
            )
            if ts > best_score:
                best_score = ts
                best_row = row
                best_ind = ind_score
        if best_row is None:
            break
        team_rows.append(best_row)
        id_scores.append(best_ind)
        used_sinners.add(cell_str(best_row.get("sinner")))

    if not team_rows:
        return []
    ts, comp, meta = score_team_combination(
        team_rows, profile, recommender, include_ego=include_ego, ego_df=ego_df, identity_scores=id_scores
    )
    return [(team_rows, ts, comp, meta)]


def _get_candidate_pool(
    recommender: QualityAwareRecommender,
    profile: BuildProfile,
    pool_size: int,
) -> list[tuple[Any, pd.Series, float]]:
    
    audit = load_playability_audit()
    validate_playability_coverage(recommender.identities, audit)
    event_only_ids = get_event_only_ids(audit)

    scored_pairs: list[tuple[Any, pd.Series, float]] = []

    for _, row in recommender.identities.iterrows():
        identity_id = cell_str(row.get("id_code"))

        # Exclude event-only identities before ranking candidates.
        if identity_id in event_only_ids:
            continue

        qrow = recommender._quality_for(identity_id)

        scored = score_identity_for_profile(
            row, profile, qrow, recommender.passive_proposal_ids
        )
        if scored.total_score > 0 or matched_any(scored):
            scored_pairs.append((scored, row, scored.total_score))
    scored_pairs.sort(key=lambda x: x[2], reverse=True)
    return scored_pairs[:pool_size]



def optimize_build(
    profile_id: str,
    team_size: int = 6,
    candidate_pool_size: int = 40,
    include_ego: bool = True,
    strategy: str = "beam",
    top_teams: int = 3,
    beam_width: int = DEFAULT_BEAM_WIDTH,
    recommender: QualityAwareRecommender | None = None,
    fixed_identity_ids: list[str] | None = None,
) -> list[OptimizedTeamResult]:
    """
    Optimize a team build using heuristic search.

    fixed_identity_ids:
        Identity id_codes that must be included in the team.

    With fixed identities, beam search is used to preserve
    those identities during team construction.
    """
    if not 1 <= team_size <= 7:
        raise ValueError("team_size must be between 1 and 7")

    if candidate_pool_size < 1:
        raise ValueError("candidate_pool_size must be positive")

    if top_teams < 1 or beam_width < 1:
        raise ValueError("top_teams and beam_width must be positive")

    if strategy not in ("beam", "greedy"):
        raise ValueError("strategy must be 'beam' or 'greedy'")

    fixed_ids = list(fixed_identity_ids or [])

    if len(fixed_ids) != len(set(fixed_ids)):
        raise ValueError("Duplicate fixed identity id_codes")

    if len(fixed_ids) > team_size:
        raise ValueError(
            "Number of fixed identities exceeds team_size"
        )

    profile = get_build_profile(profile_id)
    engine = recommender or QualityAwareRecommender()

    audit = load_playability_audit()
    validate_playability_coverage(engine.identities, audit)
    event_only_ids = get_event_only_ids(audit)

    for identity_id in fixed_ids:
        if identity_id in event_only_ids:
            raise ValueError(
                f"Event-only identity cannot be used in a "
                f"standard team: {identity_id}"
            )

    ego_df = load_ego_dataset() if include_ego else pd.DataFrame()

    fixed_candidates: list[tuple[Any, pd.Series, float]] = []
    fixed_sinners: set[str] = set()

    # Find fixed identities in the full dataset,
    # not only among the top-ranked candidates.
    for identity_id in fixed_ids:
        matches = engine.identities[
            engine.identities["id_code"].astype(str) == identity_id
        ]

        if matches.empty:
            raise ValueError(
                f"Unknown fixed identity id_code: {identity_id}"
            )

        if len(matches) > 1:
            raise ValueError(
                f"Duplicate id_code in dataset: {identity_id}"
            )

        row = matches.iloc[0]
        sinner = cell_str(row.get("sinner"))

        if (
            not sinner
            or sinner.upper().startswith("UNKNOWN")
        ):
            raise ValueError(
                f"Unknown sinner for identity: {identity_id}"
            )

        if sinner in fixed_sinners:
            raise ValueError(
                f"Multiple fixed identities for sinner: {sinner}"
            )

        fixed_sinners.add(sinner)

        qrow = engine._quality_for(identity_id)

        scored = score_identity_for_profile(
            row,
            profile,
            qrow,
            engine.passive_proposal_ids,
        )

        fixed_candidates.append(
            (scored, row, scored.total_score)
        )

    candidates = _get_candidate_pool(
        engine,
        profile,
        candidate_pool_size,
    )

    # Fixed identities are already included in the initial team.
    # They must not be selected a second time.
    if fixed_candidates:
        candidates = [
            candidate
            for candidate in candidates
            if cell_str(candidate[1].get("sinner"))
            not in fixed_sinners
        ]

    if not candidates and not fixed_candidates:
        return []

    available_sinners = fixed_sinners | {
        cell_str(row.get("sinner"))
        for _, row, _ in candidates
    }

    if fixed_candidates:
        if len(available_sinners) < team_size:
            raise ValueError(
                "Not enough unique sinners in candidate pool "
                "to complete the requested team"
            )

        effective_size = team_size
    else:
        # Preserve the previous behavior for ordinary builds.
        effective_size = min(
            team_size,
            len(available_sinners),
            len(candidates),
        )

    if effective_size < 1:
        return []

    # The current greedy helper does not support fixed members.
    # Use beam search whenever identities are preselected.
    if strategy == "greedy" and not fixed_candidates:
        raw_teams = _greedy_team(
            candidates,
            profile,
            engine,
            effective_size,
            include_ego,
            ego_df,
        )
    else:
        raw_teams = _beam_search_teams(
            candidates,
            profile,
            engine,
            effective_size,
            beam_width,
            include_ego,
            ego_df,
            fixed_candidates=fixed_candidates,
        )

    # Preserve the old fallback for builds without fixed members.
    if not raw_teams and not fixed_candidates:
        raw_teams = _greedy_team(
            candidates,
            profile,
            engine,
            effective_size,
            include_ego,
            ego_df,
        )

    # Deduplicate teams by member id set.
    seen: set[frozenset[str]] = set()

    unique_teams: list[
        tuple[
            list[pd.Series],
            float,
            dict[str, float],
            dict[str, Any],
        ]
    ] = []

    for team_rows, ts, comp, meta in raw_teams:
        key = frozenset(
            cell_str(r.get("id_code")) for r in team_rows
        )

        if key in seen:
            continue

        seen.add(key)
        unique_teams.append((team_rows, ts, comp, meta))

        if len(unique_teams) >= top_teams:
            break

    results: list[OptimizedTeamResult] = []

    for rank, (team_rows, team_score, comp, meta) in enumerate(
        unique_teams, start=1
    ):
        member_details = _build_member_details(
            team_rows,
            profile,
            engine,
            ego_df,
            include_ego,
        )

        names = "; ".join(
            d.display_name for d in member_details
        )

        explanation = explain_team_score(
            team_rows,
            profile,
            comp,
            meta,
            team_score,
            include_ego,
        )

        sin_counts = meta.get("sin_counts", {})
        covered_sins = ",".join(
            meta.get("covered_useful_sins", [])
        ) or "-"

        sin_gen_summary = (
            f"counts={sin_counts}; "
            f"useful_covered={covered_sins}"
        )

        results.append(
            OptimizedTeamResult(
                team_rank=rank,
                profile_id=profile.profile_id,
                profile_name=profile.display_name,
                team_score=team_score,
                identity_score_sum=comp.get(
                    "identity_score_sum", 0
                ),
                core_tag_coverage_bonus=comp.get(
                    "core_tag_coverage_bonus", 0
                ),
                secondary_tag_coverage_bonus=comp.get(
                    "secondary_tag_coverage_bonus", 0
                ),
                unique_mechanic_bonus=comp.get(
                    "unique_mechanic_bonus", 0
                ),
                sin_resource_coverage_bonus=comp.get(
                    "sin_resource_coverage_bonus", 0
                ),
                ego_compatibility_bonus=comp.get(
                    "ego_compatibility_bonus", 0
                ),
                sinner_diversity_bonus=comp.get(
                    "sinner_diversity_bonus", 0
                ),
                quality_risk_penalty=comp.get(
                    "quality_risk_penalty", 0
                ),
                passive_uncertainty_penalty=comp.get(
                    "passive_uncertainty_penalty", 0
                ),
                team_members=names,
                covered_core_tags=";".join(
                    sorted(meta.get("core_cov", set()))
                ),
                covered_secondary_tags=";".join(
                    sorted(meta.get("sec_cov", set()))
                ),
                covered_unique_mechanics=";".join(
                    sorted(meta.get("unique_cov", set()))
                ),
                sin_generation_summary=sin_gen_summary,
                ego_recommendation_summary=str(
                    meta.get("ego_summary", "")
                ),
                quality_risk_summary=str(
                    meta.get("quality_summary", "")
                ),
                explanation_uk=explanation,
                member_details=member_details,
                score_components=comp,
            )
        )

    return results
