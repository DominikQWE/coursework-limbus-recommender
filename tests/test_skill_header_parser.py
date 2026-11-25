
import pytest

from src.recommender.skill_header_parser import parse_skill_header


@pytest.mark.parametrize(
    "text, expected",
    [
        (
            "4 + 7 Deflect 65 (65+0) Atk Weight",
            {
                "name": "Deflect",
                "base_power": 4,
                "coin_power": 7,
                "offense_level": 65,
            },
        ),
        (
            "4 + 4 End-stop Stab 65 (65+0) Atk Weight",
            {
                "name": "End-stop Stab",
                "base_power": 4,
                "coin_power": 4,
                "offense_level": 65,
            },
        ),
        (
            "6 + 2 Enjamb 65 (65+0) Atk Weight",
            {
                "name": "Enjamb",
                "base_power": 6,
                "coin_power": 2,
                "offense_level": 65,
            },
        ),
    ],
)
def test_parse_valid_skill_header(text, expected):
    assert parse_skill_header(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "Unknown skill data",
        "Deflect 65 Atk Weight",
        "4 + 7 Deflect",
    ],
)
def test_reject_invalid_skill_header(text):
    assert parse_skill_header(text) is None
