from src.mechanics.skill_effect_candidates import skill_effects, status_links


def _sample(owner, text):
    return skill_effects(owner, {"skills": [{"effects_text": text}], "source_url": "https://example.test"}, ("Unique Status",))


def test_status_threshold_joins_count_only_with_same_target_as_condition():
    count = _sample("count", "[On Hit] Inflict +2 Tremor Count")
    potency = _sample("potency", "[On Hit] Inflict 4 Tremor")
    uses = _sample("uses", "[On Use] If target has 4+ Tremor Count, Coin Power +1")
    [link] = status_links({"count": count, "potency": potency, "uses": uses})
    assert link["source_owner"] == "count" and link["target_owner"] == "uses"
    assert link["source"]["count_delta"] == 2 and link["source"]["potency_delta"] is None
    assert link["complement"]["conditions"][0]["amount"] == 4
    assert link["requires_same_enemy"] and link["activation"] == "unknown"
    assert not link["source"]["mechanics_verified"]


def test_named_effects_keep_unique_mechanics_and_unknown_unit():
    [effect] = _sample("unique", "[On Use] Gain 2 Unique Status")
    assert effect.mechanic == "Unique Status"
    assert effect.other_value == 2 and effect.other_value_unit == "source_value"
    assert effect.conditions_status == "unparsed"
    assert not _sample("mention", "[On Use] Deal more damage per Bleed on target")


def test_charge_on_self_and_an_ally_preserves_both_evidence_rows():
    self_effect, ally_effect = _sample("charge", '[On Use] Apply +4 Charge Count on self and 1 other "Le Noir" allied Identity that has the lowest Charge Count')
    assert (self_effect.effect_type, self_effect.recipient, self_effect.count_delta) == ("gain", "self", 4)
    assert (ally_effect.effect_type, ally_effect.recipient, ally_effect.count_delta) == ("apply", "ally", 4)
    assert self_effect.source_component_key == ally_effect.source_component_key
    assert self_effect.effect_id != ally_effect.effect_id
