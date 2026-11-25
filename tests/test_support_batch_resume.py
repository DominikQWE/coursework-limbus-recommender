
from unittest.mock import patch
import sys

import pandas as pd

from scripts import collect_support_requirements_batch as batch


def test_batch_saves_and_resumes(tmp_path, monkeypatch):
    source = tmp_path / "passives.csv"
    pilot = tmp_path / "pilot.csv"
    output = tmp_path / "batch.csv"
    audit = tmp_path / "audit.csv"

    source_rows = []

    for index in range(3):
        source_rows.append({
            "id_code": f"test_identity_{index}",
            "display_name": f"Test Identity {index}",
            "support_passive_name": f"Test Passive {index}",
            "support_passive_requirement": "",
            "source_url": (
                f"https://limbuscompany.wiki.gg/wiki/Test_{index}"
            ),
        })

    pd.DataFrame(source_rows).to_csv(source, index=False)

    pd.DataFrame(columns=[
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
    ]).to_csv(pilot, index=False)

    pd.DataFrame({
        "id_code": [f"test_identity_{i}" for i in range(3)],
        "playability_status": ["unverified"] * 3,
    }).to_csv(audit, index=False)

    monkeypatch.setattr(batch, "SOURCE", source)
    monkeypatch.setattr(batch, "PILOT", pilot)
    monkeypatch.setattr(batch, "OUTPUT", output)
    monkeypatch.setattr(batch, "AUDIT", audit)
    monkeypatch.setattr(batch, "REQUEST_DELAY", 0)

    def fake_collect(session, row):
        result = {
            column: ""
            for column in pd.read_csv(pilot).columns
        }

        result["id_code"] = row["id_code"]
        result["display_name"] = row["display_name"]
        result["support_passive_name"] = row[
            "support_passive_name"
        ]
        result["source_url"] = row["source_url"]
        result["collection_status"] = "parsed_simple"
        result["review_status"] = "needs_manual_review"

        return result

    # First run: collect two identities.
    with (
        patch.object(batch, "collect_one", side_effect=fake_collect)
        as mocked_collect,
        patch.object(
            sys,
            "argv",
            ["collector", "--limit", "2"],
        ),
    ):
        batch.main()
        assert mocked_collect.call_count == 2

    saved = pd.read_csv(output, dtype=str).fillna("")

    assert len(saved) == 2
    assert saved["id_code"].is_unique

    # Second run: previously collected IDs must be skipped.
    with (
        patch.object(batch, "collect_one", side_effect=fake_collect)
        as mocked_collect,
        patch.object(
            sys,
            "argv",
            ["collector", "--limit", "2"],
        ),
    ):
        batch.main()
        assert mocked_collect.call_count == 1

    final = pd.read_csv(output, dtype=str).fillna("")

    assert len(final) == 3
    assert final["id_code"].is_unique

    # Third run: nothing remains.
    pending, saved_batch = batch.build_pending_queue()

    assert pending.empty
    assert len(saved_batch) == 3
