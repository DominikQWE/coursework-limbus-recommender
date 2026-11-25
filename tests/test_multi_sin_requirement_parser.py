
from src.recommender.multi_sin_requirement_parser import (
    extract_multi_sin_requirement,
)


def test_extracts_two_sin_requirements():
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

        <div>
            Effect description
            <img alt="LcbSinWrath.png">
            <span>5 Res</span>
        </div>
    </div>
    """

    result = extract_multi_sin_requirement(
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


def test_returns_none_when_no_requirement():
    html = """
    <div>
        <strong>Support Passive</strong>
        <p>Increase damage by 10%.</p>
    </div>
    """

    result = extract_multi_sin_requirement(
        html,
        "Support Passive",
    )

    assert result is None
