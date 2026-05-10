# Changelog

Формат: майлстоуни курсового проєкту та зміни на рівні даних / документації. Детальний статус — у `docs/project_status.md`.

## MVP 0.6.10 — high-priority manual review queue (CSV only)

- **`scripts/build_identity_review_queue.py`:** збирає **`identity_review_queue_high.csv`** (ідентіті з `audit_priority=high` або `high_issues>0`), **`identity_review_queue_fields.csv`** (лише **high/medium** порушення для цих ідентичностей із підказками `suggested_manual_check`), **`identity_review_queue_summary.csv`** (метрики `metric`/`value`).
- Вхід: `identities_seed.csv`, `identity_effects_audit_report.csv`, `identity_effects_audit_summary.csv`. **Seed не змінюється**; **`is_verified`** не чіпається; **merge не виконується**.
- Запуск: `python scripts/build_identity_review_queue.py` (перевірка SHA256 seed до/після у консолі).

---

## MVP 0.6.9 — effect tag extraction + audit alignment (no manual seed changes)

- **`scripts/import_identities_from_web.py`:** розширено `extract_effect_tags` — фрази та regex для bleed/rupture/tremor/sinking counts, charge, slash/pierce/blunt dmg up, offense/defense level up, base/final power, concussion, linebreaker, strider, tremor reverb, fanatic, Mark of Decay, responsibility, shimmering, bloodfiend, hp heal / SP heal / SP loss тощо; **`importer_parser_version`** для bulk → **`0.6.9_bulk`**.
- **`scripts/audit_identity_effects.py`:** очікувані теги з тексту ефекту беруться через **`extract_effect_tags`** (без розходження з імпортером); аліаси satisfaction (`atk_weight` ↔ `atk_weight_scaling`, `hp_heal` ↔ `healing` ↔ `self_heal_on_hit`, `damage_up` ↔ `damage_bonus`); regex-waiver для `tag_without_text_support`; passive/support passive у `source_note` лише як **low**, коли `passive_tags` уже заповнені — без вимоги підтримки під усі ідентіті.
- Після bulk: перегенеровано **`identities_seed_auto.csv`**, **`identity_import_sources.csv`**, звіти **`compare_identity_seed_rows.py`**, **`identity_effects_audit_*.csv`** (повторний прогін аудиту).
- **`identities_seed.csv` не змінюється**, **`is_verified`** не чіпається, **merge не виконується**.

---

## MVP 0.6.8 — skill / passive effects audit (reports only)

**Аудит якості полів ефектів і пасивів** для розширеного manual seed після merge з auto (`175` рядків): `scripts/audit_identity_effects.py`.

- **Вхід:** `data/interim/identities_seed.csv`, `data/interim/identities_seed_template.csv` (перевірка схеми; seed **не** змінюється).
- **Вихід:** `data/interim/identity_effects_audit_report.csv` (рядки-порушення), `data/interim/identity_effects_audit_summary.csv` (зведення на `id_code`).
- Перевірки: пропуски текстів/тегів ефектів, підозріло короткий або шаблонний текст, узгодженість ключових слів у тексті з тегами (`missing_expected_tag`, `tag_without_text_support`), покриття passive/support passive у `source_note`, валідність `source_url`, маркери імпорту в `source_note` для `is_verified=False`.
- **Без автоматичних виправлень** полів seed; **без** зміни `is_verified`; **без** merge. Лише звіти для подальшого рев’ю імпортера або ручної правки.

---

## MVP 0.6.7 — safe reviewed merge tool

**Окремий CLI для перенесення обраних кандидатів з auto у manual seed:** `scripts/merge_reviewed_identities.py`.

