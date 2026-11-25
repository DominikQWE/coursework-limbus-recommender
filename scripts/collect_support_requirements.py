
from pathlib import Path
import time

import pandas as pd
import requests
import json

from src.recommender.unified_support_parser import (
    extract_unified_support_requirement,
)


SOURCE = Path("data/interim/identity_passives_extracted.csv")
OUTPUT = Path("data/interim/support_requirements_pilot.csv")

MAX_IDENTITIES = 5
REQUEST_DELAY = 2


def main():
    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    # Select only identities with missing requirements,
    # known passive names, and wiki.gg source URLs.
    candidates = df[
        (df["support_passive_name"].str.strip() != "")
        & (df["support_passive_requirement"].str.strip() == "")
        & (
            df["source_url"]
            .str.startswith("https://limbuscompany.wiki.gg/wiki/")
        )
    ].head(MAX_IDENTITIES)

    print("=== Support Passive Collection Pilot ===")
    print("Selected identities:", len(candidates))

    if candidates.empty:
        print("No eligible identities found.")
        return

    session = requests.Session()
    session.headers.update({
        "User-Agent": (
            "LimbusDiploma/0.1 "
            "(academic data validation)"
        )
    })

    results = []

    for index, (_, row) in enumerate(candidates.iterrows(), start=1):
        name = row["display_name"]
        passive_name = row["support_passive_name"]
        url = row["source_url"]

        print(f"\n[{index}/{len(candidates)}] {name}")
        print("Passive:", passive_name)

        result = {
            "id_code": row["id_code"],
            "display_name": name,
            "support_passive_name": passive_name,
            "source_url": url,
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
            response = session.get(url, timeout=20)
            result["http_status"] = response.status_code

            if not response.ok:
                result["collection_status"] = "http_error"
                print("HTTP error:", response.status_code)

            else:
                
                parsed = extract_unified_support_requirement(
                    response.text,
                    passive_name,
                )

                if parsed is None:
                    result["collection_status"] = "not_detected"
                    print("Requirement not detected")

                else:
                    requirements = parsed["requirements"]

                    result["requirements_json"] = json.dumps(
                        requirements,
                        ensure_ascii=False,
                    )
                    result["activation_type"] = parsed[
                        "activation_type"
                    ]
                    result["logical_operator"] = parsed[
                        "logical_operator"
                    ]
                    result["parse_status"] = parsed[
                        "parse_status"
                    ]

                    if parsed["parse_status"] == "needs_review":
                        result["collection_status"] = "needs_review"
                        result["proposed_requirement"] = ""
                        print(
                            "Conflicting parser results. "
                            "Manual review required."
                        )

                    elif parsed["parse_status"] == "simple":
                        item = requirements[0]
                        result["sin"] = item["sin"]
                        result["amount"] = item["amount"]
                        result["proposed_requirement"] = (
                            f"{item['amount']} {item['sin']} "
                            f"{parsed['activation_type']}"
                        )
                        result["collection_status"] = "parsed_simple"

                    elif parsed["parse_status"] == "complex":
                        result["proposed_requirement"] = (
                            " + ".join(
                                f"{item['amount']} {item['sin']}"
                                for item in requirements
                            )
                            + f" {parsed['activation_type']}"
                        )
                        result["collection_status"] = "parsed_complex"

                    else:
                        result["collection_status"] = "unknown_parse_status"
                        result["proposed_requirement"] = ""
                        print(
                            "Unexpected parse status:",
                            parsed["parse_status"],
                        )


                    print(
                        "Parsed:",
                        result["proposed_requirement"],
                        "|",
                        result["parse_status"],
                    )

        except requests.RequestException as error:
            result["collection_status"] = "request_error"
            print("Request error:", error)

        results.append(result)

        if index < len(candidates):
            time.sleep(REQUEST_DELAY)

    output_df = pd.DataFrame(results)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    output_df.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8-sig",
    )

    print("\n=== Collection Summary ===")
    print(
        output_df["collection_status"]
        .value_counts()
        .to_string()
    )
    print("\nOutput:", OUTPUT)
    print("Original dataset was not modified.")


if __name__ == "__main__":
    main()
