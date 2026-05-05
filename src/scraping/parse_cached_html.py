from __future__ import annotations

import json
from pathlib import Path


CACHE_DIR = Path(__file__).resolve().parents[2] / "data" / "cache" / "html"
INTERIM_DIR = Path(__file__).resolve().parents[2] / "data" / "interim"
OUTPUT_JSON = INTERIM_DIR / "cached_pages_interim.json"


def build_interim_records() -> list[dict]:
    """Читає кешовані HTML-файли і формує базову проміжну структуру.

    На цьому етапі MVP 0.5 ми НЕ робимо повноцінний парсинг реальних сторінок.
    Тут лише безпечна заготовка pipeline для подальшого розширення.
    """
    records: list[dict] = []
    if not CACHE_DIR.exists():
        return records

    for html_path in sorted(CACHE_DIR.glob("*.html")):
        html_content = html_path.read_text(encoding="utf-8", errors="ignore")
        records.append(
            {
                "source_file": html_path.name,
                "source_path": str(html_path),
                "raw_html_length": len(html_content),
                # TODO: додати витяг реальних полів display_name/sinner/archetype з HTML.
                # TODO: додати мапінг skill attack types, sin skills, passive_tags та ego_focus.
                # TODO: додати нормалізацію статусних тегів і sin_affinities.
                "parsed_fields": {
                    "display_name": None,
                    "sinner": None,
                    "archetype": None,
                    "skill_1_attack_type": None,
                    "skill_2_attack_type": None,
                    "skill_3_attack_type": None,
                    "skill_1_sin": None,
                    "skill_2_sin": None,
                    "skill_3_sin": None,
                    "passive_tags": [],
                    "ego_focus": [],
                    "status_tags": [],
                    "sin_affinities": [],
                },
            }
        )
    return records


def save_interim_json(records: list[dict], output_path: Path = OUTPUT_JSON) -> Path:
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(records, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def run_parse_pipeline() -> Path:
    records = build_interim_records()
    return save_interim_json(records)


if __name__ == "__main__":
    path = run_parse_pipeline()
    print(f"Interim data saved to: {path}")

