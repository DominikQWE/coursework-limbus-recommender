
import pytest

from src.mechanics.effect_contract import MechanicEffect


def make_effect(**overrides):
    data = {
        "effect_id": "test:skill:0:clause:0",
        "source_component_key": "test:skill:0",
        "source_entity_type": "identity_skill",
        "source_text": "Gain +3 Poise Count",
        "mechanic": "Poise",
    }
    data.update(overrides)
    return MechanicEffect(**data)


def test_candidate_preserves_unknown_values():
    effect = make_effect()

    assert effect.potency_delta is None
    assert effect.count_delta is None
    assert effect.recipient == "unknown"
    assert effect.conditions_status == "unparsed"
    assert effect.mechanics_verified is False


def test_candidate_poise_count():
    effect = make_effect(
        effect_type="gain",
        recipient="self",
        count_delta=None,
        trigger="on_use",
        conditions_status="parsed_candidate",
    )

    assert effect.effect_type == "gain"
    assert effect.recipient == "self"
    assert effect.count_delta is None


def test_candidate_ally_application():
    effect = make_effect(
        effect_type="apply",
        recipient="ally",
        recipient_selector="least_poise",
        conditions=[
            {
                "subject": "target_poise",
                "operator": "least",
            }
        ],
        conditions_status="parsed_candidate",
    )

    assert effect.recipient == "ally"
    assert len(effect.conditions) == 1


def test_reject_invalid_recipient():
    with pytest.raises(ValueError):
        make_effect(recipient="everyone")


def test_reject_invalid_effect_type():
    with pytest.raises(ValueError):
        make_effect(effect_type="magic_score")


def test_reject_unverified_unconditional():
    with pytest.raises(ValueError):
        make_effect(
            conditions_status="unconditional_verified"
        )


def test_reject_verified_without_review():
    with pytest.raises(ValueError):
        make_effect(
            mechanics_verified=True,
            source_url="https://example.org",
        )


def test_reject_negative_clause_index():
    with pytest.raises(ValueError):
        make_effect(source_clause_index=-1)


def test_serialization():
    effect = make_effect()
    result = effect.to_dict()

    assert result["mechanic"] == "Poise"
    assert result["count_delta"] is None
    assert result["mechanics_verified"] is False
    assert result["source_component_key"] == "test:skill:0"



def test_compound_effects_remain_separate():
    base = make_effect(
        effect_id="don:blade_arc:base",
        source_text="Apply 2 Poise to 1 ally",
        effect_type="apply",
        recipient="ally",
        recipient_selector="least_poise",
        conditions_status="parsed_candidate",
    )

    bonus = make_effect(
        effect_id="don:blade_arc:bonus",
        source_text=(
            "If the affected ally is from the "
            "Blade Lineage, apply 2 additional Poise"
        ),
        effect_type="apply",
        recipient="ally",
        conditions=[
            {
                "subject": "target_faction",
                "operator": "equals",
                "value": "Blade Lineage",
            }
        ],
        conditions_status="parsed_candidate",
    )

    assert base.effect_id != bonus.effect_id
    assert base.recipient == bonus.recipient
    assert base.mechanics_verified is False
    assert bonus.mechanics_verified is False
    assert len(bonus.conditions) == 1
