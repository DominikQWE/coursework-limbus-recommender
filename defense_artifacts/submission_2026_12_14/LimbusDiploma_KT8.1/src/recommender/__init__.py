"""Quality-aware identity + E.G.O + optimizer + evaluation (MVP 0.7.0–0.7.4)."""

from src.recommender.build_profiles import BUILD_PROFILES, get_build_profile
from src.recommender.combinatorial_optimizer import optimize_build
from src.recommender.ego_recommender import load_ego_dataset, recommend_ego_for_identity
from src.recommender.evaluation import evaluate_profile_results, evaluate_team_recommendation
from src.recommender.quality_aware_recommender import (
    QualityAwareRecommender,
    load_identity_dataset,
    load_quality_report,
)

__all__ = [
    "BUILD_PROFILES",
    "QualityAwareRecommender",
    "evaluate_profile_results",
    "evaluate_team_recommendation",
    "get_build_profile",
    "load_ego_dataset",
    "load_identity_dataset",
    "load_quality_report",
    "optimize_build",
    "recommend_ego_for_identity",
]
