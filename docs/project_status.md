# Статус проєкту (курсова робота)

Цей файл фіксує **еволюцію майлстоунів** і поточний стан робіт. Він стосується організації даних і pipeline, а **не** замінює опис алгоритму рекомендацій або `pseudo-score`.

---

## Поточний статус

**Останній майлстоун рекомендацій: MVP 0.7.0 — quality-aware recommendation engine:** **`src/recommender/build_profiles.py`**, **`src/recommender/quality_aware_recommender.py`**, **`scripts/demo_recommend_build.py`** → **`recommendation_demo_results.csv`**; скоринг з `quality_tier` / `is_verified` / зниженою вагою imperfect `passive_tags`; **`identities_seed.csv` не змінюється**. Деталі — **`docs/recommender_mvp_0_7.md`**.

Раніше: **MVP 0.8.0 — coursework report preparation package:** **`scripts/collect_coursework_metrics.py`** → **`coursework_dataset_metrics.csv`**; документи **`docs/coursework_report_outline.md`**, **`coursework_report_materials.md`**, **`coursework_figures_plan.md`**, **`coursework_tables_plan.md`** для пояснювальної записки **40–60 сторінок**; **`identities_seed.csv`** не змінюється; merge/patch **не** виконується; identity шар **заморожений**; E.G.O — **schema only**.

Раніше: **MVP 0.6.16 — passive tags extraction / audit / proposals:** додано **`scripts/extract_identity_passives_from_sources.py`** та **`scripts/audit_identity_passives.py`**; артефакти **`identity_passives_extracted.csv`**, **`identity_passive_tag_proposals.csv`**, **`identity_passive_unique_mechanics.csv`**, **`identity_passives_audit_summary.csv`**; **`identities_seed.csv`** скрипти **не** змінюють; **`is_verified`** не чіпається; merge **не** виконується; passive patch у seed — лише після ручного рев’ю пропозицій.

Раніше: **MVP 0.6.15 — identity dataset freeze / final quality report:** додано **`scripts/finalize_identity_dataset_report.py`** (валідація seed/template/taxonomy, регенерація **`identity_effects_audit_*.csv`** та **`identity_review_queue_*.csv`**, CSV **`identity_dataset_final_report.csv`**, **`identity_dataset_quality_summary.csv`**, **`identity_dataset_unresolved_issues.csv`**); **`identities_seed.csv`** та **`identities_seed_auto.csv`** скрипт **не** змінює; **`is_verified`** не чіпається; merge **не** виконується. Детальний статус шару — **`docs/identity_dataset_final_status.md`**.

Раніше: **MVP 0.6.14.3 — імпортер таксономії й колонки ``audit_*``:** **`scripts/import_tag_taxonomy_from_web.py`** використовує повний список колонок (**18**, включно з **`audit_strength`** / **`audit_expected_when`** / **`audit_notes`**); **`--mode seed`** зберігає наявні значення audit у manual CSV; **`--mode web`** записує audit-колонки в auto та маркує **`audit_notes`** для автоматичних рядків; **`identities_seed.csv`** скрипт **не** змінює.

Раніше: **MVP 0.6.14.2** — зниження шуму **`tag_without_text_support`**: полевий корпус (**короткий текст + релевантні рядки `source_note` + `status_tags`/`passive_tags` + інші стислі ефекти**), розширені regex-звільнення та **`audit_strength`**; без підвищення **`high`** лише від цього типу порушення; Love/Hate vs **`charge`** та інші жорсткі перевірки не послаблені.

Раніше: **MVP 0.6.14.1** — колонки **`audit_strength`** / **`audit_expected_when`** у таксономії та пом’якшення **`missing_expected_tag`**.

Раніше: **MVP 0.6.14** — taxonomy-aware аудит на базі **`effect_tag_taxonomy.csv`** + **`effect_tag_taxonomy_auto.csv`** (manual має пріоритет при однаковому **`tag`**).

Раніше: **MVP 0.6.13** — таксономія тегів ефектів / статусів / унікальних механік (**`effect_tag_taxonomy*.csv`**, **`scripts/import_tag_taxonomy_from_web.py`**). У manual-таксономії **Love/Hate** окремо від **Charge**. **`identities_seed.csv`** і **`identities_seed_auto.csv` не змінюються**; авто-таксономія **не** зливається з перевіреною автоматично; резервні копії перед **`--mode web`** у **`data/interim/backups/`**.

Раніше: **MVP 0.6.12.4** — аудит: Love/Hate vs загальний Charge (**`audit_identity_effects.py`**).

Раніше: **MVP 0.6.12.3** — патч **`passive_tags`** для чотирьох ідентичностей (passive proposal batch); Lobotomy Don Quixote без змін пасива.

Раніше: **MVP 0.6.12.1** — патч за **`high` + `apply_safe`** з **`identity_review_patch_proposal_next_5.csv`** (`scripts/apply_review_patch_mvp_0_6_12_1.py`).

