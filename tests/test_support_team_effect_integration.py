from src.recommender.support_team_selector import (
    select_support_team,
)


ALL_SINNERS = [
    f"Sinner{i:02d}"
    for i in range(1, 13)
]

ACTIVE_SINNERS = ALL_SINNERS[:6]


def make_candidates():
    return [
        {
            "id_code": f"support_{sinner}",
            "display_name": f"Support {sinner}",
            "sinner": sinner,
            "status": "estimated",
            "score": 0.8,
        }
        for sinner in ALL_SINNERS[6:]
    ]


def make_effect_assessment():
    return {
        "compatibility_score": 0.8,
        "effect_status": "evaluated",
        "effect_tag": "damage_bonus",
        "effect_value": 12.0,
        "effect_unit": "percent",
        "utility_score": None,
    }


def test_effect_assessment_attached_to_selected_support():
    candidates = make_candidates()
    identity_id = candidates[0]["id_code"]

    result = select_support_team(
        candidates,
        active_sinners=ACTIVE_SINNERS,
        all_sinners=ALL_SINNERS,
        effect_assessments={
            identity_id: make_effect_assessment(),
        },
    )

    selected = {
        item["id_code"]: item
        for item in result["selected_supports"]
    }

    assessment = selected[identity_id][
        "effect_assessment"
    ]

    assert assessment["effect_status"] == "evaluated"
    assert assessment["effect_value"] == 12.0
    assert assessment["effect_unit"] == "percent"
    assert assessment["utility_score"] is None


def test_missing_assessment_does_not_change_selection():
    candidates = make_candidates()

    baseline = select_support_team(
        candidates,
        active_sinners=ACTIVE_SINNERS,
        all_sinners=ALL_SINNERS,
    )

    enhanced = select_support_team(
        candidates,
        active_sinners=ACTIVE_SINNERS,
        all_sinners=ALL_SINNERS,
        effect_assessments={},
    )

    assert enhanced == baseline


def test_effect_value_does_not_change_ranking():
    candidates = make_candidates()
    original = candidates[0]
    sinner = original["sinner"]

    better = {
        "id_code": "better_compatibility",
        "display_name": "Better Compatibility",
        "sinner": sinner,
        "status": "estimated",
        "score": 0.95,
    }
    candidates.append(better)

    # The lower-compatibility candidate has a
    # large numeric effect, but the baseline
    # selector must still prefer compatibility.
    result = select_support_team(
        candidates,
        active_sinners=ACTIVE_SINNERS,
        all_sinners=ALL_SINNERS,
        effect_assessments={
            original["id_code"]: {
                **make_effect_assessment(),
                "effect_value": 15.0,
            },
            better["id_code"]: {
                **make_effect_assessment(),
                "compatibility_score": 0.95,
                "effect_value": 3.0,
            },
        },
    )

    selected = {
        item["sinner"]: item
        for item in result["selected_supports"]
    }

    assert selected[sinner]["id_code"] == (
        "better_compatibility"
    )

    assert (
        selected[sinner]["effect_assessment"]["effect_value"]
        == 3.0
    )


def test_unselected_assessment_not_exposed():
    candidates = make_candidates()
    identity_id = candidates[0]["id_code"]

    result = select_support_team(
        candidates,
        active_sinners=ACTIVE_SINNERS,
        all_sinners=ALL_SINNERS,
        effect_assessments={
            "not_in_candidates": make_effect_assessment(),
        },
    )

    assert result["support_count"] == 6
    assert all(
        "effect_assessment" not in item
        for item in result["selected_supports"]
    )
