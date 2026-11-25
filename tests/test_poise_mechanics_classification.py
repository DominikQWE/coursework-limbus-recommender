
from scripts.build_poise_mechanics_candidates import classify


def test_poise_count_is_not_general_gain_or_threshold():
    roles = set(classify("Gain +3 Poise Count"))

    assert "count_gain_candidate" in roles
    assert "poise_gain_candidate" not in roles
    assert "threshold_condition_candidate" not in roles


def test_poise_threshold_and_coin_power():
    roles = set(classify("At 5+ Poise, Coin Power +1"))

    assert "threshold_condition_candidate" in roles
    assert "conditional_damage_or_power_candidate" in roles


def test_defeated_allies_are_not_poise_transfer():
    text = (
        "When 3 or more other Blade Lineage allies are defeated: "
        "When gaining Poise Potency/Count using own Skills, "
        "gain 1 more of each"
    )

    roles = set(classify(text))

    assert "ally_transfer_candidate" not in roles


def test_actual_ally_transfer():
    text = (
        "Give 1 Poise Potency and +1 Poise Count "
        "to 2 other Blade Lineage allies"
    )

    roles = set(classify(text))

    assert "ally_transfer_candidate" in roles


def test_poise_gain_without_count():
    roles = set(classify("Gain 5 Poise"))

    assert "poise_gain_candidate" in roles
    assert "count_gain_candidate" not in roles


def test_direct_ally_poise_application():
    text = (
        "To 1 ally that has the least Poise Potency, "
        "apply 2 Poise"
    )
    roles = set(classify(text))
    assert "ally_poise_application" in roles


def test_direct_ally_count_application():
    text = (
        "To 2 allies that have the least Poise Count, "
        "apply +2 Poise Count"
    )
    roles = set(classify(text))
    assert "ally_poise_count_application" in roles


def test_ally_gain_amplification():
    text = (
        "1 ally gains +1 more Poise Count "
        "from Skill effects"
    )
    roles = set(classify(text))
    assert "ally_poise_gain_amplification" in roles


def test_self_gain_from_ally_event():
    text = (
        "Whenever an ally other than this unit gains "
        "Poise Count, this unit gains +1 Poise Count"
    )
    roles = set(classify(text))
    assert "self_poise_gain_from_ally_event" in roles


def test_defeated_allies_not_application():
    text = (
        "When 3 other allies are defeated, "
        "this unit gains 1 more Poise"
    )
    roles = set(classify(text))
    assert "ally_poise_application" not in roles
    assert "ally_poise_count_application" not in roles

def test_ishmael_harpoon_ally_poise():
    text = (
        "If target is Staggered or defeated, "
        "(1+(highest A-Reson./2)) allies with the least SP "
        "heal 10 SP, gain 2 Poise, and gain +4 Poise Count"
    )

    roles = set(classify(text))

    assert "ally_poise_application" in roles
    assert "ally_poise_count_application" in roles


def test_ishmael_captain_of_pequod():
    text = (
        "2 other allies with the least SP "
        "heal 7 SP and gain 4 Poise"
    )

    roles = set(classify(text))

    assert "ally_poise_application" in roles


def test_ishmael_captains_orders():
    text = (
        "1 ally with the highest SP gains 2 Poise "
        "and +2 Poise Count when the target is defeated"
    )

    roles = set(classify(text))

    assert "ally_poise_application" in roles
    assert "ally_poise_count_application" in roles


def test_heathcliff_spotter():
    text = (
        "1 ally that has the least Ammo gains +2 Poise Count "
        "when using a Skill that consumes Ammo"
    )

    roles = set(classify(text))

    assert "ally_poise_count_application" in roles


def test_ryoshu_masters_tutelage():
    text = (
        "When the ally with the earliest Deployment order "
        "uses a Base Skill, the said ally gains 2 Poise Potency"
    )

    roles = set(classify(text))

    assert "ally_poise_application" in roles


def test_ally_reference_without_transfer():
    text = (
        "When 3 or more other allies are defeated, "
        "gain 1 more Poise"
    )

    roles = set(classify(text))

    assert "ally_poise_application" not in roles
    assert "ally_poise_count_application" not in roles
