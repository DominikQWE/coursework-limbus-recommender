
from src.recommender.support_effect_classifier import (
    classify_support_effect,
)


def test_hp_healing():
    result = classify_support_effect(
        "1 ally heals 3 HP On Hit."
    )

    assert "hp_heal" in result["tags"]
    assert result["evidence"]["hp_heal"]


def test_sp_healing():
    result = classify_support_effect(
        "Combat Start: Heal 15 SP for one ally."
    )

    assert "sp_heal" in result["tags"]


def test_damage_bonus():
    result = classify_support_effect(
        "1 ally deals +10% Slash damage."
    )

    assert "damage_bonus" in result["tags"]


def test_damage_reduction():
    result = classify_support_effect(
        "1 ally takes -10% damage."
    )

    assert "damage_reduction" in result["tags"]


def test_multiple_effects():
    result = classify_support_effect(
        "Heal 5 SP and gain 5 Shield."
    )

    assert "sp_heal" in result["tags"]
    assert "shield_gain" in result["tags"]


def test_status_application():
    result = classify_support_effect(
        "Inflict 2 additional Burn."
    )

    assert "burn_application" in result["tags"]


def test_condition_does_not_imply_application():
    result = classify_support_effect(
        "If target has Bleed, deal +10% damage."
    )

    assert "bleed_application" not in result["tags"]
    assert "damage_bonus" in result["tags"]


def test_unknown_effect():
    result = classify_support_effect(
        "Apply a special effect to an ally."
    )

    assert result["status"] == "unclassified"
    assert result["tags"] == []
    assert result["requires_review"] is True


def test_empty_effect():
    result = classify_support_effect("")

    assert result["status"] == "empty"
    assert result["tags"] == []


def test_results_require_review():
    result = classify_support_effect(
        "Heal 5 HP."
    )

    assert result["requires_review"] is True
