import pytest

from src.recommender.support_ammo_identity import (
    assess_identity_ammo,
)


def test_standard_ammo_spending():
    result = assess_identity_ammo([
        "Spend 1 Ammo.",
        "Spend 2 Ammo.",
        "Inflict 3 Bleed.",
    ])

    assert result["status"] == "confirmed_spend"
    assert result["confirmed_spend_skills"] == [1, 2]
    assert result["unique_ammo_skills"] == []
    assert result["unknown_skills"] == []
    assert result["has_explicit_ammo_spend"] is True


def test_mixed_standard_and_unique_ammo():
    result = assess_identity_ammo([
        "Spend 1 Ammo.",
        "Spend 1 Ammo.",
        "At maximum Spore Round - Unique Ammo.",
    ])

    assert result["status"] == "confirmed_spend"
    assert result["confirmed_spend_skills"] == [1, 2]
    assert result["unique_ammo_skills"] == [3]


def test_named_unique_ammo_not_standard_spend():
    result = assess_identity_ammo([
        "Spend 1 Tigermark Round - Unique Ammo.",
        "Inflict 2 Burn.",
        "Gain 1 Poise.",
    ])

    assert result["status"] == "unique_ammo_reference"
    assert result["confirmed_spend_skills"] == []
    assert result["unique_ammo_skills"] == [1]
    assert result["has_explicit_ammo_spend"] is False


def test_ambiguous_ammo():
    result = assess_identity_ammo([
        "Gain 1 Magic Bullet.",
        "Inflict 2 Burn.",
        "Attack Weight +1.",
    ])

    assert result["status"] == "unknown"
    assert result["unknown_skills"] == [1]
    assert result["has_explicit_ammo_spend"] is False


def test_no_ammo_evidence():
    result = assess_identity_ammo([
        "Inflict 3 Bleed.",
        "Gain 2 Poise.",
        "Inflict 1 Fragile.",
    ])

    assert result["status"] == "not_observed"
    assert result["confirmed_spend_skills"] == []
    assert result["unique_ammo_skills"] == []
    assert result["unknown_skills"] == []
    assert result["has_explicit_ammo_spend"] is False


def test_explicit_spend_preserves_unknown_skill():
    result = assess_identity_ammo([
        "Spend 1 Ammo.",
        "Gain 1 Magic Bullet.",
        "Inflict 3 Burn.",
    ])

    assert result["status"] == "confirmed_spend"
    assert result["confirmed_spend_skills"] == [1]
    assert result["unknown_skills"] == [2]


def test_invalid_skill_count_rejected():
    with pytest.raises(ValueError):
        assess_identity_ammo([
            "Spend 1 Ammo.",
        ])


def test_non_string_skill_rejected():
    with pytest.raises(TypeError):
        assess_identity_ammo([
            "Spend 1 Ammo.",
            None,
            "Inflict 3 Bleed.",
        ])


def test_input_not_modified():
    skills = [
        "Spend 1 Ammo.",
        "Inflict 2 Bleed.",
        "Gain 3 Poise.",
    ]
    original = skills.copy()

    assess_identity_ammo(skills)

    assert skills == original
