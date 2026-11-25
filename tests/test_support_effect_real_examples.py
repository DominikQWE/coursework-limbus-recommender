
import pytest

from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


# Real Support Passive examples from the
# collected wiki.gg dataset.
#
# These tests validate specific effect tags.
# They do not yet constitute a complete gold dataset.

EXAMPLES = [
    (
        "N Corp. Mittelhammer Don Quixote",
        "1 ally that has the least SP deals +10% damage",
        {"damage_bonus"},
        set(),
    ),
    (
        "Shi Director Don Quixote",
        "1 ally with the fastest Speed deals +10% Slash damage.",
        {"damage_bonus"},
        set(),
    ),
    (
        "Index Proxy Don Quixote",
        "Combat Start: Heal 15 SP for the ally that has the lowest SP",
        {"sp_heal"},
        set(),
    ),
    (
        "LCE E.G.O Faust",
        "When 1 ally inflicts Burn, inflict 2 additional Burn",
        {"burn_application"},
        set(),
    ),
    (
        "Gregor Priest",
        "1 ally heals 3 HP On Hit. "
        "If the target had Bleed, heal 3 additional HP",
        {"hp_heal"},
        {"bleed_application"},
    ),
    (
        "W Corp Outis",
        "Deal +10% damage with Skills that consumed 7+ Charge Count",
        {"damage_bonus"},
        {"charge_gain"},
    ),
    (
        "Ring Rodion",
        "Inflict +1 more Bleed Potency or "
        "inflict +1 more Sinking Potency",
        {"bleed_application", "sinking_application"},
        set(),
    ),
    (
        "Pinky Sinclair",
        "The ally heals 5 SP and gains 5 Shield",
        {"sp_heal", "shield_gain"},
        set(),
    ),
    (
        "Zwei Sinclair",
        "1 ally with the least HP takes -10% damage",
        {"damage_reduction"},
        set(),
    ),
    (
        "Full Stop Heathcliff",
        "1 ally gains +2 Poise Count when using an Ammo Skill",
        {"poise_gain"},
        {"charge_gain"},
    ),
    (
        "Seven Faust",
        "If the target has Rupture, "
        "the ally deals +1.5% damage",
        {"damage_bonus"},
        {"rupture_application"},
    ),
    (
        "Blade Lineage Faust",
        "When the ally hits Critically, "
        "inflict 1 Defense Level Down",
        {"defense_level_down"},
        set(),
    ),
]


@pytest.mark.parametrize(
    "name,text,required_tags,forbidden_tags",
    EXAMPLES,
    ids=[example[0] for example in EXAMPLES],
)
def test_real_support_examples(
    name,
    text,
    required_tags,
    forbidden_tags,
):
    result = classify_support_effect(text)
    actual = set(result["tags"])

    assert required_tags.issubset(actual), (
        name,
        "Missing expected tags",
        required_tags - actual,
    )

    assert actual.isdisjoint(forbidden_tags), (
        name,
        "Unexpected forbidden tags",
        actual & forbidden_tags,
    )

    assert result["requires_review"] is True
