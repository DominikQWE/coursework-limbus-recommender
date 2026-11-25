"""Offline regression tests for the LimbusDeck battle E.G.O HTML parser.

Fixture is deliberately a minimal structural HTML sample based on the inspected
Hollow Faust page. These tests do not verify live game data or Threadspin IV.
"""

from __future__ import annotations

import hashlib

from src.data_import.limbusdeck_ego_parser import parse_ego_html


def _coin_stat(base: int, coin_power: int, count: int, maximum: int) -> str:
    icons = "".join('<svg class="lucide lucide-coins"></svg>' for _ in range(count))
    sign = f"+{coin_power}" if coin_power >= 0 else str(coin_power)
    return (
        '<div class="stats">'
        f'<div><p>Base Power</p><p>{base}</p></div>+'
        f'<div><p>Coin</p><div>{icons}<span>x{sign}</span></div></div>='
        f'<div><p>Max</p><p>{maximum}</p></div>'
        '</div>'
    )


def _hollow_faust_html(*, corruption: bool = False) -> str:
    corrosion_max = 8 if corruption else 7
    return f'''<!doctype html><html><body>
    <section id="hero"><h1>Hollow Faust</h1>
      <h2>Stats</h2><p>Sanity 15 / 30</p>
      <h2>Cost</h2><p>Gloom \u00d7 2 Pride \u00d7 4 Envy \u00d7 2</p>
      <h2>Resistance</h2><p>
        Wrath Fatal Lust Normal Sloth Normal Gluttony Fatal
        Gloom Endured Pride Ineffective Envy Ineffective
      </p>
    </section>
    <section id="skills"><h2>Skills</h2>
      <button role="tab" aria-selected="true" aria-controls="main">Le Trou</button>
      <button role="tab" aria-selected="false" aria-controls="alt">Boucher un trou</button>
      <div role="tabpanel" id="main" data-state="active">
        <h3>Le Trou</h3>
        {_coin_stat(6, 5, 1, 11)}
        <p>Gain Poise. Ashen Bullet. Coin wording in an effect must not be counted.</p>
        <svg class="lucide lucide-coins"></svg>
      </div>
      <div role="tabpanel" id="alt" data-state="inactive" hidden></div>
    </section>
    <section id="corrosion"><h2>Corrosion Skill</h2><h3>Hollow</h3>
      {_coin_stat(16, -3, 3, corrosion_max)}
      <p>Unbreakable Coin. Sinking Count.</p>
    </section>
    <section id="passive"><h2>Passive</h2><h3>Le Trou de Vidange</h3>
      <p class="text-sm whitespace-pre-line">Gain Ashen Bullet and Charge Count.</p>
    </section>
    </body></html>'''


def test_hollow_faust_core_fields():
    data = parse_ego_html(_hollow_faust_html())
    assert data["display_name"] == "Hollow Faust"
    assert data["awakening"]["name"] == "Le Trou"
    assert data["corrosion"]["name"] == "Hollow"
    assert data["passive"]["name"] == "Le Trou de Vidange"
    assert "Ashen Bullet" in data["passive"]["description_raw"]


def test_power_and_coin_counts_are_scoped_to_stat_cell():
    data = parse_ego_html(_hollow_faust_html())
    aw = data["awakening"]["numeric"]
    co = data["corrosion"]["numeric"]
    assert (aw["base_power"], aw["coin_power"], aw["coin_count"]) == (6, 5, 1)
    assert (aw["max_power_displayed"], aw["max_power_calculated"]) == (11, 11)
    assert (co["base_power"], co["coin_power"], co["coin_count"]) == (16, -3, 3)
    assert (co["max_power_displayed"], co["max_power_calculated"]) == (7, 7)
    assert aw["power_formula_matches_display"] is True
    assert co["power_formula_matches_display"] is True


def test_resources_sanity_and_all_resistances():
    data = parse_ego_html(_hollow_faust_html())
    assert data["resource_cost"] == {"gloom": 2, "pride": 4, "envy": 2}
    assert data["sanity_display"]["first_value"] == 15
    assert data["sanity_display"]["second_value"] == 30
    assert data["sanity_display"]["semantic_interpretation_verified"] is False
    assert data["resistance_display"] == {
        "wrath": "Fatal", "lust": "Normal", "sloth": "Normal",
        "gluttony": "Fatal", "gloom": "Endured",
        "pride": "Ineffective", "envy": "Ineffective",
    }


def test_unrendered_alternative_is_not_silently_lost():
    data = parse_ego_html(_hollow_faust_html())
    assert len(data["alternative_skills"]) == 1
    alt = data["alternative_skills"][0]
    assert alt["name"] == "Boucher un trou"
    assert alt["description_raw"] is None
    assert alt["numeric"] is None
    assert alt["extraction_status"] == "pending_review"
    assert "alternative_skill_not_rendered:Boucher un trou" in data["extraction_warnings"]


def test_missing_sections_and_values_are_reported():
    data = parse_ego_html('<html><body><h1>Incomplete E.G.O</h1></body></html>')
    assert data["display_name"] == "Incomplete E.G.O"
    for section in ("hero", "skills", "corrosion", "passive"):
        assert f"missing_section:{section}" in data["extraction_warnings"]
    assert data["awakening"]["numeric"] is None
    assert data["corrosion"]["numeric"] is None
    assert data["resource_cost"] == {}
    assert data["sanity_display"] is None
    assert data["resistance_display"] == {}


def test_power_mismatch_flagged_not_corrected():
    data = parse_ego_html(_hollow_faust_html(corruption=True))
    co = data["corrosion"]["numeric"]
    assert co["max_power_displayed"] == 8
    assert co["max_power_calculated"] == 7
    assert co["power_formula_matches_display"] is False
    assert "corrosion_power_inconsistent" in data["extraction_warnings"]


def test_provenance_and_standard_remain_unverified():
    html = _hollow_faust_html().encode("utf-8")
    url = "https://limbusdeck.com/en/database/egos/hollow-faust"
    data = parse_ego_html(html, source_url=url)
    assert data["source_url"] == url
    assert data["source_html_sha256"] == hashlib.sha256(html).hexdigest()
    assert data["source_standard"]["target_threadspin"] == 4
    assert data["source_standard"]["source_threadspin"] is None
    assert data["source_standard"]["threadspin_iv_verified"] is False
    assert data["mechanics_verified"] is False
