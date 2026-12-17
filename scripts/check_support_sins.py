
import re
from pathlib import Path

import pandas as pd


DATA_PATH = Path("data/interim/identity_passives_extracted.csv")

SINS = [
    "Wrath",
    "Lust",
    "Sloth",
    "Gluttony",
    "Gloom",
    "Pride",
    "Envy",
]


def main():
    df = pd.read_csv(DATA_PATH).fillna("")

    found_count = 0
    examples = []

    for _, row in df.iterrows():
        text = str(row["support_passive_effect_text"])

        # Handle both literal \n and actual line breaks.
        text = text.replace("\\n", "\n")

        header = "\n".join(text.splitlines()[:8])

        matches = [
            sin
            for sin in SINS
            if re.search(
                rf"\b{sin}\b",
                header,
                flags=re.IGNORECASE,
            )
        ]

        if matches:
            found_count += 1

            if len(examples) < 10:
                examples.append(
                    (
                        row["display_name"],
                        ", ".join(matches),
                        repr(header[:150]),
                    )
                )

    print("=== Support Passive Sin Analysis ===")
    print("Всього Identity:", len(df))
    print("Знайдено назви Sin у заголовках:", found_count)
    print("Без назв Sin у заголовках:", len(df) - found_count)

    print("\nПриклади:")
    for name, sins, header in examples:
        print(f"{name} | {sins} | {header}")


if __name__ == "__main__":
    main()
