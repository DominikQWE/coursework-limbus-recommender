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
    "identity_level",
    "uptie_tier",
    "skill_1_name",
    "skill_1_attack_type",
    "skill_1_sin",
    "skill_1_base_power",
    "skill_1_coin_power",
    "skill_1_coin_count",
    "skill_1_offense_level",
    "skill_1_attack_weight",
    "skill_1_copies",
    "skill_1_unbreakable_coin_count",
    "skill_1_effect_tags",
    "skill_1_effect_text_short",
    "skill_2_name",
    "skill_2_attack_type",
    "skill_2_sin",
    "skill_2_base_power",
    "skill_2_coin_power",
    "skill_2_coin_count",
    "skill_2_offense_level",
    "skill_2_attack_weight",
    "skill_2_copies",
    "skill_2_unbreakable_coin_count",
    "skill_2_effect_tags",
    "skill_2_effect_text_short",
    "skill_3_name",
    "skill_3_attack_type",
    "skill_3_sin",
    "skill_3_base_power",
    "skill_3_coin_power",
    "skill_3_coin_count",
    "skill_3_offense_level",
    "skill_3_attack_weight",
    "skill_3_copies",
    "skill_3_unbreakable_coin_count",
    "skill_3_effect_tags",
    "skill_3_effect_text_short",
    "defense_skill_name",
    "defense_skill_type",
    "defense_skill_base_power",
    "defense_skill_coin_power",
    "defense_skill_level",
    "defense_skill_attack_weight",
    "defense_skill_effect_tags",
    "defense_skill_effect_text_short",
    "status_tags",
    "passive_tags",
    "ego_focus",
    "source_url",
    "source_note",
    "is_verified",
]

REQUIRED_VERIFIED_FIELDS = [
    "identity_level",
    "uptie_tier",
    "skill_1_name",
    "skill_1_base_power",
    "skill_1_coin_power",
    "skill_1_coin_count",
    "skill_1_offense_level",
    "skill_1_unbreakable_coin_count",
    "skill_1_effect_tags",
    "skill_2_name",
    "skill_2_base_power",
    "skill_2_coin_power",
    "skill_2_coin_count",
    "skill_2_offense_level",
    "skill_2_unbreakable_coin_count",
    "skill_2_effect_tags",
    "skill_3_name",
    "skill_3_base_power",
    "skill_3_coin_power",
    "skill_3_coin_count",
    "skill_3_offense_level",
    "skill_3_unbreakable_coin_count",
    "skill_3_effect_tags",
]


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _check_columns_exact(path: Path, df: pd.DataFrame) -> list[str]:
    errors: list[str] = []
    actual = list(df.columns)
    if actual != EXPECTED_COLUMNS:
        missing = [col for col in EXPECTED_COLUMNS if col not in actual]
        extra = [col for col in actual if col not in EXPECTED_COLUMNS]
        if missing:
            errors.append(f"[ПОМИЛКА] {path.name}: відсутні колонки: {missing}")
        if extra:
            errors.append(f"[ПОМИЛКА] {path.name}: зайві колонки: {extra}")
        if not missing and not extra:
            errors.append(f"[ПОМИЛКА] {path.name}: порядок колонок не відповідає шаблону.")
    return errors


def _is_empty(value: str) -> bool:
    return str(value).strip() == ""


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    template_path = project_root / "data" / "interim" / "identities_seed_template.csv"
    seed_path = project_root / "data" / "interim" / "identities_seed.csv"

    if not template_path.exists():
        print(f"[ПОМИЛКА] Файл шаблону не знайдено: {template_path}")
        return 1

    try:
        template_df = _read_csv(template_path)
    except Exception as exc:
        print(f"[ПОМИЛКА] Не вдалося прочитати CSV-шаблон: {exc}")
        return 1

    print("=== Перевірка схеми seed dataset ===")
    print(f"Файл: {template_path}")
    print(f"Кількість рядків у template: {len(template_df)} (це нормально, може бути 0)")

    errors: list[str] = []
    errors.extend(_check_columns_exact(template_path, template_df))

    if seed_path.exists():
        print(f"Файл: {seed_path}")
        try:
            seed_df = _read_csv(seed_path)
        except Exception as exc:
            print(f"[ПОМИЛКА] Не вдалося прочитати identities_seed.csv: {exc}")
            return 1

        print(f"Кількість рядків у seed: {len(seed_df)}")
        errors.extend(_check_columns_exact(seed_path, seed_df))

        if "source_url" in seed_df.columns:
            bad_source = seed_df["source_url"].map(_is_empty)
            if bad_source.any():
                bad_idx = (seed_df.index[bad_source] + 2).tolist()
                errors.append(f"[ПОМИЛКА] identities_seed.csv: порожній source_url у рядках: {bad_idx}")

        if "is_verified" in seed_df.columns:
            normalized_verified = seed_df["is_verified"].astype(str).str.strip().str.lower()
            invalid_verified = ~normalized_verified.isin(["true", "false"])
            if invalid_verified.any():
                bad_idx = (seed_df.index[invalid_verified] + 2).tolist()
                errors.append(
                    "[ПОМИЛКА] identities_seed.csv: is_verified має бути тільки true/false, помилки в рядках: "
                    f"{bad_idx}"
                )

            verified_mask = normalized_verified == "true"
            for col in REQUIRED_VERIFIED_FIELDS:
                if col not in seed_df.columns:
                    errors.append(f"[ПОМИЛКА] identities_seed.csv: відсутнє обов'язкове поле {col}.")
                    continue
                missing_col = seed_df.loc[verified_mask, col].map(_is_empty)
                if missing_col.any():
                    bad_idx = (seed_df.loc[verified_mask].index[missing_col] + 2).tolist()
                    errors.append(
                        f"[ПОМИЛКА] identities_seed.csv: поле {col} обов'язкове для is_verified=true, рядки: {bad_idx}"
                    )
    else:
        print("[INFO] identities_seed.csv ще не створено — перевірено лише template.")

    if errors:
        for err in errors:
            print(err)
        print("[FAIL] Перевірка seed schema завершилась з помилками.")
        return 1

    print("[OK] Схема коректна: template/seed відповідають очікуваним колонкам і правилам.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

