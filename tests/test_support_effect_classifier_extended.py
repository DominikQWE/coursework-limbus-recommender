
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


@pytest.mark.parametrize(
    "text, expected_tag",
    [
        (
            "Inflicts +1 Rupture to targets.",
            "rupture_application",
        ),
        (
            "Apply 2 Defense Level Up to an ally.",
            "defense_level_up",
        ),
        (
            "Inflict 1 Defense Level Down.",
            "defense_level_down",
        ),
        (
            "Inflict 1 Offense Level Down.",
            "offense_level_down",
        ),
        (
            "Gains 1 Blunt DMG Up next turn.",
            "damage_up_buff",
        ),
        (
            "Apply 1 Pierce DMG Up next turn.",
            "damage_up_buff",
        ),
        (
            "Apply 2 Poise to an ally.",
            "poise_gain",
        ),
        (
            "Gains 1 Clash Power Up next turn.",
            "clash_power_up",
        ),
        (
            "Inflicts +1 Nails on the target.",
            "nails_application",
        ),
        (
            "Max Charge +5.",
            "max_charge_increase",
        ),
        (
            "Heal HP equal to the Charge consumed.",
            "hp_heal",
        ),
    ],
)
def test_extended_effect_patterns(text, expected_tag):
    result = classify_support_effect(text)

    assert expected_tag in result["tags"]
    assert result["evidence"][expected_tag]


@pytest.mark.parametrize(
    "text, forbidden_tag",
    [
        (
            "If the target has Bleed, deal +10% damage.",
            "bleed_application",
        ),
        (
            "If the ally has 10 Poise, gain 1 Shield.",
            "poise_gain",
        ),
        (
            "When an ally consumes Charge, heal 5 SP.",
            "charge_gain",
        ),
        (
            "If the target has Rupture, gain 1 Shield.",
            "rupture_application",
        ),
    ],
)
def test_conditions_do_not_create_false_tags(
    text,
    forbidden_tag,
):
    result = classify_support_effect(text)

    assert forbidden_tag not in result["tags"]
