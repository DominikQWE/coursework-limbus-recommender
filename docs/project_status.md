# Статус проєкту (курсова робота)

Цей файл фіксує **еволюцію майлстоунів** і поточний стан робіт. Він стосується організації даних і pipeline, а **не** замінює опис алгоритму рекомендацій або `pseudo-score`.

---

## Поточний статус

**Останній майлстоун інструментарію даних: MVP 0.6.10 — практична черга ручного рев’ю для ефектів/пасивів (`scripts/build_identity_review_queue.py`): три CSV на основі seed + аудиту; **без змін** `identities_seed.csv`, без зміни **`is_verified`**, без merge.**

Перед цим: **MVP 0.6.9** — покращення `extract_effect_tags` і узгодження **`audit_identity_effects`** з імпортером.

Раніше: **MVP 0.6.8** — аудит якості skill/defense effects і passive/status (`scripts/audit_identity_effects.py`): лише CSV-звіти на основі manual seed.

Раніше: **MVP 0.6.7** — безпечний merge обраних auto-кандидатів у manual seed (`scripts/merge_reviewed_identities.py`): лише явні `id_code`, `--dry-run`, резервні копії та журнал злиття.

Раніше: **MVP 0.6.6** — масовий авто-імпорт Identity у **`identities_seed_auto.csv`** без злиття у verified seed; **MVP 0.6.5.3** та **MVP 0.6.5 / 0.6.5.2** — порівняння manual vs auto й conflict inspection.

У **0.6.6** імпортер отримав режими **`--mode test`** (за замовчуванням, три POC-ідентіті) та **`--mode bulk`**: сканування списку **wiki.gg** `Category:Identities`, опційне доповнення з **Fandom**, метрики slug-ів з **limbusdeck** (лише для охоплення каталогу). Фільтруються не-ідентіті сторінки-«хаби» (`Identities`, `LCB Sinner …`). Перед перезаписом auto CSV та sources створюються timestamped backup у `data/interim/backups/`. Запис **`identity_import_discovered_sources.csv`** фіксує discovery-метадані. У bulk-рядках **`source_note`** містить **`importer_parser_version: 0.6.9_bulk`** (раніше фіксувалось як `0.6.6_bulk`) та `bulk_import: true`; усі рядки **`is_verified=False`**.

У **0.6.5.3** оновлено логіку парсера (uptie, attack weight, монети vs копії, unbreakable за іконками, scrubbing енциклопедії для тегів, нормалізація faction/ego). **`identities_seed.csv` імпортер не змінює**; автоматичне злиття auto → manual **не** виконується.

**Safety checkpoint (відновлення verified seed):** після випадкового `git checkout HEAD -- data/interim/identities_seed.csv` робоча копія manual seed була повернута до **одного** закоміченого рядка. Перевірений seed **відновлено** до **5** рядків (replay transcript-derived patch-скриптів): форма **5 × 62**, колонки **точно** як у `identities_seed_template.csv`. **Auto merge не виконувався**; `identities_seed_auto.csv` **не** використовувався для перезапису manual seed. Створено байт-в-байт резервну копію: **`data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv`**. Джерело істини для полів лишається **`data/interim/identities_seed.csv`**.

Артефакти:

| Компонент | Шлях |
|-----------|------|
| Перевірений вручну seed (джерело істини) | `data/interim/identities_seed.csv` |
| Авто-кандидати | `data/interim/identities_seed_auto.csv` |
| Діагностика імпорту | `data/interim/identity_import_sources.csv` |
| Discovery-метадані (bulk) | `data/interim/identity_import_discovered_sources.csv` |
| Шаблон колонок | `data/interim/identities_seed_template.csv` |
| Імпортер (POC) | `scripts/import_identities_from_web.py` |
| Порівняння / рев’ю | `scripts/compare_identity_seed_rows.py` |
| Ручний merge обраних кандидатів (MVP 0.6.7) | `scripts/merge_reviewed_identities.py` |
| Журнал операцій merge | `data/interim/merge_review_log.csv` |
| Детальний звіт по полях | `data/interim/identity_seed_comparison_report.csv` |
| Зведення для рев’ю | `data/interim/identity_seed_review_candidates.csv` |
| Перегляд конфліктів і включень тегів | `data/interim/identity_seed_conflict_inspection.csv` |
| Аудит ефектів / пасивів (MVP 0.6.8 / оновлено **0.6.9**) | `scripts/audit_identity_effects.py` |
| Детальний аудит полів effects/passive | `data/interim/identity_effects_audit_report.csv` |
| Зведення аудиту на ідентіті | `data/interim/identity_effects_audit_summary.csv` |
| Черга рев’ю high-пріоритет (MVP 0.6.10) | `scripts/build_identity_review_queue.py` |
| High-черга ідентичностей для рев’ю | `data/interim/identity_review_queue_high.csv` |
| Полева черга (high/medium) | `data/interim/identity_review_queue_fields.csv` |
| Зведення черги рев’ю | `data/interim/identity_review_queue_summary.csv` |
| Резервна копія verified seed (checkpoint після відновлення) | `data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv` |

