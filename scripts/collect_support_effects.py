
import argparse
import os
import time
from pathlib import Path

import pandas as pd
import requests

from src.recommender.support_effect_parser import (
    extract_support_effect,
)


SOURCE = Path(
    "data/interim/support_requirements_merged.csv"
)

OUTPUT = Path(
    "data/interim/support_effects_collected.csv"
)

COLUMNS = [
    "id_code",
    "display_name",
    "support_passive_name",
    "source_url",
    "uptie_tier",
    "support_effect_text",
    "collection_status",
    "http_status",
    "error_message",
    "review_status",
]


def save_atomic(df: pd.DataFrame) -> None:
    OUTPUT.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    temporary = OUTPUT.with_suffix(".csv.tmp")

    df.to_csv(
        temporary,
        index=False,
        encoding="utf-8-sig",
    )

    os.replace(temporary, OUTPUT)


def main() -> None:
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--limit",
        type=int,
        default=10,
    )

    parser.add_argument(
        "--delay",
        type=float,
        default=1.0,
    )

    args = parser.parse_args()

    if args.limit <= 0:
        raise ValueError(
            "--limit must be positive"
        )

    if args.delay < 0:
        raise ValueError(
            "--delay cannot be negative"
        )

    source = pd.read_csv(
        SOURCE,
        dtype=str,
    ).fillna("")

    source = source[
        source["playability_status"]
        .str.strip()
        .str.lower()
        .ne("event_only")
    ].copy()

    assert len(source) == 175
    assert source["id_code"].is_unique

    if OUTPUT.exists():
        existing = pd.read_csv(
            OUTPUT,
            dtype=str,
        ).fillna("")

        assert set(existing.columns) == set(COLUMNS)
        assert existing["id_code"].is_unique

        records = {
            row["id_code"]: row
            for row in existing.to_dict("records")
        }

    else:
        records = {}

    session = requests.Session()

    session.headers["User-Agent"] = (
        "LimbusDiploma/0.1 "
        "(academic support passive research)"
    )

    processed = 0

    print("=== SUPPORT EFFECT COLLECTION ===")
    print("Eligible identities:", len(source))
    print("Existing records:", len(records))
    print("Limit:", args.limit)

    for _, row in source.iterrows():
        identity_id = row["id_code"]

        previous = records.get(identity_id)

        if (
            previous is not None
            and previous.get("collection_status")
            == "extracted"
        ):
            continue

        if processed >= args.limit:
            break

        url = row["source_url"].strip()
        name = row["support_passive_name"].strip()

        result = {
            "id_code": identity_id,
            "display_name": row["display_name"],
            "support_passive_name": name,
            "source_url": url,
            "uptie_tier": "",
            "support_effect_text": "",
            "collection_status": "",
            "http_status": "",
            "error_message": "",
            "review_status": "pending",
        }

        print(
            f"\n[{processed + 1}/{args.limit}]",
            identity_id,
        )

        if not url or not name:
            result["collection_status"] = (
                "missing_source_data"
            )

        else:
            try:
                response = session.get(
                    url,
                    timeout=25,
                )

                result["http_status"] = str(
                    response.status_code
                )

                response.raise_for_status()

                extracted = extract_support_effect(
                    response.text,
                    name,
                )

                result["collection_status"] = (
                    extracted["status"]
                )

                result["support_effect_text"] = (
                    extracted.get(
                        "effect_text",
                        "",
                    )
                )

                result["uptie_tier"] = str(
                    extracted.get(
                        "uptie_tier",
                        "",
                    )
                )

            except requests.RequestException as error:
                result["collection_status"] = (
                    "request_error"
                )

                result["error_message"] = str(
                    error
                )[:500]

        records[identity_id] = result

        output = pd.DataFrame(
            list(records.values()),
            columns=COLUMNS,
        )

        save_atomic(output)

        processed += 1

        print(
            "Status:",
            result["collection_status"],
        )

        print(
            "Text length:",
            len(result["support_effect_text"]),
        )

        if processed < args.limit:
            time.sleep(args.delay)

    final = pd.DataFrame(
        list(records.values()),
        columns=COLUMNS,
    )

    print("\n=== COLLECTION SUMMARY ===")
    print("Newly processed:", processed)
    print("Saved records:", len(final))

    if not final.empty:
        print(
            final["collection_status"]
            .value_counts()
            .to_string()
        )

    print("Output:", OUTPUT)


if __name__ == "__main__":
    main()
