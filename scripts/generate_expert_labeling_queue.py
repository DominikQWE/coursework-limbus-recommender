"""
Generate candidate teams for manual expert labeling (few-shot / active learning).

Run from project root:
    python scripts/generate_expert_labeling_queue.py

Does NOT modify identities_seed.csv.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.recommender.build_profiles import get_build_profile, list_profile_ids
from src.recommender.evaluation import TeamEvaluationInput, evaluate_team_recommendation
from src.recommender.quality_aware_recommender import (
    QualityAwareRecommender,
    cell_str,
    parse_semicolon_tags,
    score_identity_for_profile,
)

SEED_PATH = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
OUT_CSV = PROJECT_ROOT / "data" / "interim" / "expert_team_labeling_queue.csv"
PROTOCOL_MD = PROJECT_ROOT / "defense_artifacts" / "tables" / "expert_labeling_protocol.md"

TEAM_SIZE = 5
TEAMS_PER_PROFILE = 10
PROFILES = list_profile_ids()

LABEL_COLUMNS = ("expert_rating_1_5", "expert_is_relevant", "expert_comment")


def split_semicolon(raw: Any) -> set[str]:
    return parse_semicolon_tags(cell_str(raw))


def is_verified(val: Any) -> bool:
    return str(val).strip().lower() in {"true", "1", "yes"}


def aggregate_team_tags(
    member_rows: list[pd.Series],
    scored: list[Any],
) -> tuple[set[str], set[str], set[str], set[str], set[str]]:
    status_tags: set[str] = set()
    passive_tags: set[str] = set()
    sin_values: set[str] = set()
    attack_types: set[str] = set()
    archetypes: set[str] = set()

    for row in member_rows:
        status_tags |= split_semicolon(row.get("status_tags"))
        passive_tags |= split_semicolon(row.get("passive_tags"))
        archetypes.add(cell_str(row.get("archetype")).lower())
        for col in ("skill_1_sin", "skill_2_sin", "skill_3_sin"):
            v = cell_str(row.get(col))
            if v and v.upper() not in {"UNKNOWN_FROM_SOURCE", "UNKNOWN"}:
                sin_values.add(v.lower())
        for col in ("skill_1_attack_type", "skill_2_attack_type", "skill_3_attack_type"):
            v = cell_str(row.get(col))
            if v and v.upper() not in {"UNKNOWN_FROM_SOURCE", "UNKNOWN"}:
                attack_types.add(v.lower())

    covered_core: set[str] = set()
    covered_secondary: set[str] = set()
    covered_unique: set[str] = set()
    matched_sins: set[str] = set()
    for s in scored:
        covered_core |= {t.lower() for t in s.matched_core_tags}
        covered_secondary |= {t.lower() for t in s.matched_secondary_tags}
        covered_unique |= {t.lower() for t in s.matched_unique_mechanics}
        matched_sins |= {m.lower() for m in s.matched_sins}

    sin_summary = (
        f"useful_covered={','.join(sorted(matched_sins))}; "
        f"status_pool={len(status_tags)}; passive_pool={len(passive_tags)}"
    )
    return covered_core, covered_secondary, covered_unique, matched_sins, sin_summary


def build_team_evaluation_input(
    profile_id: str,
    member_rows: list[pd.Series],
    recommender: QualityAwareRecommender,
    team_rank: int,
) -> tuple[TeamEvaluationInput, float, list[Any]]:
    profile = get_build_profile(profile_id)
    scored = []
    team_score = 0.0
    quality_penalties = 0.0
    passive_penalty = 0.0
    members: list[dict[str, Any]] = []

    for row in member_rows:
        id_code = cell_str(row.get("id_code"))
        qrow = recommender._quality_for(id_code)
        s = score_identity_for_profile(
            row, profile, qrow, recommender.passive_proposal_ids
        )
        scored.append(s)
        team_score += s.total_score
        tier = s.quality_tier.lower()
        if "high_risk" in tier:
            quality_penalties += 1.0
        elif "medium_risk" in tier:
            quality_penalties += 0.5
        if "passive" in s.explanation.lower() and "невідом" in s.explanation.lower():
            passive_penalty += 0.3
        members.append(
            {
                "sinner": s.sinner,
                "quality_tier": s.quality_tier,
                "is_verified": s.is_verified,
                "audit_priority": s.audit_priority,
                "recommended_ego": "",
                "notes": s.explanation,
                "id_code": id_code,
            }
        )

    covered_core, covered_secondary, covered_unique, matched_sins, sin_summary = aggregate_team_tags(
        member_rows, scored
    )
    team_input = TeamEvaluationInput(
        profile_id=profile_id,
        team_rank=team_rank,
        team_score=team_score,
        covered_core_tags=covered_core,
        covered_secondary_tags=covered_secondary,
        covered_unique_mechanics=covered_unique,
        sin_generation_summary=sin_summary,
        ego_recommendation_summary="",
        quality_risk_summary=f"avg_risk_proxy={quality_penalties / max(len(members), 1):.2f}",
        explanation_uk="Кандидат для ручної експертної оцінки.",
        passive_uncertainty_penalty=passive_penalty,
        quality_risk_penalty=quality_penalties,
        score_components={"identity_score_sum": team_score},
        members=members,
        include_ego=False,
    )
    metrics = evaluate_team_recommendation(team_input, profile)
    return team_input, metrics.overall_proxy_score, scored


def sample_teams_for_profile(
    profile_id: str,
    df: pd.DataFrame,
    recommender: QualityAwareRecommender,
    rng: random.Random,
) -> list[list[int]]:
    profile = get_build_profile(profile_id)
    scored_pool: list[tuple[float, int]] = []
    for idx, row in df.iterrows():
        id_code = cell_str(row.get("id_code"))
        qrow = recommender._quality_for(id_code)
        s = score_identity_for_profile(
            row, profile, qrow, recommender.passive_proposal_ids
        )
        if s.total_score > 0:
            scored_pool.append((s.total_score, int(idx)))

    scored_pool.sort(key=lambda x: x[0], reverse=True)
    top_indices = [i for _, i in scored_pool[: min(80, len(scored_pool))]]
    mid_indices = [i for _, i in scored_pool[40 : min(120, len(scored_pool))]]
    pool = list(dict.fromkeys(top_indices + mid_indices))
    if len(pool) < TEAM_SIZE:
        pool = list(df.index.astype(int))

    teams: list[list[int]] = []
    seen: set[tuple[int, ...]] = set()
    attempts = 0
    while len(teams) < TEAMS_PER_PROFILE and attempts < 5000:
        attempts += 1
        if len(pool) < TEAM_SIZE:
            break
        indices = rng.sample(pool, TEAM_SIZE)
        if "sinner" in df.columns:
            sinners = {cell_str(df.loc[i, "sinner"]) for i in indices}
            if len(sinners) < TEAM_SIZE:
                continue
        key = tuple(sorted(indices))
        if key in seen:
            continue
        seen.add(key)
        teams.append(indices)
    return teams


def team_features_row(
    profile_id: str,
    team_idx: int,
    indices: list[int],
    df: pd.DataFrame,
    recommender: QualityAwareRecommender,
) -> dict[str, Any]:
    member_rows = [df.loc[i] for i in indices]
    team_id = f"expert_{profile_id}_{team_idx:02d}"
    member_ids = ";".join(cell_str(r.get("id_code")) for r in member_rows)
    member_names = ";".join(cell_str(r.get("display_name")) for r in member_rows)

    sinners = {cell_str(r.get("sinner")) for r in member_rows if cell_str(r.get("sinner"))}
    verified = sum(1 for r in member_rows if is_verified(r.get("is_verified")))
    status_tags: set[str] = set()
    passive_tags: set[str] = set()
    sin_values: set[str] = set()
    attack_types: set[str] = set()
    archetypes: set[str] = set()
    for r in member_rows:
        status_tags |= split_semicolon(r.get("status_tags"))
        passive_tags |= split_semicolon(r.get("passive_tags"))
        archetypes.add(cell_str(r.get("archetype")).lower())
        for col in ("skill_1_sin", "skill_2_sin", "skill_3_sin"):
            v = cell_str(r.get(col))
            if v and v.upper() not in {"UNKNOWN_FROM_SOURCE", "UNKNOWN"}:
                sin_values.add(v.lower())
        for col in ("skill_1_attack_type", "skill_2_attack_type", "skill_3_attack_type"):
            v = cell_str(r.get(col))
            if v and v.upper() not in {"UNKNOWN_FROM_SOURCE", "UNKNOWN"}:
                attack_types.add(v.lower())

    _, heuristic_proxy, _ = build_team_evaluation_input(
        profile_id, member_rows, recommender, team_idx
    )
    risk_hits = 0.0
    for r in member_rows:
        qrow = recommender._quality_for(cell_str(r.get("id_code")))
        tier = cell_str(qrow.get("quality_tier")) if qrow is not None else ""
        if "high_risk" in tier.lower():
            risk_hits += 1.0
        elif "medium_risk" in tier.lower():
            risk_hits += 0.5
    quality_risk_proxy = round(risk_hits / max(len(member_rows), 1), 4)

    return {
        "team_id": team_id,
        "profile": profile_id,
        "member_ids": member_ids,
        "member_names": member_names,
        "unique_sinners": len(sinners),
        "verified_count": verified,
        "unverified_count": len(member_rows) - verified,
        "unique_archetypes": len({a for a in archetypes if a}),
        "unique_status_tags": len(status_tags),
        "unique_passive_tags": len(passive_tags),
        "unique_sin_values": len(sin_values),
        "unique_attack_types": len(attack_types),
        "quality_risk_proxy": quality_risk_proxy,
        "heuristic_proxy_score": round(heuristic_proxy, 2),
        "expert_rating_1_5": "",
        "expert_is_relevant": "",
        "expert_comment": "",
    }


def write_protocol() -> None:
    PROTOCOL_MD.parent.mkdir(parents=True, exist_ok=True)
    text = """# Expert labeling protocol

