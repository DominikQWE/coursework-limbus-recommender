
from src.recommender.multi_sin_requirement_parser import (
    extract_multi_sin_requirement,
)


HTML = """
<html>
<body>
<div class="support-passive">
    <div>As the Prescript Orders…</div>
    <img alt="LcbSinSloth.png">
    <span>×</span>
    <span>1</span>
    <img alt="LcbSinPride.png">
    <span>×</span>
    <span>1</span>
    <img alt="LcbSinGloom.png">
    <span>×</span>
    <span>1 Owned</span>
    <br>
    <span>Support passive effect description.</span>
</div>
</body>
</html>
"""


def test_exact_support_name():
    result = extract_multi_sin_requirement(
        HTML,
        "As the Prescript Orders…",
    )

    assert result is not None
    assert result["requirements"] == [
        {"sin": "Sloth", "amount": 1},
        {"sin": "Pride", "amount": 1},
        {"sin": "Gloom", "amount": 1},
    ]
    assert result["activation_type"] == "owned"


def test_normalized_support_name():
    result = extract_multi_sin_requirement(
        HTML,
        "As the Prescript Orders...",
    )

    assert result is not None
    assert len(result["requirements"]) == 3
    assert result["activation_type"] == "owned"
