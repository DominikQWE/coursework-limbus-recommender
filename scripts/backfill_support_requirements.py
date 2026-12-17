
from pathlib import Path

import pandas as pd

from src.recommender.support_requirement_parser import (
    extract_support_requirement_from_html,
)


SOURCE = Path("data/interim/identity_passives_extracted.csv")
HTML_FIXTURE = Path("tests/fixtures/nightly_stroll.html")
OUTPUT = Path("data/interim/support_requirement_backfill_preview.csv")

TARGET_ID = "blade_lineage_salsu_don_quixote"


def main():
    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    matches = df[df["id_code"] == TARGET_ID]

    if len(matches) != 1:
        raise ValueError(
            f"Expected exactly one target Identity, got {len(matches)}"
        )

    row = matches.iloc[0]
    old_requirement = str(row["support_passive_requirement"]).strip()

    if old_requirement:
        raise ValueError(
            "Target already has a requirement. "
            "Refusing to overwrite existing data."
        )

    html = HTML_FIXTURE.read_text(encoding="utf-8")

    parsed = extract_support_requirement_from_html(
        html,
        str(row["support_passive_name"]),
    )

    if parsed is None:
        raise ValueError("Could not parse support requirement")

    preview = pd.DataFrame([
        {
            "id_code": TARGET_ID,
            "display_name": row["display_name"],
            "support_passive_name": parsed["passive_name"],
            "old_requirement": old_requirement,
            "proposed_requirement": parsed["requirement_text"],
            "sin": parsed["sin"],
            "amount": parsed["amount"],
            "activation_type": parsed["type"],
            "review_status": "needs_manual_approval",
            "source": "tests/fixtures/nightly_stroll.html",
        }
    ])

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    preview.to_csv(OUTPUT, index=False, encoding="utf-8-sig")

    print("=== Support Requirement Backfill Preview ===")
    print(preview.to_string(index=False))
    print()
    print("Preview saved to:", OUTPUT)
    print("Original dataset was not modified.")


if __name__ == "__main__":
    main()