Раніше: **MVP 0.6.10** — черга ручного рев’ю для ефектів/пасивів (`scripts/build_identity_review_queue.py`): три CSV на основі seed + аудиту.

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
| Аудит ефектів / пасивів (MVP 0.6.8 → **0.6.9** → taxonomy **0.6.14** → **0.6.14.1** → **0.6.14.2**) | `scripts/audit_identity_effects.py` |
| Детальний аудит полів effects/passive | `data/interim/identity_effects_audit_report.csv` |
| Зведення аудиту на ідентіті | `data/interim/identity_effects_audit_summary.csv` |
| Черга рев’ю high-пріоритет (MVP 0.6.10) | `scripts/build_identity_review_queue.py` |
| High-черга ідентичностей для рев’ю | `data/interim/identity_review_queue_high.csv` |
| Полева черга (high/medium) | `data/interim/identity_review_queue_fields.csv` |
| Зведення черги рев’ю | `data/interim/identity_review_queue_summary.csv` |
| Пропозиції патчу next-5 (звіт MVP 0.6.12) | `data/interim/identity_review_patch_proposal_next_5.csv` |
| Застосування лише high/`apply_safe` (MVP 0.6.12.1) | `scripts/apply_review_patch_mvp_0_6_12_1.py` |
| Passive proposal batch (MVP 0.6.12.2, звіти) | `data/interim/identity_review_passive_proposal_next_5.csv` (та пов’язані CSV) |
| Backup перед пасивним патчем next-5 (MVP 0.6.12.3) | `data/interim/backups/identities_seed_before_passive_patch_next_5_<utc>.csv` |
| Backup перед патчем next-5 | `data/interim/backups/identities_seed_before_review_patch_next_5_<utc>.csv` |
| Backup перед перезаписом taxonomy auto/sources (MVP **0.6.13**) | `data/interim/backups/effect_tag_taxonomy_auto_before_web_<utc>.csv`, **`effect_tag_taxonomy_sources_before_web_<utc>.csv`** |
| Шаблон таксономії тегів (MVP **0.6.13**) | `data/interim/effect_tag_taxonomy_template.csv` |
| Ядрова таксономія тегів (verified manual) | `data/interim/effect_tag_taxonomy.csv` |
| Авто-таксономія тегів (wiki/importer/mined) | `data/interim/effect_tag_taxonomy_auto.csv` |
| Джерела / crawl taxonomy | `data/interim/effect_tag_taxonomy_sources.csv` |
| Імпорт та аудит taxonomy | `scripts/import_tag_taxonomy_from_web.py` |
| Фіналізація звітів identity freeze (MVP **0.6.15**) | `scripts/finalize_identity_dataset_report.py` |
| Фінальний звіт по ідентичностях (tier / рекомендації) | `data/interim/identity_dataset_final_report.csv` |
| Зведення метрик якості identity шару | `data/interim/identity_dataset_quality_summary.csv` |
| Агреговані невирішені теми quality | `data/interim/identity_dataset_unresolved_issues.csv` |
| Документ статусу identity freeze | `docs/identity_dataset_final_status.md` |
| Витяг passive/support passive (MVP **0.6.16**) | `scripts/extract_identity_passives_from_sources.py` |
| Аудит passive tags / пропозиції (MVP **0.6.16**) | `scripts/audit_identity_passives.py` |
| Витягнуті passive поля | `data/interim/identity_passives_extracted.csv` |
| Пропозиції passive_tags (без патчу seed) | `data/interim/identity_passive_tag_proposals.csv` |
| Звіт унікальних механік у passives | `data/interim/identity_passive_unique_mechanics.csv` |
| Зведення passive audit | `data/interim/identity_passives_audit_summary.csv` |
| Метрики для курсового звіту (MVP **0.8.0**) | `scripts/collect_coursework_metrics.py` |
| Зведені метрики coursework | `data/interim/coursework_dataset_metrics.csv` |
| Зміст звіту (40–60 с.) | `docs/coursework_report_outline.md` |
| Матеріали / формулювання для тексту | `docs/coursework_report_materials.md` |
| План рисунків | `docs/coursework_figures_plan.md` |
| План таблиць | `docs/coursework_tables_plan.md` |
| Профілі збірок (MVP **0.7.0**) | `src/recommender/build_profiles.py` |
| Quality-aware recommender | `src/recommender/quality_aware_recommender.py` |
| Демо рекомендацій збірок | `scripts/demo_recommend_build.py` |
| Результати демо рекомендацій | `data/interim/recommendation_demo_results.csv` |
| Документація recommender 0.7 | `docs/recommender_mvp_0_7.md` |
| Legacy pseudo-score recommender (не змінювався в 0.7) | `src/recommender.py`, `src/simulator.py` |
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
