from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


EXPECTED_COLUMNS = [
    "id_code",
    "display_name",
    "sinner",
    "faction",
    "archetype",
    "hp",
    "atk",
    "def",
    "speed_min",
    "speed_max",
    "skill_1_attack_type",
    "skill_2_attack_type",
    "skill_3_attack_type",
    "skill_1_sin",
    "skill_2_sin",
    "skill_3_sin",
    "status_tags",
    "passive_tags",
    "ego_focus",
    "source_url",
    "source_note",
    "is_verified",
]


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    template_path = project_root / "data" / "interim" / "identities_seed_template.csv"

    if not template_path.exists():
        print(f"[ПОМИЛКА] Файл шаблону не знайдено: {template_path}")
        return 1

    try:
        df = pd.read_csv(template_path)
    except Exception as exc:
        print(f"[ПОМИЛКА] Не вдалося прочитати CSV-шаблон: {exc}")
        return 1

    actual_columns = list(df.columns)
    missing = [col for col in EXPECTED_COLUMNS if col not in actual_columns]
    extra = [col for col in actual_columns if col not in EXPECTED_COLUMNS]

    print("=== Перевірка схеми seed dataset ===")
    print(f"Файл: {template_path}")
    print(f"Кількість рядків даних: {len(df)} (це нормально, може бути 0)")

    if missing:
        print(f"[ПОМИЛКА] Відсутні колонки: {missing}")
    if extra:
        print(f"[ПОМИЛКА] Зайві колонки: {extra}")

    if not missing and not extra:
        print("[OK] Схема коректна: усі очікувані колонки присутні, зайвих немає.")
        return 0

    print("[FAIL] Схема seed dataset некоректна.")
    return 1


if __name__ == "__main__":
    sys.exit(main())

