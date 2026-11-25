
import csv
from pathlib import Path
from urllib.parse import quote

from scripts.import_identities_from_web import (
    parse_identity_page,
    build_seed_row,
    _load_template_columns,
)

ROOT = Path(__file__).resolve().parents[1]

OUTPUT = ROOT / "data" / "interim" / "lcb_identities_level65_uptie4.csv"

SINNERS = [
    "Yi Sang",
    "Faust",
    "Don Quixote",
    "Ryoshu",
    "Meursault",
    "Hong Lu",
    "Heathcliff",
    "Ishmael",
    "Rodion",
    "Sinclair",
    "Outis",
    "Gregor",
]


def main():
    if OUTPUT.exists():
        raise FileExistsError(
            f"Output already exists: {OUTPUT}. "
            "Refusing to overwrite."
        )

    columns = _load_template_columns()
    rows = []

    for sinner in SINNERS:
        title = f"LCB Sinner {sinner}"
        url = (
            "https://limbuscompany.wiki.gg/wiki/"
            + quote(title.replace(" ", "_"))
        )

        parsed = parse_identity_page(url)

        if parsed.get("_http_status") != "200":
            raise RuntimeError(f"HTTP failure: {title}")

        if parsed.get("identity_level") != "65":
            raise RuntimeError(f"Wrong level: {title}")

        if parsed.get("uptie_tier") != "4":
            raise RuntimeError(f"Wrong Uptie: {title}")

        if parsed.get("sinner") != sinner:
            raise RuntimeError(f"Sinner mismatch: {title}")

        if parsed.get("_import_status") != "parsed":
            raise RuntimeError(f"Incomplete import: {title}")

        row = build_seed_row(
            parsed,
            columns,
            parser_version="lcb_level65_uptie4_preview",
            bulk_import=False,
        )

        rows.append(row)
        print(f"OK: {title}")

    id_codes = [row["id_code"] for row in rows]

    if len(rows) != 12 or len(set(id_codes)) != 12:
        raise RuntimeError("Expected exactly 12 unique rows")

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)

    with OUTPUT.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

    print(f"\nExported {len(rows)} identities")
    print(f"Output: {OUTPUT}")
    print("All rows remain is_verified=False")


if __name__ == "__main__":
    main()
