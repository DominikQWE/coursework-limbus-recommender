
from pathlib import Path

import pandas as pd
import requests
from bs4 import BeautifulSoup


DATA_PATH = Path("data/interim/identity_passives_extracted.csv")

IDENTITY_ID = "blade_lineage_salsu_don_quixote"


def main():
    df = pd.read_csv(DATA_PATH).fillna("")

    matched = df[df["id_code"] == IDENTITY_ID]

    if matched.empty:
        print("Identity не знайдено.")
        return

    row = matched.iloc[0]
    url = str(row["source_url"]).strip()

    print("Identity:", row["display_name"])
    print("Support Passive:", row["support_passive_name"])
    print("Source URL:", url)

    if not url.startswith(("http://", "https://")):
        print("Немає коректної адреси джерела.")
        return

    try:
        response = requests.get(
            url,
            timeout=20,
            headers={
                "User-Agent": "Mozilla/5.0"
            },
        )
        response.raise_for_status()
    except requests.RequestException as error:
        print("Помилка завантаження:", error)
        return

    soup = BeautifulSoup(response.text, "html.parser")

    passive_name = str(row["support_passive_name"]).strip()

    matches = soup.find_all(
        string=lambda value: (
            value is not None
            and passive_name.lower() in str(value).lower()
        )
    )

    print("Знайдено текстових збігів:", len(matches))

    for match in matches[:3]:
        parent = match.parent

        print("\n=== HTML fragment ===")
        print(str(parent.parent)[:3500])


if __name__ == "__main__":
    main()
