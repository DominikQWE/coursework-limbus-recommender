
from unittest.mock import Mock, patch

import pandas as pd

from scripts import collect_support_requirements as collector


def test_conflicting_requirement_requires_manual_review(
    tmp_path,
    monkeypatch,
):
    source = tmp_path / "passives.csv"
    output = tmp_path / "requirements.csv"

    pd.DataFrame([
        {
            "id_code": "test_identity",
            "display_name": "Test Identity",
            "support_passive_name": "Test Passive",
            "support_passive_requirement": "",
            "source_url": (
                "https://limbuscompany.wiki.gg/wiki/Test"
            ),
        }
    ]).to_csv(source, index=False)

    monkeypatch.setattr(collector, "SOURCE", source)
    monkeypatch.setattr(collector, "OUTPUT", output)

    response = Mock()
    response.ok = True
    response.status_code = 200
    response.text = "<html></html>"

    parsed = {
        "requirements": [
            {"sin": "Wrath", "amount": 2},
            {"sin": "Lust", "amount": 3},
        ],
        "activation_type": "owned",
        "logical_operator": "unknown",
        "parse_status": "needs_review",
    }

    with (
        patch.object(
            collector.requests.Session,
            "get",
            return_value=response,
        ),
        patch.object(
            collector,
            "extract_unified_support_requirement",
            return_value=parsed,
        ),
    ):
        collector.main()

    result = pd.read_csv(output, dtype=str).fillna("")

    assert len(result) == 1

    row = result.iloc[0]

    assert row["parse_status"] == "needs_review"
    assert row["collection_status"] == "needs_review"
    assert row["review_status"] == "needs_manual_review"

    # Conflicting requirements must not be proposed as valid.
    assert row["proposed_requirement"] == ""

    # Keep the extracted evidence for manual review.
    assert row["requirements_json"] != ""
