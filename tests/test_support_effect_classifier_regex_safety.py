import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


@pytest.mark.parametrize(
    "text,forbidden_tag",
    [
        (
            "Inflict 2 Bleed on the target. "
            "If the target has 3 Tremor Count, "
            "gain 1 Haste.",
            "bleed_count_application",
        ),
        (
            "An ally gains +1 more Tremor Tremor "
            "Stagger Threshold increases on hit. "
            "If the target has Bleed Count, "
            "gain 1 Haste.",
            "tremor_count_bonus",
        ),
        (
            "The amount of Bloodfeast is counted. "
            "The damage bonus is multiplied by 1.5.",
            "bloodfeast_multiplier",
        ),
    ],
)
def test_separate_mechanics_not_combined(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"], (
        f"Unexpected {forbidden_tag}: "
        f"{result['evidence'].get(forbidden_tag)}"
    )


@pytest.mark.parametrize(
    "text,expected_tag",
    [
        (
            "Inflict +2 Bleed Count on the attacker.",
            "bleed_count_application",
        ),
        (
            "An ally gains +1 more Tremor Count "
            "from Skill effects.",
            "tremor_count_bonus",
        ),
        (
            "The amount of Bloodfeast "
            "is multiplied by 1.5.",
            "bloodfeast_multiplier",
        ),
    ],
)
def test_valid_effects_still_detected(
    text,
    expected_tag,
):
    result = classify_support_effect(text)

    assert expected_tag in result["tags"]
    assert result["evidence"][expected_tag]
