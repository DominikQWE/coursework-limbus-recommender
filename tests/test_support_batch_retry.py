
import sys
from unittest.mock import patch

import pandas as pd

from scripts import collect_support_requirements_batch as batch


COLUMNS = [
    "id_code",
    "display_name",
    "support_passive_name",
    "source_url",
    "sin",
    "amount",
    "activation_type",
    "requirements_json",
    "logical_operator",
    "parse_status",
    "proposed_requirement",
    "http_status",
    "collection_status",
    "review_status",
]


def test_retry_replaces_failed_record(tmp_path, monkeypatch):
    source = tmp_path / "passives.csv"
    pilot = tmp_path / "pilot.csv"
    output = tmp_path / "batch.csv"
    audit = tmp_path / "audit.csv"

    identity_id = "test_retry_identity"

    pd.DataFrame([{
        "id_code": identity_id,
        "display_name": "Test Retry Identity",
        "support_passive_name": "Test Support",
        "support_passive_requirement": "",
        "source_url": "https://limbuscompany.wiki.gg/wiki/Test",
    }]).to_csv(source, index=False)

    pd.DataFrame(columns=COLUMNS).to_csv(pilot, index=False)

    pd.DataFrame([{
        "id_code": identity_id,
        "playability_status": "unverified",
    }]).to_csv(audit, index=False)

    monkeypatch.setattr(batch, "SOURCE", source)
    monkeypatch.setattr(batch, "PILOT", pilot)
    monkeypatch.setattr(batch, "OUTPUT", output)
    monkeypatch.setattr(batch, "AUDIT", audit)
    monkeypatch.setattr(batch, "REQUEST_DELAY", 0)

    def make_result(row, status):
        result = {column: "" for column in COLUMNS}

        result["id_code"] = row["id_code"]
        result["display_name"] = row["display_name"]
        result["support_passive_name"] = row[
            "support_passive_name"
        ]
        result["source_url"] = row["source_url"]
        result["collection_status"] = status
        result["review_status"] = "needs_manual_review"

        if status == "parsed_simple":
            result["sin"] = "Lust"
            result["amount"] = "3"
            result["activation_type"] = "owned"
            result["parse_status"] = "simple"
            result["requirements_json"] = (
                '[{"sin": "Lust", "amount": 3}]'
            )
            result["proposed_requirement"] = "3 Lust owned"
            result["http_status"] = "200"

        return result

    # First run: simulate a failed network request.
    with (
        patch.object(
            batch,
            "collect_one",
            side_effect=lambda session, row: make_result(
                row, "request_error"
            ),
        ),
        patch.object(
            sys,
            "argv",
            ["collector", "--limit", "1"],
        ),
    ):
        batch.main()

    failed = pd.read_csv(output, dtype=str).fillna("")

    assert len(failed) == 1
    assert failed.iloc[0]["collection_status"] == "request_error"

    # Second run: retry and simulate successful parsing.
    with (
        patch.object(
            batch,
            "collect_one",
            side_effect=lambda session, row: make_result(
                row, "parsed_simple"
            ),
        ) as mocked_collect,
        patch.object(
            sys,
            "argv",
            ["collector", "--retry-failed", "--limit", "1"],
        ),
    ):
        batch.main()
        assert mocked_collect.call_count == 1

    recovered = pd.read_csv(output, dtype=str).fillna("")

    assert len(recovered) == 1
    assert recovered["id_code"].is_unique

    row = recovered.iloc[0]

    assert row["id_code"] == identity_id
    assert row["collection_status"] == "parsed_simple"
    assert row["proposed_requirement"] == "3 Lust owned"

    # The recovered identity must not reappear in the retry queue.
    with (
        patch.object(
            batch,
            "collect_one",
        ) as mocked_collect,
        patch.object(
            sys,
            "argv",
            ["collector", "--retry-failed", "--limit", "1"],
        ),
    ):
        batch.main()
        mocked_collect.assert_not_called()
