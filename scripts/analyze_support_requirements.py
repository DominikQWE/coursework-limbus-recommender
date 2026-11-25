
import re
from pathlib import Path

import pandas as pd


SOURCE = Path("data/interim/identity_passives_extracted.csv")


def analyze_requirement(text: str) -> dict:
    text = str(text).replace("\\n", "\n")

    # Search only near the beginning of the passive description.
    header = "\n".join(text.splitlines()[:8])

    matches = re.findall(
        r"\b(\d+)\s*(Owned|Res)\b",
        header,
        flags=re.IGNORECASE,
    )

    if len(matches) == 1:
        amount, requirement_type = matches[0]

        return {
            "requirement_amount": int(amount),
            "requirement_type": requirement_type.lower(),
            "parse_status": "candidate_missing_sin",
        }

    if len(matches) > 1:
        return {
            "requirement_amount": None,
            "requirement_type": "",
            "parse_status": "ambiguous",
        }

    return {
        "requirement_amount": None,
        "requirement_type": "",
        "parse_status": "not_detected",
    }


def main():
    df = pd.read_csv(SOURCE).fillna("")

    results = []

    for _, row in df.iterrows():
        parsed = analyze_requirement(
            row["support_passive_effect_text"]
        )

        results.append({
            "id_code": row["id_code"],
            "display_name": row["display_name"],
            "support_passive_name": row["support_passive_name"],
            **parsed,
        })

    result_df = pd.DataFrame(results)

    print("=== Support requirement analysis ===")
    print("Total identities:", len(result_df))

    print("\nParse status:")
    print(
        result_df["parse_status"]
        .value_counts()
        .to_string()
    )

    print("\nCandidate examples:")
    print(
        result_df[
            result_df["parse_status"] == "candidate_missing_sin"
        ][
            [
                "display_name",
                "requirement_amount",
                "requirement_type",
            ]
        ]
        .head(10)
        .to_string(index=False)
    )


if __name__ == "__main__":
    main()
