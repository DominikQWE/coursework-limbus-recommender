
from pathlib import Path

from src.recommender.unified_support_parser import (
    extract_unified_support_requirement,
)


def test_simple_requirement():
    html = Path(
        "tests/fixtures/nightly_stroll.html"
    ).read_text(encoding="utf-8")

    result = extract_unified_support_requirement(
        html,
        "Nightly Stroll",
    )

    assert result is not None
    assert result["requirements"] == [
        {"sin": "Pride", "amount": 3}
    ]
    assert result["activation_type"] == "owned"
    assert result["logical_operator"] == "single"
    assert result["parse_status"] == "simple"


def test_complex_requirement():
    html = """
    <div style="padding:10px">
        <div>
            <strong>Flesh-Rending Horn Growth</strong>
        </div>

        <img alt="LcbSinGluttony.png">
        <span>×</span>
        <span>3</span>

        <img alt="LcbSinGloom.png">
        <span>×</span>
        <span>3 Owned</span>

        <br>
        <p>Support passive effect description.</p>
    </div>
    """

    result = extract_unified_support_requirement(
        html,
        "Flesh-Rending Horn Growth",
    )

    assert result is not None
    assert result["requirements"] == [
        {"sin": "Gluttony", "amount": 3},
        {"sin": "Gloom", "amount": 3},
    ]
    assert result["activation_type"] == "owned"
    assert result["logical_operator"] == "unknown"
    assert result["parse_status"] == "complex"


def test_missing_requirement():
    html = """
    <div>
        <strong>Unknown Support</strong>
        <p>Increase damage by 10%.</p>
    </div>
    """

    result = extract_unified_support_requirement(
        html,
        "Unknown Support",
    )

    assert result is None