- **Жодного масового merge:** лише явні `--id` / `--ids`.
- **`--dry-run`** (рекомендований перший крок): попередній перегляд, без запису `identities_seed.csv`; журнал у **`data/interim/merge_review_log.csv`** все одно дописується з полем `dry_run=true`.
- **`--mark-verified`:** за замовчуванням злиті рядки лишаються **`is_verified=False`**; із прапором — **`True`** та маркер **`manually_marked_verified_during_merge: true`** у `source_note`.
- **`--update-existing`:** інакше наявний `id_code` у manual пропускається (`skipped_existing`).
- **Backup перед записом:** `data/interim/backups/identities_seed_before_merge_<utc>.csv`.
- У `source_note` додається: **`merged_from_auto_seed: true`**, **`merge_tool_version: 0.6.7`**, **`merge_timestamp`** (UTC ISO).
- **`--list-candidates`:** auto-only ідентіті (немає в manual), колонки прев’ю як у специфікації.
- Після запису: перевірка колонок проти шаблону та відсутності дублікатів `id_code`.

---

## MVP 0.6.6 — bulk auto-import (unverified candidates)

**Bulk discovery + import:** `scripts/import_identities_from_web.py --mode bulk` scans **wiki.gg** `Category:Identities` (primary), merges **Fandom** `Category:Identities` when reachable (browser-like UA), and records **limbusdeck.com** identity slug counts from `/en/database/identities` (listing metrics only — parsing remains MediaWiki-first). Hub pages such as **`Identities`**, **`LCB Sinner …`**, and junk **`UNKNOWN_FROM_SOURCE`** titles are **filtered out** before import.

- CLI: `--mode test` (default) keeps the three POC identities; `--mode bulk` imports all discovered playable identities.
- **Rate limiting + retries:** ~0.5–1.0s delay per HTTP attempt; retries on 403/408/429/503 and timeouts; 404 is not retried; per-identity failures do not stop the run.
- **Backups before overwrite:** `data/interim/backups/identities_seed_auto_before_bulk_<utc>.csv` and `identity_import_sources_before_bulk_<utc>.csv`.
- **Outputs:** `identities_seed_auto.csv` (all rows `is_verified=False`, schema matches template), `identity_import_sources.csv` (adds `unknown_fields_count`), **`identity_import_discovered_sources.csv`** (discovery audit columns per spec).
- **`source_note` markers:** `importer_parser_version: 0.6.6_bulk`, `bulk_import: true`, `source_type: web_auto_import`.
- **Post-import:** `python scripts/compare_identity_seed_rows.py` regenerates comparison / review / conflict CSVs. **No automatic merge** into `identities_seed.csv`; verified manual seed stays source of truth.
- **Next step:** selective human review and explicit merge via **`scripts/merge_reviewed_identities.py`** (MVP 0.6.7).

---

## Verified seed recovery — safety checkpoint (MVP 0.6.5.3)

Після випадкового **`git checkout HEAD -- data/interim/identities_seed.csv`** робочий manual seed тимчасово містив лише один закомічений рядок. Стан **відновлено** до **5** перевірених `id_code` (replay transcript-derived patch-скриптів), форма **5 × 62**, колонки збігаються з **`identities_seed_template.csv`**. **Автоматичний merge** auto → manual **не виконувався**; **`identities_seed_auto.csv`** не використовувався для перезапису manual seed.

- Резервна копія (байт-в-байт): **`data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv`**.
- Джерело істини для продакшн-значень полів: **`data/interim/identities_seed.csv`** (manual).

---

## MVP 0.6.5.3 — completed

**Імпортер / парсер:** уточнення за результатами `identity_seed_conflict_inspection.csv` (без злиття в verified seed).

