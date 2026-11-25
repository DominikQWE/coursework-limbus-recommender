
from src.recommender.support_effect_parser import (
    extract_support_effect,
)


def make_html(
    name="Example Support",
    effect="Heal 5 HP",
):
    return f"""
    <div id="mw-content-text">
      <div>
        <div><b>Support Passive</b></div>

        <div
          class="mw-collapsible"
          id="mw-customcollapsible-ut4"
        >
          <div>{name}</div>
          <div>× 3 Res</div>
          <div>{effect}</div>
        </div>

        <div
          class="mw-collapsible"
          id="mw-customcollapsible-ut3"
        >
          <div>Old effect</div>
        </div>
      </div>
    </div>
    """


def test_extracts_uptie4():
    result = extract_support_effect(
        make_html(),
        "Example Support",
    )

    assert result["status"] == "extracted"
    assert result["uptie_tier"] == 4
    assert "Heal 5 HP" in result["effect_text"]
    assert "Old effect" not in result["effect_text"]


def test_missing_heading():
    result = extract_support_effect(
        '<div id="mw-content-text"></div>',
        "Example Support",
    )

    assert result["status"] == "ambiguous_heading"


def test_missing_uptie4():
    html = """
    <div id="mw-content-text">
      <div><b>Support Passive</b></div>
      <div id="mw-customcollapsible-ut3">
        Example Support
      </div>
    </div>
    """

    result = extract_support_effect(
        html,
        "Example Support",
    )

    assert result["status"] == "uptie4_not_found"


def test_name_mismatch():
    result = extract_support_effect(
        make_html(),
        "Different Passive",
    )

    assert result["status"] == "name_mismatch"


def test_empty_html():
    result = extract_support_effect(
        "",
        "Example Support",
    )

    assert result["status"] == "invalid_input"


def test_locked_uptie():
    result = extract_support_effect(
        make_html(
            effect="Locked until Tier 4"
        ),
        "Example Support",
    )

    assert result["status"] == "locked"
