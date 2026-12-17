import pytest

from src.recommender.support_team_selector import (
    select_support_team,
)


ALL_SINNERS = [
    f"Sinner{i:02d}"
    for i in range(1, 13)
]


def make_candidates(active_count):
    bench = ALL_SINNERS[active_count:]

    return [
        {
            "id_code": f"support_{sinner}",
            "display_name": f"Support {sinner}",
            "sinner": sinner,
            "status": "estimated",
            "score": 0.8,
        }
        for sinner in bench
    ]


def test_six_active_six_bench():
    active = ALL_SINNERS[:6]
    candidates = make_candidates(6)

    result = select_support_team(
        candidates,
        active_sinners=active,
        all_sinners=ALL_SINNERS,
    )

    assert result["support_count"] == 6
    assert len(result["selected_supports"]) == 6

    selected_sinners = {
        item["sinner"]
        for item in result["selected_supports"]
    }

    assert selected_sinners == set(ALL_SINNERS[6:])
    assert selected_sinners.isdisjoint(active)

    assert result["total_compatibility_score"] == 4.8
    assert result["average_compatibility_score"] == 0.8


def test_seven_active_five_bench_regression():
    active = ALL_SINNERS[:7]
    candidates = make_candidates(7)

    result = select_support_team(
        candidates,
        active_sinners=active,
        all_sinners=ALL_SINNERS,
    )

    assert result["support_count"] == 5
    assert len(result["selected_supports"]) == 5
    assert result["total_compatibility_score"] == 4.0
    assert result["average_compatibility_score"] == 0.8


def test_six_active_selects_best_support():
    active = ALL_SINNERS[:6]
    candidates = make_candidates(6)

    bench_sinner = ALL_SINNERS[6]

    candidates.append({
        "id_code": "better_support",
        "display_name": "Better Support",
        "sinner": bench_sinner,
        "status": "estimated",
        "score": 0.95,
    })

    result = select_support_team(
        candidates,
        active_sinners=active,
        all_sinners=ALL_SINNERS,
    )

    selected = {
        item["sinner"]: item["id_code"]
        for item in result["selected_supports"]
    }

    assert result["support_count"] == 6
    assert selected[bench_sinner] == "better_support"
    assert result["total_compatibility_score"] == 4.95


def test_duplicate_active_sinner_rejected():
    active = ALL_SINNERS[:5] + [
        ALL_SINNERS[0]
    ]

    with pytest.raises(ValueError):
        select_support_team(
            make_candidates(6),
            active_sinners=active,
            all_sinners=ALL_SINNERS,
        )
