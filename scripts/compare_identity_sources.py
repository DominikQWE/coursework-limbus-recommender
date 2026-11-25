
from pathlib import Path
import re
import unicodedata

import pandas as pd


MAIN_PATH = Path("data/interim/identities_seed.csv")
EXTERNAL_PATH = Path(
    "data/external/limbusdeck/limbusdeck_identities_raw.csv"
)


def normalize_name(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(
        char for char in text
        if not unicodedata.combining(char)
    )
    text = text.casefold()
    return re.sub(r"[^a-z0-9]+", "", text)


def main():
    main_df = pd.read_csv(MAIN_PATH).fillna("")
    external_df = pd.read_csv(EXTERNAL_PATH).fillna("")

    main_df["compare_key"] = (
        main_df["display_name"].apply(normalize_name)
    )
    external_df["compare_key"] = (
        external_df["display_name"].apply(normalize_name)
    )

    main_keys = set(main_df["compare_key"])
    external_keys = set(external_df["compare_key"])

    only_external = external_df[
        ~external_df["compare_key"].isin(main_keys)
    ]

    only_main = main_df[
        ~main_df["compare_key"].isin(external_keys)
    ]

    print("=== Identity Dataset Comparison ===")
    print("Main:", len(main_df))
    print("LimbusDeck:", len(external_df))
    print("Matching normalized names:",
          len(main_keys & external_keys))

    print("\nOnly in LimbusDeck:")
    print(
        only_external[
            ["display_name", "sinner", "keyword_tags"]
        ].to_string(index=False)
    )

    print("\nOnly in main dataset:")
    print(
        only_main[
            ["display_name", "sinner", "archetype"]
        ].to_string(index=False)
    )


if __name__ == "__main__":
    main()
