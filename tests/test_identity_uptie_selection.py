
from bs4 import BeautifulSoup

from scripts.import_identities_from_web import (
    _select_uptie4_panel,
    _parse_attack_skill_panel,
)


def test_selects_only_uptie4():
    html = """
    <article id="Skill_1-0">
        <div id="mw-customcollapsible-ut4">
            Uptie IV skill
        </div>
        <div id="mw-customcollapsible-ut3">
            Uptie III skill
        </div>
    </article>
    """

    soup = BeautifulSoup(html, "html.parser")
    panel = _select_uptie4_panel(soup, "Skill_1-0")

    assert panel is not None
    assert "Uptie IV skill" in panel.get_text()
    assert "Uptie III skill" not in panel.get_text()


def test_missing_uptie4_returns_none():
    html = """
    <article id="Skill_1-0">
        <div id="mw-customcollapsible-ut3">
            Uptie III skill
        </div>
    </article>
    """

    soup = BeautifulSoup(html, "html.parser")

    assert _select_uptie4_panel(soup, "Skill_1-0") is None


def test_attack_parser_does_not_use_lower_uptie():
    html = """
    <article id="Skill_1-0">
        <div id="mw-customcollapsible-ut3">
            2 + 3 Old Skill 65 (65+0) Atk Weight
        </div>
    </article>
    """

    soup = BeautifulSoup(html, "html.parser")

    result = _parse_attack_skill_panel("Skill_1-0", soup)

    assert result["name"] == ""
    assert result["coin_power"] == ""
    assert result["base_power"] == "UNKNOWN_FROM_SOURCE"
