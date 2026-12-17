
from pathlib import Path

import pandas as pd


SOURCE = Path("data/interim/identities_seed.csv")
OUTPUT = Path("data/interim/identity_playability_audit.csv")

SPECIAL_PATTERNS = [
    "Early Elephants",
    "Perky Penguins",
    "Cheery Chickies",
]


def main():
    if OUTPUT.exists():
        print("=== Identity Playability Audit ===")
        print("Audit file already exists:", OUTPUT)
        print("Existing verification results were preserved.")
        print("No files were modified.")
        return

    df = pd.read_csv(SOURCE, dtype=str).fillna("")

    mask = df["display_name"].str.contains(
        "|".join(SPECIAL_PATTERNS),
        case=False,
        regex=True,
    )

    audit = df[
        ["id_code", "display_name", "sinner"]
    ].copy()

    audit["suspected_special"] = mask.map({
        True: "yes",
        False: "no",
    })

    audit["playability_status"] = "unverified"
    audit["verification_notes"] = ""
    audit["source_url"] = ""

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    audit.to_csv(
        OUTPUT,
        index=False,
        encoding="utf-8-sig",
    )

    print("=== Identity Playability Audit ===")
    print("Total:", len(audit))
    print(
        "Suspected special:",
        (audit["suspected_special"] == "yes").sum(),
    )
    print("Output:", OUTPUT)
    print("Original dataset was not modified.")


if __name__ == "__main__":
    main()
