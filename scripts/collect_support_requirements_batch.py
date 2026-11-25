
import argparse
import json
import os
import time
from pathlib import Path

import pandas as pd
import requests

from src.recommender.unified_support_parser import (
    extract_unified_support_requirement,
)


SOURCE = Path("data/interim/identity_passives_extracted.csv")
PILOT = Path("data/interim/support_requirements_pilot.csv")
OUTPUT = Path("data/interim/support_requirements_batch.csv")
AUDIT = Path("data/interim/identity_playability_audit_v2.csv")

REQUEST_DELAY = 2
REQUEST_TIMEOUT = 20


def load_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str).fillna("")


def build_pending_queue() -> tuple[pd.DataFrame, pd.DataFrame]:
    source = load_csv(SOURCE)
    pilot = load_csv(PILOT)
    audit = load_csv(AUDIT)

    for name, frame in (
        ("source", source),
        ("pilot", pilot),
        ("audit", audit),
    ):
        if frame["id_code"].duplicated().any():
            raise ValueError(f"Duplicate IDs in {name}")

    if OUTPUT.exists():
        batch = load_csv(OUTPUT)

        if batch["id_code"].duplicated().any():
            raise ValueError("Duplicate IDs in batch output")

        if list(batch.columns) != list(pilot.columns):
            raise ValueError("Batch output schema mismatch")
    else:
        batch = pd.DataFrame(columns=pilot.columns)

    excluded = set(
        audit.loc[
            audit["playability_status"]
            .str.strip()
            .str.lower()
            .eq("event_only"),
            "id_code",
        ]
    )

    already_done = set(pilot["id_code"]) | set(batch["id_code"])

    eligible = source[
        source["support_passive_name"].str.strip().ne("")
        & source["support_passive_requirement"].str.strip().eq("")
        & source["source_url"].str.startswith(
            "https://limbuscompany.wiki.gg/wiki/"
        )
        & ~source["id_code"].isin(excluded)
    ].copy()

    pending = eligible[
        ~eligible["id_code"].isin(already_done)
    ].copy()

    return pending, batch


def collect_one(
    session: requests.Session,
    row: pd.Series,
) -> dict:
    result = {
        "id_code": row["id_code"],
        "display_name": row["display_name"],
        "support_passive_name": row["support_passive_name"],
        "source_url": row["source_url"],
        "sin": "",
        "amount": "",
        "activation_type": "",
        "requirements_json": "",
        "logical_operator": "",
        "parse_status": "",
        "proposed_requirement": "",
        "http_status": "",
        "collection_status": "",
        "review_status": "needs_manual_review",
    }

    try:
        response = session.get(
            row["source_url"],
            timeout=REQUEST_TIMEOUT,
        )

        result["http_status"] = response.status_code

        if not response.ok:
            result["collection_status"] = "http_error"
            return result

        parsed = extract_unified_support_requirement(
            response.text,
            row["support_passive_name"],
        )

        if parsed is None:
            result["collection_status"] = "not_detected"
            return result

        result["requirements_json"] = json.dumps(
            parsed["requirements"],
            ensure_ascii=False,
        )
        result["activation_type"] = (
            parsed.get("activation_type") or ""
        )
        result["logical_operator"] = (
            parsed.get("logical_operator") or ""
        )
        result["parse_status"] = parsed["parse_status"]

        if parsed["parse_status"] == "needs_review":
            result["collection_status"] = "needs_review"

        elif parsed["parse_status"] == "simple":
            item = parsed["requirements"][0]

            result["sin"] = item["sin"]
            result["amount"] = item["amount"]
            result["proposed_requirement"] = (
                f"{item['amount']} {item['sin']} "
                f"{result['activation_type']}"
            )
            result["collection_status"] = "parsed_simple"

        elif parsed["parse_status"] == "complex":
            result["proposed_requirement"] = (
                " + ".join(
                    f"{item['amount']} {item['sin']}"
                    for item in parsed["requirements"]
                )
                + f" {result['activation_type']}"
            )
            result["collection_status"] = "parsed_complex"

        else:
            result["collection_status"] = "unknown_parse_status"

    except requests.RequestException as error:
        result["collection_status"] = "request_error"
        print("Request error:", error)

    return result


def save_progress(batch: pd.DataFrame) -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    temporary = OUTPUT.with_suffix(".csv.tmp")

    batch.to_csv(
        temporary,
        index=False,
        encoding="utf-8-sig",
    )

    os.replace(temporary, OUTPUT)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--retry-failed", action="store_true")
    args = parser.parse_args()

    if args.limit < 1:
        raise ValueError("--limit must be positive")

    pending, batch = build_pending_queue()

    if args.retry_failed:
        retryable_statuses = {"http_error", "request_error"}

        failed_ids = set(
            batch.loc[
                batch["collection_status"].isin(retryable_statuses),
                "id_code",
            ]
        )

        source = load_csv(SOURCE)

        pending = source[
            source["id_code"].isin(failed_ids)
        ].copy()

    selected = pending.head(args.limit)

    print("=== SUPPORT REQUIREMENTS BATCH ===")
    print("Pending identities:", len(pending))
    print("Previously saved batch rows:", len(batch))
    print("Selected for this run:", len(selected))

    for _, row in selected.iterrows():
        print(
            row["id_code"],
            "|",
            row["support_passive_name"],
        )

    if args.dry_run:
        print("\nDRY RUN: no requests, no files modified")
        return

    if selected.empty:
        print("No new identities to collect.")
        return

    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "LimbusDiploma/0.1 "
            "(academic data validation)"
        )
    })

    for index, (_, row) in enumerate(selected.iterrows(), 1):
        print(
            f"\n[{index}/{len(selected)}] "
            f"{row['display_name']}"
        )

        result = collect_one(session, row)

        print("Status:", result["collection_status"])
        print("Requirement:", result["proposed_requirement"])

        # Replace a previous failed result instead of
        # creating another row for the same identity.
        batch = batch[
            batch["id_code"] != result["id_code"]
        ].copy()

        batch = pd.concat(
            [batch, pd.DataFrame([result])],
            ignore_index=True,
        )

        if batch["id_code"].duplicated().any():
            raise RuntimeError(
                "Duplicate IDs detected before saving"
            )

        save_progress(batch)

        print("Saved rows:", len(batch))

        if index < len(selected):
            time.sleep(REQUEST_DELAY)

    print("\n=== BATCH COMPLETE ===")
    print("Saved batch rows:", len(batch))
    print("Output:", OUTPUT)


if __name__ == "__main__":
    main()