Файл **`identity_seed_conflict_inspection.csv`** (MVP **0.6.5.2**) містить лише рядки зі статусами **`conflict`** або **`tag_set_inclusion_diff`**, з колонками **`field_group`**, **`likely_reason`**, **`recommended_source`**, **`recommended_action`** — щоб швидко вирішити, чи варто виправляти імпортер, чи оновлювати manual seed вручну. Автоматичний merge **не** виконується.

Запуск порівняння з кореня репозиторію:

```bash
python scripts/compare_identity_seed_rows.py
```

Після рев’ю окремих `id_code` можна додати їх у manual seed **лише явною командою** (спочатку `--dry-run`):

```bash
python scripts/merge_reviewed_identities.py --list-candidates
python scripts/merge_reviewed_identities.py --id <id_code> --dry-run
python scripts/merge_reviewed_identities.py --id <id_code>
```

Скрипт порівняння **лише читає** manual seed і **не змінює** `identities_seed.csv`. Автоматичний merge auto → manual **не** передбачений; **merge_reviewed_identities** не запускається автоматично.

**MVP 0.6.8:** аудит не замінює порівняння manual vs auto — він відповідає на окреме питання: чи **довіряти коротким текстам ефектів і наборам тегів** у розширеному seed до їх використання в рекомендерній логіці. Запуск з кореня репозиторію:

```bash
python scripts/audit_identity_effects.py
```

**MVP 0.6.10:** після аудиту зібрати **чергу рев’ю** (лише звіти CSV):

```bash
python scripts/build_identity_review_queue.py
```

Порівняння **розділяє справжні конфлікти** даних і **очікувані / допустимі відмінності** (наприклад: `is_verified` True vs False між verified і auto; різні довгі `source_note`; наявність HTTP `source_url` лише в auto; збіг наборів тегів незалежно від порядку й регістру; збіг чисел `4`/`4.0`; легка нормалізація тексту без fuzzy-match). У зведенні рев’ю **`conflict_count`** рахує лише статус **`conflict`**; **`review_priority=high`** визначається саме ним. Поле **`source_url`** у auto можна використовувати як допомогу при рев’ю; джерело істини для значень полів лишається **manual seed**.

---

## MVP 0.6.4 (попередній етап) — коротко

- Автоімпорт з wiki.gg → fandom → limbusdeck у `identities_seed_auto.csv`; метадані в `identity_import_sources.csv`.
- Залежності: `requests`, `beautifulsoup4` (див. `requirements.txt`).

Останній зафіксований прогін POC імпорту (тестові `id_code`):  
`the_ring_pointillist_student_yi_sang`, `the_one_who_grips_faust`, `the_manager_of_la_manchaland_don_quixote`.

---

## Важливе попередження: не зливати автоматично

**Не виконувати автоматичне злиття** `identities_seed_auto.csv` у `identities_seed.csv` без явного рев’ю людиною. Перевірений seed лишається джерелом істини; MVP 0.6.5 лише допомагає знайти розбіжності й пріоритети для перевірки.

---

## Наступний крок

Після перегляду `identity_seed_comparison_report.csv` та `identity_seed_review_candidates.csv`:

- точково оновлювати **лише** `identities_seed.csv` вручну (за потреби покращувати імпортер у окремих майлстоунах);
- зберігати правило: auto-рядки — кандидати до перевірки, не автоматичне джерело правди.

Подальші майлстоуни на рівні рекомендаційної системи (окремо від seed pipeline) — у `README.md`.

---

## Історія майлстоунів (коротко)

Розширений журнал: **`CHANGELOG.md`**. Деталі pipeline і семантики полів: **`docs/data_pipeline.md`**.
