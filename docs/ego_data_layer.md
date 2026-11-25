# Шар даних E.G.O (MVP 0.7.1)

## Що таке E.G.O у цьому проєкті

**E.G.O** (Extermination of Geometrical Organization) — окремий ігровий шар Limbus Company: спорядження/здібності Sinners з власними рівнями ризику, витратами ресурсів гріха, станами **Awakening** / **Corrosion** та пасивами. У репозиторії E.G.O описується **окремим CSV-шаром**, не змішується з `identities_seed.csv`.

Проєкт позиціонується ширше: ігровий домен — контрольований бенчмарк для задач **комбінаторної рекомендації** з нелінійними взаємодіями, неповними даними та відсутністю готового числового ground truth (аналогії: комбінації препаратів, драфт команд, підбір команд HR, дизайн молекул, AutoML, гастрономія). Шар E.G.O потрібен, щоб у майбутньому враховувати **ресурси гріха та синергії** при рекомендації білду, а не лише теги Identity.

## Навіщо E.G.O для рекомендацій білдів

- Identity задає скіли та `ego_focus`, але **фактичні витрати SP / sin resources** часто визначаються обраними E.G.O.
- Профілі білдів (bleed, rupture, …) зіставляються з **тегами ефектів**; E.G.O додає другий вектор тегів і обмежень (`sin_resource_cost`).
- У quality-aware recommender (MVP 0.7.0) E.G.O ще **не** підключено; MVP 0.7.1 доводить, що імпорт і нормалізація можливі в тому ж стилі, що й Identity pipeline.

## Схема (`ego_seed_template.csv`)

| Колонка | Призначення |
|---------|-------------|
| `ego_id_code` | Стабільний ключ snake_case, напр. `yi_sang_zayin_crows_eye_view` |
| `sinner` | Sinner (Yi Sang, Faust, …) |
| `ego_name` | Назва E.G.O з джерела |
| `ego_risk_level` | ZAYIN, TETH, HE, WAW, ALEPH або UNKNOWN_FROM_SOURCE |
| `ego_slot` | Слот (за замовчуванням = risk level) |
| `sin_affinity` | wrath / lust / … / UNKNOWN_FROM_SOURCE |
| `attack_type` | slash / pierce / blunt |
| `awakening_name`, `awakening_effect_text` | Awakening |
| `corrosion_name`, `corrosion_effect_text` | Corrosion |
| `passive_name`, `passive_text` | Passive |
| `sin_resource_cost` | Напр. `wrath:1;sloth:3` |
| `effect_tags`, `resource_tags`, `synergy_tags`, `status_tags`, `unique_mechanics` | Теги з таксономії |
| `target_count`, `attack_weight` | Числові підказки з тексту (якщо є) |
| `source_url`, `source_note`, `is_verified` | Provenance |

**24 колонки** — див. `data/interim/ego_seed_template.csv`.

## Рівні ризику (Risk Level)

| Код | Опис |
|-----|------|
| ZAYIN | Найнижчий рівень ризику E.G.O у грі |
| TETH | … |
| HE | … |
| WAW | … |
| ALEPH | Найвищий |

Імпортер витягує рівень з іконок wiki (`ZAYIN_Label.png` тощо).

## Awakening / Corrosion / Passive

- **Awakening** — основний ефект E.G.O у бою; на wiki.gg часто в блоці **Threadspin** / skill rows.
- **Corrosion** — окремий режим/ефект (якщо є на сторінці); POC часто `UNKNOWN_FROM_SOURCE`, якщо секція відсутня в HTML.
- **Passive** — пасив E.G.O; аналогічно.

## Sin resource cost

Формат: `sin:count` через `;`, напр. `wrath:1;sloth:3`. Парситься з рядка **E.G.O Resources** (іконки `LcbSin*.png` + множники `x1`, `x3`).

## Імпорт (MVP 0.7.1)

```bash
python scripts/import_ego_from_web.py --mode test      # 5 curated E.G.O
python scripts/import_ego_from_web.py --mode discover  # Category:E.G.O → discovered CSV
python scripts/import_ego_from_web.py --mode bulk-lite # до 40 кандидатів → ego_seed_auto.csv
```

**Виходи:**

| Файл | Опис |
|------|------|
| `ego_seed.csv` | Verified шар (лише заголовок; **не** перезаписується auto) |
| `ego_seed_auto.csv` | Auto-import, `is_verified=False` |
| `ego_import_sources.csv` | Діагностика HTTP/полів |
| `ego_import_discovered_sources.csv` | Discovery listing |

Пріоритет URL: **wiki.gg** → **fandom** (fallback). `importer_parser_version: 0.7.1_ego_poc` у `source_note`.

Теги: `audit_identity_effects.collect_expected_tags_from_text` + розклад по таксономії (`effect_tag_taxonomy*.csv`). **Love/Hate не зводиться до charge.**

## Зв’язок з рекомендаціями (майбутнє)

1. Зіставити `sin_resource_cost` E.G.O з доступними ресурсами команди.
2. Доповнити team score у `quality_aware_recommender` (MVP **0.7.2**).
3. Використати `ego_focus` у Identity як м’який пріоритет синергії.

## Обмеження POC

- Не повний каталог (~112 сторінок у Category:E.G.O, імпортовано лише тестові / bulk-lite).
- Corrosion/Passive часто відсутні у плоскому HTML wiki.gg.
- `attack_type` часто UNKNOWN (іконки опору не завжди мапляться).
- **Немає merge** auto → `ego_seed.csv` без ручного рев’ю.
- **Не змінюється** `identities_seed.csv`.

## Інтеграція в рекомендації (MVP 0.7.2)

- Модуль: **`src/recommender/ego_recommender.py`**
- У команді: `engine.recommend_team(profile_id, team_size=6, include_ego=True, ego_top_n=2)`
- Проксі ресурсів: підрахунок `skill_1_sin` … `skill_3_sin` у команді vs `sin_resource_cost` E.G.O
- Демо: `python scripts/demo_recommend_build.py --profile bleed --team-size 6 --include-ego`
- Результати E.G.O: **`data/interim/ego_recommendation_demo_results.csv`**

Поведінка без `--include-ego` залишається як у MVP 0.7.0 (лише Identity).

## Наступний крок

**MVP 0.7.3** — combinatorial build optimizer (повний перебір / жадібна оптимізація команди + E.G.O).
