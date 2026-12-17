
import pytest

from src.recommender.support_team_selector import (
    select_support_team,
)


ALL_SINNERS = [
    "Yi Sang",
    "Faust",
    "Don Quixote",
    "Ryoshu",
    "Meursault",
    "Hong Lu",
    "Heathcliff",
    "Ishmael",
    "Rodion",
    "Sinclair",
    "Outis",
    "Gregor",
]

ACTIVE = ALL_SINNERS[:7]
BENCH = ALL_SINNERS[7:]


def make_candidates():
    candidates = []

    for sinner in BENCH:
        for number, score in enumerate(
            [0.2, 0.5, 0.3]
        ):
            candidates.append({
                "id_code": (
                    f"{sinner.lower()}_{number}"
                ),
                "sinner": sinner,
                "display_name": (
                    f"{sinner} Identity {number}"
                ),
                "requirement": "3 Lust owned",
                "activation_type": "owned",
                "status": "estimated",
                "score": score,
            })

    return candidates


def test_selects_exactly_five_supports():
    result = select_support_team(
        make_candidates(),
        ACTIVE,
        ALL_SINNERS,
    )

    assert result["support_count"] == 5

    selected = result["selected_supports"]

    assert {
        item["sinner"] for item in selected
    } == set(BENCH)

    assert all(
        item["compatibility_score"] == 0.5
        for item in selected
    )


def test_active_sinner_candidates_excluded():
    candidates = make_candidates()

    candidates.append({
        "id_code": "faust_extra",
        "sinner": "Faust",
        "display_name": "Faust Extra",
        "status": "estimated",
        "score": 1.0,
    })

    result = select_support_team(
        candidates,
        ACTIVE,
        ALL_SINNERS,
    )

    assert all(
        item["sinner"] != "Faust"
        for item in result["selected_supports"]
    )


def test_unknown_candidates_not_selected():
    candidates = make_candidates()

    candidates.append({
        "id_code": "ishmael_unknown",
        "sinner": "Ishmael",
        "display_name": "Unknown Ishmael",
        "status": "unknown",
        "score": None,
    })

    result = select_support_team(
        candidates,
        ACTIVE,
        ALL_SINNERS,
    )

    assert result["excluded_unknown"] == 1

    assert all(
        item["id_code"] != "ishmael_unknown"
        for item in result["selected_supports"]
    )


def test_missing_bench_candidate_rejected():
    candidates = [
        item for item in make_candidates()
        if item["sinner"] != "Gregor"
    ]

    with pytest.raises(ValueError):
        select_support_team(
            candidates,
            ACTIVE,
            ALL_SINNERS,
        )


def test_duplicate_identity_rejected():
    candidates = make_candidates()
    candidates.append(candidates[0].copy())

    with pytest.raises(ValueError):
        select_support_team(
            candidates,
            ACTIVE,
            ALL_SINNERS,
        )


def test_invalid_score_rejected():
    candidates = make_candidates()
    candidates[0]["score"] = float("nan")

    with pytest.raises(ValueError):
        select_support_team(
            candidates,
            ACTIVE,
            ALL_SINNERS,
        )