## Мета

Ручна експертна оцінка кандидатних команд для few-shot навчання та active learning.
Це **не** оцінка heuristic_proxy_score і **не** ground truth бойової ефективності в грі.

## Поля для заповнення

| Поле | Опис |
| --- | --- |
| expert_rating_1_5 | Цілісна оцінка команди за шкалою 1–5 |
| expert_is_relevant | `yes` / `no` — чи команда взагалі придатна для profile |
| expert_comment | Короткий коментар, якщо сумніви або нестандартний випадок |

## Шкала expert_rating_1_5

| Значення | Інтерпретація |
| --- | --- |
| 1 | Погана команда для profile |
| 2 | Слабка |
| 3 | Середня |
| 4 | Добра |
| 5 | Дуже добра |

## Правила оцінювання

1. Оцінювати **за доменним розумінням** команди під `profile`, а не за `heuristic_proxy_score`.
2. `heuristic_proxy_score` — лише rule-based baseline для порівняння; не копіювати його в rating.
3. Якщо не впевнені — залишити `expert_comment` і поставити 3 або пропустити рядок.
4. Мінімум **20** заповнених рядків для мінімального ML-експерименту; рекомендовано **30+**.

## Після розмітки

```bash
python scripts/train_expert_labeled_ranker.py
```
"""
    PROTOCOL_MD.write_text(text, encoding="utf-8")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    if not SEED_PATH.is_file():
        print(f"Seed not found: {SEED_PATH}", file=sys.stderr)
        return 1

    df = pd.read_csv(SEED_PATH, dtype=str).fillna("")
    recommender = QualityAwareRecommender(identities=df)

    rows: list[dict[str, Any]] = []
    for profile_id in PROFILES:
        rng = random.Random(42 + hash(profile_id) % 10000)
        teams = sample_teams_for_profile(profile_id, df, recommender, rng)
        if len(teams) < TEAMS_PER_PROFILE:
            print(
                f"Warning: profile {profile_id} got only {len(teams)} teams "
                f"(target {TEAMS_PER_PROFILE}).",
                file=sys.stderr,
            )
        for team_idx, indices in enumerate(teams, start=1):
            rows.append(team_features_row(profile_id, team_idx, indices, df, recommender))

    out_df = pd.DataFrame(rows)
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(OUT_CSV, index=False, encoding="utf-8-sig")
    write_protocol()

    print(f"Generated {len(out_df)} teams -> {OUT_CSV}")
    print(f"Protocol -> {PROTOCOL_MD}")
    print("Fill expert_rating_1_5 manually, then run train_expert_labeled_ranker.py")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
