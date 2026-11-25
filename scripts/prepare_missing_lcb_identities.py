
from pathlib import Path

import pandas as pd
import re
import unicodedata


MAIN_PATH = Path("data/interim/identities_seed.csv")
EXTERNAL_PATH = Path(
    "data/external/limbusdeck/limbusdeck_identities_raw.csv"
)
OUTPUT_PATH = Path(
    "data/interim/missing_lcb_identities_preview.csv"
)


def make_id_code(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)

    ascii_name = "".join(
        char for char in normalized
        if not unicodedata.combining(char)
    )

    return re.sub(
        r"[^a-z0-9]+",
        "_",
        ascii_name.casefold()
    ).strip("_")


def main():
    main_df = pd.read_csv(MAIN_PATH, dtype=str).fillna("")
    external_df = pd.read_csv(EXTERNAL_PATH, dtype=str).fillna("")

    lcb = external_df[
        external_df["display_name"].str.startswith("LCB Sinner ")
    ].copy()

    # Normalize sinner names to match the main dataset.
    sinner_map = {
        "YiSang": "Yi Sang",
        "DonQuixote": "Don Quixote",
        "Ryoshu": "Ryoshu",
    }

    lcb["sinner"] = lcb["sinner"].replace(sinner_map)

    existing_names = set(
        main_df["display_name"].str.casefold().str.strip()
    )

    missing = lcb[
        ~lcb["display_name"].str.casefold().str.strip().isin(
            existing_names
        )
    ].copy()

    missing["id_code"] = missing["display_name"].apply(
    make_id_code
)

    missing["data_status"] = "incomplete"
    missing["playability_status"] = "needs_verification"
    missing["import_action"] = "review_before_merge"

    columns = [
        "id_code",
        "display_name",
        "sinner",
        "rarity_stars",
        "keyword_tags",
        "data_status",
        "playability_status",
        "import_action",
    ]

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)

    missing[columns].to_csv(
        OUTPUT_PATH,
        index=False,
        encoding="utf-8-sig",
    )

    print("=== Missing LCB Identity Preview ===")
    print("LCB identities in external source:", len(lcb))
    print("Candidates missing from main:", len(missing))
    print()
    print(missing[columns].to_string(index=False))
    print()
    print("Saved:", OUTPUT_PATH)
    print("Original datasets were not modified.")


if __name__ == "__main__":
    main()
