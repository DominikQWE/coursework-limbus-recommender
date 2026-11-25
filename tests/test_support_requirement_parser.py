from pathlib import Path

from src.recommender.support_requirement_parser import (
    extract_support_requirement_from_html,
)


def test_extract_support_requirement_from_real_html():
    html_path = Path("tests/fixtures/nightly_stroll.html")
    html = html_path.read_text(encoding="utf-8")

    result = extract_support_requirement_from_html(
        html,
        "Nightly Stroll",
    )

    assert result is not None, "Парсер не знайшов умову Support Passive"

    assert result["passive_name"] == "Nightly Stroll"
    assert result["sin"] == "Pride"
    assert result["amount"] == 3
    assert result["type"] == "owned"
    assert result["requirement_text"] == "3 Pride owned"

def test_rejects_ambiguous_support_requirement():
    html = """
    <div>
        <div>Nightly Stroll</div>
        <img alt="LcbSinPride.png">
        <span>3 Owned</span>
        <img alt="LcbSinWrath.png">
        <span>5 Res</span>
    </div>
    """

    result = extract_support_requirement_from_html(
        html,
        "Nightly Stroll",
    )

    assert result is None

def test_does_not_confuse_combat_and_support_passives():
    html = """
    <div class="identity-page">
        <div class="combat-passive">
            <strong>Blade Discipline</strong>
            <img alt="LcbSinWrath.png">
            <span>5 Res</span>
        </div>

        <div class="support-passive">
            <strong>Nightly Stroll</strong>
            <img alt="LcbSinPride.png">
            <span>3 Owned</span>
        </div>
    </div>
    """

    result = extract_support_requirement_from_html(
        html,
        "Nightly Stroll",
    )

    assert result is not None
    assert result["sin"] == "Pride"
    assert result["amount"] == 3
    assert result["type"] == "owned"
