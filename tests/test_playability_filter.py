
import pytest

from src.recommender.quality_aware_recommender import (
    QualityAwareRecommender,
)
from src.recommender.combinatorial_optimizer import (
    _get_candidate_pool,
    optimize_build,
)
from src.recommender.build_profiles import get_build_profile
from src.recommender.playability_filter import (
    load_playability_audit,
    get_event_only_ids,
    validate_playability_coverage,
)


@pytest.fixture(scope="module")
def playability_data():
    engine = QualityAwareRecommender()
    audit = load_playability_audit()

    validate_playability_coverage(engine.identities, audit)

    return engine, audit, get_event_only_ids(audit)


def test_playability_audit_matches_catalog(playability_data):
    engine, audit, event_ids = playability_data

    assert set(engine.identities["id_code"]) == set(audit["id_code"])
    assert len(event_ids) == 12
    assert engine.identities["id_code"].is_unique


def test_event_only_excluded_from_candidate_pool(playability_data):
    engine, _, event_ids = playability_data

    profile = get_build_profile("bleed")

    candidates = _get_candidate_pool(
        engine,
        profile,
        pool_size=300,
    )

    candidate_ids = {
        str(row["id_code"])
        for _, row, _ in candidates
    }

    assert not (candidate_ids & event_ids)
    assert candidate_ids <= set(engine.identities["id_code"]) - event_ids


def test_event_only_rejected_as_fixed_identity(playability_data):
    engine, _, event_ids = playability_data

    test_id = sorted(event_ids)[0]

    with pytest.raises(
        ValueError,
        match="Event-only identity cannot be used",
    ):
        optimize_build(
            profile_id="bleed",
            team_size=7,
            include_ego=False,
            fixed_identity_ids=[test_id],
            recommender=engine,
        )


def test_lcb_identity_remains_available(playability_data):
    engine, _, event_ids = playability_data

    lcb_id = "lcb_sinner_yi_sang"

    assert lcb_id not in event_ids

    results = optimize_build(
        profile_id="bleed",
        team_size=7,
        include_ego=False,
        fixed_identity_ids=[lcb_id],
        recommender=engine,
        top_teams=1,
    )

    assert results
    assert any(
        member.id_code == lcb_id
        for member in results[0].member_details
    )