- `scripts/import_identities_from_web.py`: нормалізація **uptie** (римські → цифри; відсічення boilerplate після секції Skills, виключення Hardblood / Uptie Tier N+ / «Uptie N Animation»; окреме правило лише для явного `Uptie I`).
- **Attack weight:** лише явне число біля «Atk Weight» у тексті панелі; якщо є лише іконка без цифри — без fallback на HTML, що плутав `(60+N)` та `Amt. xN`.
- **Монети / копії:** кількість монет за останнім кластером `Coin.png` перед маркером скілу; відрізання блоку **`<b>Amt.</b> x0`** (альтернативний скіл) після базового `xN`; `Amt. x0` не перезаписує копії.
- **Unbreakable:** лічильник лише за `<img … alt="…Unbreakable…Coin…">` у обрізаній панелі (без дублікатів тексту тултипів).
- **Теги ефектів:** розширені правила + scrubbing Bloodfeast/Hardblood енциклопедії; менше хибних `offense_level_up` / «Atk Weight» як механіки.
- **Faction / ego_focus:** dedupe з нормалізацією ключа (trim, зняття крапки в кінці сегмента), детерміноване сортування.
- **`source_note`:** додано `importer_parser_version: 0.6.5.3`, оновлені `skill_copy_vs_coin_rule`, `passive_res_requirement_rule`, `defense_icon_rule`.
- Автоматичний merge у **`identities_seed.csv` не виконується**; перевірений seed лишається джерелом істини.

Останній прогін порівняння на трьох тестових `id_code`: conflict-inspection рядків **43** (попередній базис для звіту MVP 0.6.5.2 у диалогу — **56**).

---

## MVP 0.6.5.2 — completed

**Conflict inspection:** звузити перегляд до підозрілих рядків порівняння.

- Тим самим скриптом після основних звітів створюється `data/interim/identity_seed_conflict_inspection.csv` (рядки зі статусом `conflict` або `tag_set_inclusion_diff`).
- Колонки: `field_group`, `likely_reason`, `recommended_source`, `recommended_action` тощо — підказки для рев’ю імпортера vs оновлення manual seed.
- Автоматичний merge у перевірений seed не виконується.

---

## MVP 0.6.5 — completed

**Порівняння manual vs auto та шар рев’ю (лише звіти CSV).**

- Додано `scripts/compare_identity_seed_rows.py`; запуск: `python scripts/compare_identity_seed_rows.py`.
- Вхід: `data/interim/identities_seed.csv`, `data/interim/identities_seed_auto.csv`, `data/interim/identities_seed_template.csv`; опційно `data/interim/identity_import_sources.csv`.
- Вихід: `data/interim/identity_seed_comparison_report.csv`, `data/interim/identity_seed_review_candidates.csv`, і з версії **0.6.5.2** також `data/interim/identity_seed_conflict_inspection.csv`.
- Порівняння за `id_code`; статуси полів (`same`, `conflict`, `manual_empty_auto_filled`, невідомі маркери, `new_auto_candidate` тощо); тегові поля як множини через `;`; пріоритетні поля з підсиленням `severity` для конфліктів і пропусків manual.
- **`identities_seed.csv` скрипт порівняння не змінює; автоматичний merge не виконується.**

---

## MVP 0.6.4 — completed

**Автоматизований імпорт seed: proof-of-concept завершено.**

- Додано `scripts/import_identities_from_web.py` (Python, `requests`, `BeautifulSoup`), запуск з кореня: `python scripts/import_identities_from_web.py`.
- Реалізовані допоміжні функції: `slugify_identity_name`, `make_id_code`, `extract_effect_tags`, `normalize_sin`, `normalize_attack_type`, `parse_identity_page`, `build_seed_row`, `write_auto_seed`.
- Пріоритет джерел: wiki.gg → fandom → limbusdeck.
- Вивід: `data/interim/identities_seed_auto.csv`, `data/interim/identity_import_sources.csv`; схема відповідає `data/interim/identities_seed_template.csv`; авто-рядки з `is_verified=False`, з `source_url` та `source_note`.
- Перевірений seed `data/interim/identities_seed.csv` не перезаписується і не зливається скриптом імпорту.
- Оновлено `requirements.txt`: додано `requests`, `beautifulsoup4`.

Останній зафіксований прогін POC (тестові `id_code`):  
`the_ring_pointillist_student_yi_sang`, `the_one_who_grips_faust`, `the_manager_of_la_manchaland_don_quixote`.
