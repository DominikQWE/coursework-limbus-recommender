import pytest

from src.recommender.support_ammo_classifier import (
    classify_ammo_skill,
)


def test_explicit_ammo_spend():
    text = (
        "[On Use] Spend 1 Ammo "
        "Ammo Spent by certain skills."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "confirmed_spend"
    assert result["explicit_ammo_spend"] is True
    assert result["unique_ammo_reference"] is False


def test_multiple_ammo_spends():
    text = (
        "Spend 1 Ammo. "
        "Spend 2 Ammo."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "confirmed_spend"
    assert result["explicit_ammo_spend"] is True


def test_tooltip_alone_not_spend():
    text = (
        "Ammo Spent by certain skills. "
        "Some attacks cancel if lacking Ammo."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "unknown"
    assert result["explicit_ammo_spend"] is False


def test_unique_ammo_reference():
    text = (
        "Tigermark Round - Unique Ammo - "
        "At 8+ spent rounds, gain Shin."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "unique_ammo_reference"
    assert result["unique_ammo_reference"] is True
    assert result["explicit_ammo_spend"] is False


def test_unique_ammo_with_named_spend():
    text = (
        "Spend 1 Tigermark Round "
        "Tigermark Round - Unique Ammo."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "unique_ammo_reference"
    assert result["explicit_ammo_spend"] is False


def test_bullet_reference_without_spend():
    result = classify_ammo_skill(
        "Gain 1 Magic Bullet."
    )

    assert result["status"] == "unknown"


def test_no_ammo_mention():
    result = classify_ammo_skill(
        "[On Hit] Inflict 3 Bleed."
    )

    assert result["status"] == "not_observed"
    assert result["explicit_ammo_spend"] is False
    assert result["unique_ammo_reference"] is False


def test_empty_text():
    result = classify_ammo_skill("")

    assert result["status"] == "not_observed"


def test_case_insensitive_spend():
    result = classify_ammo_skill(
        "SPEND 3 AMMO"
    )

    assert result["status"] == "confirmed_spend"


def test_both_explicit_and_unique():
    text = (
        "Spend 1 Ammo. "
        "At maximum Spore Round - Unique Ammo."
    )

    result = classify_ammo_skill(text)

    assert result["status"] == "confirmed_spend"
    assert result["explicit_ammo_spend"] is True
    assert result["unique_ammo_reference"] is True


def test_non_string_rejected():
    with pytest.raises(TypeError):
        classify_ammo_skill(None)
