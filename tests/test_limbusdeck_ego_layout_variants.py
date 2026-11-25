"""Offline regression tests for LimbusDeck E.G.O page layout variants.

HTML fixtures reproduce the relevant structures observed in the user's
step-565 output; they are NOT original downloaded pages or in-game verification.
No network calls and no writes to project datasets.
"""

from __future__ import annotations

from src.data_import.limbusdeck_ego_parser import parse_ego_html


RESISTANCES = (
    "Wrath Normal Lust Fatal Sloth Normal Gluttony Fatal "
    "Gloom Normal Pride Normal Envy Endured"
)


def _numeric(base: int, power: int, count: int, maximum: int) -> str:
    icons = '<svg class="lucide lucide-coins"></svg>' * count
    sign = f"+{power}" if power >= 0 else str(power)
    return (
        '<div class="stats">'
        f'<div><p>Base Power</p><p>{base}</p></div>+'
        f'<div><p>Coin</p><div>{icons}<span>x{sign}</span></div></div>='
        f'<div><p>Max</p><p>{maximum}</p></div>'
        '</div>'
    )


def _hero(name: str, sanity: str, costs: str) -> str:
    return (
        f'<section id="hero"><h1>{name}</h1>'
        f'<h2>Stats</h2><p>Sanity {sanity}</p>'
        f'<h2>Cost</h2><p>{costs}</p>'
        f'<h2>Resistance</h2><p>{RESISTANCES}</p></section>'
    )


def _bodysack_html() -> str:
    return (
        '<html><body>'
        + _hero("Bodysack Heathcliff", "10", "Lust \u00d7 2 Envy \u00d7 2")
        + '<section id="skills"><h2>Skills</h2><h3>Bodysack</h3>'
        + _numeric(15, 9, 1, 24)
        + '<p>[On Hit] Gain 3 Haste.</p></section>'
        + '<section id="passive"><h2>Passive</h2><h3>Vying Spirit</h3>'
        + '<p class="whitespace-pre-line">Gain Attack Power Up.</p></section>'
        + '</body></html>'
    )


def _aedd_html() -> str:
    return (
        '<html><body>'
        + _hero("AEDD Gregor", "20 / 40", "Gloom \u00d7 3 Envy \u00d7 3")
        + '<section id="skills"><h2>Skills</h2><h3>AEDD</h3>'
        + _numeric(22, 5, 1, 27)
        + '<p>Gain Charge Count.</p></section>'
        + '<section id="corrosion"><h2>Corrosion Skill</h2><h3>AEDD</h3>'
        + _numeric(24, 7, 1, 31)
        + '<p>Inflict Spark Discharge.</p></section>'
        + '<section id="passive"><h2>Passive</h2><h3>Alternating Discharge</h3>'
        + '<p class="whitespace-pre-line">Charge effects.</p></section>'
        + '</body></html>'
    )


def test_bodysack_awakening_is_not_lost_without_tabs():
    parsed = parse_ego_html(_bodysack_html())
    assert parsed["display_name"] == "Bodysack Heathcliff"
    assert parsed["awakening"]["name"] == "Bodysack"
    assert parsed["awakening"]["numeric"]["coin_count"] == 1
    assert parsed["awakening"]["numeric"]["power_formula_matches_display"] is True
    assert "missing_active_awakening_panel" not in parsed["extraction_warnings"]


def test_bodysack_absent_corrosion_is_explicit_not_fabricated():
    parsed = parse_ego_html(_bodysack_html())
    assert parsed["corrosion"]["name"] is None
    assert parsed["corrosion"]["numeric"] is None
    assert parsed["corrosion"]["extraction_status"] == "absent_in_source"
    assert "missing_section:corrosion" in parsed["extraction_warnings"]
    assert "corrosion_numeric_missing" not in parsed["extraction_warnings"]


def test_bodysack_single_sanity_value_is_preserved():
    parsed = parse_ego_html(_bodysack_html())
    assert parsed["sanity_display"]["first_value"] == 10
    assert parsed["sanity_display"]["second_value"] is None
    assert parsed["sanity_display"]["semantic_interpretation_verified"] is False
    assert "sanity_missing" not in parsed["extraction_warnings"]
    assert parsed["resource_cost"] == {"lust": 2, "envy": 2}
    assert len(parsed["resistance_display"]) == 7


def test_aedd_direct_awakening_and_corrosion_both_parse():
    parsed = parse_ego_html(_aedd_html())
    assert parsed["awakening"]["name"] == "AEDD"
    assert parsed["corrosion"]["name"] == "AEDD"
    aw = parsed["awakening"]["numeric"]
    co = parsed["corrosion"]["numeric"]
    assert (aw["base_power"], aw["coin_power"], aw["coin_count"], aw["max_power_displayed"]) == (22, 5, 1, 27)
    assert (co["base_power"], co["coin_power"], co["coin_count"], co["max_power_displayed"]) == (24, 7, 1, 31)
    assert aw["power_formula_matches_display"] is True
    assert co["power_formula_matches_display"] is True
    assert parsed["alternative_skills"] == []


def test_source_standard_remains_unverified_for_both_layouts():
    for html in (_bodysack_html(), _aedd_html()):
        parsed = parse_ego_html(html)
        assert parsed["source_standard"]["target_threadspin"] == 4
        assert parsed["source_standard"]["source_threadspin"] is None
        assert parsed["source_standard"]["threadspin_iv_verified"] is False
        assert parsed["mechanics_verified"] is False
