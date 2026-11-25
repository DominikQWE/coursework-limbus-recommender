"""Run with: python -m pytest tests/test_limbusdeck_parser.py -q"""
from pathlib import Path

import pytest
from src.data_import.limbusdeck_parser import parse_identity_file, parse_identity_html

FIXTURE = Path(__file__).parent / "fixtures" / "wedge_office_don_view_source.html"


def test_real_saved_view_source():
    if not FIXTURE.is_file():
        pytest.skip("Copy uploaded HTML into tests/fixtures/wedge_office_don_view_source.html")
    result = parse_identity_file(FIXTURE)
    assert result["identity_name"] == "Wedge Office Fixer Don Quixote"
    assert [s["name"] for s in result["skills"]] == ["Collision", "Gap Strike", "Speared Sweep"]
    assert [(s["base_power"], s["coin_power"], s["coin_count"], s["copies"]) for s in result["skills"]] == [
        (6, 7, 1, 3), (5, 6, 2, 2), (4, 5, 3, 1)
    ]
    assert all(s["nominal_max_check"] for s in result["skills"])
    assert result["target_standard_verified_by_page"] is False
    assert any(p["type"] == "support" for p in result["passives"])
    assert result["skills"][0]["effects_text"]


def test_not_a_detail_page_rejected():
    with pytest.raises(ValueError):
        parse_identity_html("<html><title>anything</title></html>")
