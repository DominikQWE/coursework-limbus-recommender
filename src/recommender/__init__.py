"""Quality-aware identity build recommender (MVP 0.7.0)."""

from src.recommender.build_profiles import BUILD_PROFILES, get_build_profile
from src.recommender.quality_aware_recommender import (
    QualityAwareRecommender,
    load_identity_dataset,
    load_quality_report,
)

__all__ = [
    "BUILD_PROFILES",
    "QualityAwareRecommender",
    "get_build_profile",
    "load_identity_dataset",
    "load_quality_report",
]
