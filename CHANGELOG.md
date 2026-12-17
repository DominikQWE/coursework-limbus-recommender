# Changelog

Формат: майлстоуни курсового проєкту та зміни на рівні даних / документації. Детальний статус — у `docs/project_status.md`.

## 15.12.2026 — складені ресурсні дії після КТ‑8.1

- `team_mechanics_v1` передає фактичний дебет залежній дії за точним джерельним ID і контекстом виконання. Підтримано сумісні форми `up_to`, власну витрату та захист від повторного списання.
- Перевірено Repudiation Hong Lu, Rosespanner Gregor, Rosespanner Meursault і наявний сценарій Dimension Shredder Yi Sang. Зафіксований знімок і комплект подання збережено. [Технічний звіт](docs/mechanics/compound_action_projection_2026-12-15.md)

## КТ‑8.1 · комплект програмного продукту

- Власник прийняв КТ‑7 у погодженому механічному обсязі.
- Сформовано окремий ZIP з українською інструкцією, точними версіями залежностей, контрольними складами й маніфестами SHA-256. Джерельні дані відновлюються з дозволеної копії. [Комплект і запуск](docs/submission.md)
- У чистому віртуальному середовищі встановлено залежності з включених wheels офлайн і відтворено 20 HTTP-контролів на розпакованій копії. [Результати чистого запуску](defense_artifacts/submission_2026_12_14/clean_verification.json) · [Матеріали для диплома](docs/project_status.md)

## 14.12.2026 — КТ‑7 · інтеграція механічного відбору

- Власник прийняв інженерну частину КТ‑6 і погодив механічну інтеграцію КТ‑7. Незалежний ML-експеримент залишається відкритим.
- Builder показує джерельне пояснення рішення та дає вибрати базовий Score. API повертає `team_mechanics_v1` для фактичного складу. Чинний CLI приймає той самий запит у JSON.
- У браузері перевірено сім основних архетипів, базовий режим Charge, фіксацію Identity та відповідність API й CLI. [Результати й знімки](docs/project_status.md) · [Запуск і вимоги до комплекту](docs/predefense.md)

## 14.12.2026 — КТ‑6 · підготовка незалежного оцінювання

- Власник прийняв КТ‑5 з обмеженнями локального пошуку й погодив КТ‑6.
- Для 30 складів №667/668 повторно перевірено допустимість, відтворювані механічні ознаки та груповане розбиття. В історичному Expert ranker виправлено схему ознак і прямий витік оцінок до матриці.
- У двох бланках числових оцінок 0. Повне незалежне порівняння політик КТ‑5 потребує джерельних оцінок спільних складів. [Звіт КТ‑6](defense_artifacts/tables/kt6_readiness_2026-12-14.json) · [Розмітка](docs/team_review_readiness_668_v1.md#розмітка-кт-6)

## 14.12.2026 — КТ‑5: механічний відбір повної команди

- Власник прийняв КТ‑4 з обмеженнями та погодив КТ‑5.
- Чинний Beam Search формує baseline. Пул доповнюють локальні заміни активних Identity, підтримок і E.G.O. у відповідному слоті. Оцінювання з `team_mechanics_v1` може змінити кінцевий склад за наявності механічного приросту зі збереженням необхідних можливостей та обмежень.
- Builder використовує механічний режим для генерації. Чинна відповідь залишається доступною для запитів без нової політики. Режим `baseline` у парній перевірці повертає старий активний вибір після оцінювання того самого пулу.
- Зафіксовано парні запуски семи архетипів і трьох контрольних складів. [Вихідні дані експерименту](defense_artifacts/tables/kt5_comparison_2026-12-14.json) · [Стан і підсумки](docs/project_status.md).

## 14.12.2026 — КТ‑4: проєкція механічних взаємодій команди

- Власник прийняв КТ‑2/КТ‑3 із задокументованими обмеженнями та погодив КТ‑4.
- `analyze_team()` отримав опційний результат `team_mechanics_v1` із джерелами ефектів, характеристиками навичок, умовами, проєкціями подій, запасів, життєвого циклу статусів і спільного бюджету Sin для явно вибраних E.G.O.
- `compare_team_mechanics()` повертає додані, втрачені та змінені можливості й результати для двох складів зі спільним знімком і контекстом. [Контракт і відтворення](docs/data_pipeline.md#командні-розрахунки-кт-4) · [Поточний стан](docs/project_status.md).

## 14.12.2026 — перевірка КТ‑2/КТ‑3 і виправлення подвійного обліку Charge

- У навичці LCE E.G.O::Dimension Shredder Yi Sang поєднано джерельний заголовок `On Use` із дією витрати Charge Count. Аналізатор використовує один ефект із порогом 7–14, а ID дубліката зберігається з посиланням на канонічний запис.
- За явно невиконаної умови аналізатор повертає `ineligible` і не пропонує залежні зв’язки для цього ефекту в заданому контексті. За відсутності достатніх бойових фактів фактичне спрацювання залишається `unknown`.
- Побудовано відтворюваний компонентний знімок і перевірено контрольні склади Charge, Tremor та Sinking. [Аудит знімка](data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1/audit.json) · [Результати й умови переходу до КТ‑4](docs/project_status.md).

## MVP 0.8.2 — coursework draft updated (recommender pipeline 0.7.3–0.7.5)

- **`docs/coursework_full_draft.md`:** вступ (комбінаторна рекомендація, аналогії доменів), розділ 3 (E.G.O, optimizer, beam search), розділ 4 (proxy metrics, таблиця evaluation), розділ 5 (`run_full_demo.py`), висновки (повний цикл).
- Таблиці: фінальні майлстоуни, evaluation by profile, demo output files.
- Placeholders: Рис. 3.3 (combinatorial optimizer), Рис. 4.1 (proxy evaluation).
- **`coursework_source_map.md`**, **`coursework_report_checklist.md`**, **`coursework_word_export_notes.md`** оновлено.

## MVP 0.7.5 — demo readiness package

- **`scripts/run_full_demo.py`:** повний прогон `demo_recommend_build` → `demo_optimize_build` → `evaluate_recommendations`; SHA256 перевірка seed; **`final_demo_summary.csv`**, **`final_demo_profile_results.csv`**.
- **`docs/demo_scenario.md`**, **`docs/demo_commands.md`**, **`docs/demo_explanation_for_supervisor.md`** — сценарій захисту українською.
- Без змін scoring logic і seed; лише demo packaging.

## MVP 0.7.4 — recommendation evaluation metrics

- **`src/recommender/evaluation.py`:** proxy metrics (core/secondary/unique/sin/ego coverage, diversity, identity quality, quality risk, passive uncertainty, explainability); `overall_proxy_score` 0–100; `evaluate_team_recommendation`, `evaluate_profile_results`.
- **`scripts/evaluate_recommendations.py`:** CLI with `--regenerate`, `--profile`; reads optimization CSVs.
- Outputs: **`recommendation_evaluation_summary.csv`**, **`recommendation_evaluation_profile_details.csv`**.
- Not supervised accuracy — suitable for explainable recommender without labeled target teams; **no** seed patching.

## MVP 0.7.3 — combinatorial build optimizer

- **`src/recommender/combinatorial_optimizer.py`:** `optimize_build`, `score_team_combination`, beam/greedy search over candidate pool; team score components (identity sum, tag coverage, unique mechanics, sin proxy, optional E.G.O, diversity, quality/passive penalties); Ukrainian `explanation_uk`.
- **`scripts/demo_optimize_build.py`:** CLI `--profile`, `--team-size`, `--candidate-pool-size`, `--include-ego`, `--top-teams`, `--strategy`, `--all-profiles`.
- Outputs: **`build_optimization_demo_results.csv`**, **`build_optimization_team_details.csv`**.
- Heuristic optimizer for nonlinear combination problems without ground-truth team scores; **no** seed patching.

## MVP 0.7.2 — E.G.O integration in quality-aware recommender

- **`src/recommender/ego_recommender.py`:** завантаження E.G.O (verified ∪ auto), `parse_sin_resource_cost`, `score_ego_for_profile`, `recommend_ego_for_identity`, `recommend_ego_for_team`, `estimate_team_sin_generation` (проксі за `skill_*_sin`).
- **`quality_aware_recommender.py`:** параметр **`include_ego`** у `recommend_team`; поля `ego_recommendations`, `team_sin_generation`, `ego_resource_coverage`, `ego_synergy_summary`.
- **`build_profiles.py`:** оновлені евристичні **`useful_sins`** за профілями.
- **`demo_recommend_build.py`:** `--include-ego`, `--ego-top-n`, `--ego-only`; **`ego_recommendation_demo_results.csv`**.
- Документація: **`docs/recommender_mvp_0_7.md`**, **`docs/ego_data_layer.md`**, **`docs/project_status.md`**, **`docs/data_pipeline.md`**.
- **`identities_seed.csv`**, **`ego_seed.csv`**, **`ego_seed_auto.csv` не змінюються**; merge E.G.O **не** виконується.

---

## MVP 0.7.1 — E.G.O dataset import POC

- **`scripts/import_ego_from_web.py`:** імпорт E.G.O з wiki.gg (fallback Fandom); режими **`--mode test`** (5 curated), **`--mode discover`** (Category:E.G.O → **`ego_import_discovered_sources.csv`**, без перезапису auto seed), **`--mode bulk-lite`** (до N кандидатів).
- Схема **`ego_seed_template.csv`** розширена до **24 колонок** (awakening/corrosion/passive, tag buckets, `ego_slot`, …); **`ego_seed.csv`** — лише заголовок (verified шар порожній); **`ego_seed_auto.csv`** — auto-рядки з **`is_verified=False`**, **`importer_parser_version: 0.7.1_ego_poc`**.
- Діагностика: **`ego_import_sources.csv`**, **`ego_import_discovered_sources.csv`** (~112 listing у discover).
- Теги: **`audit_identity_effects.collect_expected_tags_from_text`** + таксономія; Love/Hate **не** зводиться до charge.
- **`docs/ego_data_layer.md`** (українською); оновлено **`docs/data_pipeline.md`**, **`docs/project_status.md`**.
- **`identities_seed.csv` / `identities_seed_auto.csv` не змінюються**; merge auto → **`ego_seed.csv` не виконується**; recommender / API / frontend **не** змінювались.

---

## MVP 0.8.2 — Word-ready coursework draft export

- **`scripts/export_coursework_docx.py`:** читає **`docs/coursework_full_draft.md`**, генерує **`reports/coursework_limbus_recommender_draft.docx`** (A4, Times New Roman 14, інтервал 1,5, поля 25/15/20/20 мм, відступ 1,25 см, вирівнювання по ширині); титульна сторінка ЧНУ; розриви сторінок перед основними розділами; таблиці Markdown → Word; placeholder-и рисунків; код — Courier New 10 pt.
- **`docs/coursework_docx_generation_report.md`:** статистика генерації, placeholder-и, застосоване форматування.
- Залежність експорту: **`python-docx`** (`pip install python-docx`).
- **`identities_seed.csv`**, recommender, API, frontend, interim CSV **не змінювались**.

---

## MVP 0.8.1 — coursework full draft preparation

- **`docs/coursework_full_draft.md`:** повна українська чернетка пояснювальної записки (розділи 1–6, висновки, джерела, додатки) за методологією ML lifecycle; таблиці з фактичними метриками; placeholder-и рисунків 1.1–6.1; акцент на **гібридному quality-aware recommender** (не нейромережа).
- **`docs/coursework_source_map.md`:** карта джерел по розділах (файли, CSV, рисунки/таблиці, статус редагування).
- **`docs/coursework_report_checklist.md`:** чекліст структури, форматування, повноти, демо та передачі керівнику.
- **`docs/coursework_terminology.md`:** глосарій доменних термінів українською.
- Оновлено **`docs/project_status.md`**, **`CHANGELOG.md`**.
- **`identities_seed.csv` не змінюється**; **`identities_seed_auto.csv` не змінюється**; recommender / API / frontend / demo dataset **не** змінювались; згенеровані CSV **не** перезаписувались.

---

## MVP 0.7.0 — quality-aware recommendation engine

- **`src/recommender/build_profiles.py`:** профілі збірок (bleed, rupture, tremor, sinking, burn, poise, charge) з core/secondary/passive/unique tags; Love/Hate **не** зводиться до charge.
- **`src/recommender/quality_aware_recommender.py`:** `load_identity_dataset`, `load_quality_report`, скоринг з урахуванням `quality_tier`, `audit_priority`, `is_verified`, зниженої ваги `passive_tags` (UNKNOWN / proposals); `recommend_identities`, `recommend_team`.
- **`scripts/demo_recommend_build.py`:** CLI-демо, український вивід, **`data/interim/recommendation_demo_results.csv`**.
- **`docs/recommender_mvp_0_7.md`:** опис алгоритму, обмежень і команд запуску.
- **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; merge/patch **не** виконується. Legacy **`src/recommender.py`** / **pseudo-score** не змінювались.

---

## MVP 0.8.0 — coursework report preparation package

- **`scripts/collect_coursework_metrics.py`:** зчитує interim CSV (seed, taxonomy, audit, passive, ego) і формує **`data/interim/coursework_dataset_metrics.csv`** (`metric`, `value`, `source_file`, `notes`); фіксує статуси шарів: **`current_identity_layer_status=frozen_for_mvp_with_known_limitations`**, **`current_ego_layer_status=schema_created_but_not_populated`**, **`current_recommender_status=data_pipeline_ready_for_quality_aware_scoring`**.
- Документація для пояснювальної записки (**40–60 сторінок**, українською): **`docs/coursework_report_outline.md`**, **`docs/coursework_report_materials.md`**, **`docs/coursework_figures_plan.md`**, **`docs/coursework_tables_plan.md`**.
- **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; merge/patch датасету **не** виконується; identity шар лишається **замороженим**; E.G.O — **лише схема** (`ego_seed.csv` без рядків даних).

---

## MVP 0.6.16 — passive tags extraction / audit / proposals (без зміни seed)

- **`scripts/extract_identity_passives_from_sources.py`:** витяг combat/support passive тексту з **`source_note`** (структуровані `passive_*` / `support_passive_*` поля) та, за наявності HTTP **`wiki.gg`**, з секцій **Combat Passive(s)** / **Support Passive**; записує **`data/interim/identity_passives_extracted.csv`**; визначає scope (**`active_combat_only`**, **`support_slot_only`**), унікальні механіки та team-synergy маркери; помилка однієї ідентичності **не** зупиняє весь прогін.
- **`scripts/audit_identity_passives.py`:** taxonomy-aware детектор passive tags (manual∪auto **`effect_tag_taxonomy*.csv`** + **`collect_expected_tags_from_text`** з правилом Love/Hate vs generic **`charge`**); формує **`identity_passive_tag_proposals.csv`** (лише допис/заміна з **`UNKNOWN_FROM_SOURCE`**, без видалення наявних тегів), **`identity_passive_unique_mechanics.csv`**, **`identity_passives_audit_summary.csv`**.
- **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; merge/patch seed **не** виконується; пропозиції готують майбутній безпечний passive patch після ручного рев’ю.

---

## MVP 0.6.15 — identity dataset freeze / final quality report

- Додано **`scripts/finalize_identity_dataset_report.py`**: запуск з кореня репозиторію; перевірки **`identities_seed.csv`**, **`identities_seed_auto.csv`**, шаблону колонок, таксономії (**`effect_tag_taxonomy*.csv`**); підпроцес **`audit_identity_effects.py`** та **`build_identity_review_queue.py`** для актуальних аудиту й черги; SHA256 **`identities_seed.csv`** до/після та порівняння **`is_verified`** по **`id_code`** (очікується без змін); **merge/patch seed не виконується**.
- Нові артефакти у **`data/interim/`**: **`identity_dataset_final_report.csv`** (рядок на **`id_code`** з **`quality_tier`**, **`recommended_future_action`**, підсумком аудиту); **`identity_dataset_quality_summary.csv`** (**`current_identity_layer_status=identity_dataset_frozen_for_mvp_with_known_limitations`**); **`identity_dataset_unresolved_issues.csv`** (агреговані теми обмежень).
- Документація: **`docs/identity_dataset_final_status.md`** (українською); оновлено **`docs/project_status.md`**, **`docs/data_pipeline.md`**, **`CHANGELOG.md`**.
- Відома розбіжність manual vs auto за **`id_code`** (один placeholder у auto): зафіксовано у звітах та документації; **seed CSV не змінювались** цим майлстоуном.

---

## MVP 0.6.12.3 — passive_tags patch (ручно схвалено, 4 ідентичності)

- Контекст: MVP **0.6.12.2** сформував файли пасивних пропозицій (**`identity_review_passive_proposal_next_5.csv`** тощо). З п’яти ідентичностей **чотири** мали **`apply_recommendation=apply_after_manual_review`** (людина вирішила застосувати після перегляду), одна — **`improve_importer_first`** (**Lobotomy Don Quixote** — не застосовано).
- У **`data/interim/identities_seed.csv`** оновлено лише **`passive_tags`** (та дописано **`source_note`**) для **`id_code`**: `t_corp_class_3_vdcu_staff_outis`; `r_corp_4th_pack_reindeer_hong_lu`; `w_corp_l3_cleanup_captain_outis`; `the_one_who_shall_grip_sinclair`. Якщо попереднє значення було порожнім або **`UNKNOWN_FROM_SOURCE`** — замінено на затверджений набір тегів; інакше теги **дописані** через **`;`**, без дублікатів, **lowercase snake_case**.
- Для кожної з чотирьох ідентичностей у **`source_note`** дописано: **`passive_review_patch_mvp_0_6_12_3: manually approved passive_tags patch from wiki-backed proposal; is_verified unchanged.`**
- **`lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote`** не змінювався (пасив потребує розбору імпортером / ручної декомпозиції); **`improve_importer_first`** не застосовувався.
- **`is_verified`** для жодного рядка не змінювався; ідентичності **не** позначалися як перевірені; **merge не виконувався** (ні з auto seed, ні масово).
- Резервна копія перед записом: **`data/interim/backups/identities_seed_before_passive_patch_next_5_<utc>.csv`** (конкретний timestamp — у звіті виконання / `project_status`).
- Після запису: **`python scripts/audit_identity_effects.py`**, **`python scripts/build_identity_review_queue.py`** (оновлення **`identity_effects_audit_*.csv`**, **`identity_review_queue_*.csv`**).

---

## MVP 0.6.12.4 — аудит: Love/Hate vs загальний Charge (лише звіти)

- **`scripts/audit_identity_effects.py`:** коли текст ефекту містить маркери унікальних механік (**Love/Hate**, **Love-Hate**, **Love and Hate**, **Love/Hate Count**, **Hysteria**, **Magical Arcana**), **`missing_expected_tag`** більше **не вимагає** загальних **`charge`** / **`charge_count`**, якщо після маскування вікі-бойлерплейту (**Unique Charge**, порівняльний блок *«Interacts the same way as normal Charge…»* включно з обрізаною закривною дужкою, **Charge Potency**) у тексті **не лишається** явного загального Charge / Charge Count.
- Додано опційні підказки тегів (**audit-only**, без автодопису в seed): **`love_hate`**, **`love_hate_count`**, **`hysteria`**, **`magical_arcana`** у **`TAG_TEXT_HINTS`**; якщо текст явно містить відповідний механізм, а тегів немає — **`optional_unique_mechanic_tag_missing`** з **`severity=low`** і рекомендацією *consider adding unique mechanic tag after manual review*.
- Після перегенерації: **`identity_effects_audit_report.csv`**, **`identity_effects_audit_summary.csv`**, **`identity_review_queue_*.csv`**. **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; **merge не виконується**; загальний **`charge`** у seed **не** додається автоматично.

---

## MVP 0.6.14 — аудит ефектів таксономічно (taxonomy-aware audit)

- **`scripts/audit_identity_effects.py`:** під час старту завантажує **`effect_tag_taxonomy.csv`** та **`effect_tag_taxonomy_auto.csv`**, об’єднує їх у один словник із **`drop_duplicates(tag, keep="first")`** після конкатенації (**manual перед auto** — перевірений шар має пріоритет при однаковому **`tag`**).
- Очікувані теги з короткого тексту ефекту: **`extract_effect_tags`** (імпортер) **∪** збіги фраз із таксономії (**`tag`**, **`display_name`**, **`aliases`** як **`;`‑розділений** список, без регістру). Короткі занадто загальні аліаси відфільтровані окремою логікою індексу фраз; збережено захист MVP **0.6.12.4** (**Love/Hate** vs загальний **`charge`** / **`charge_count`** після маскування вікі-бойлерплейту про Charge).
- Суворість **`missing_expected_tag`** залежить від **`category`** / **`scope`** таксономії та множини **`unique_mechanic`**: широкі модифікатори (**`damage_bonus`**, **`speed`***, **`healing`** тощо) знижуються до **`low`** там, де це закодовано; **`unique_mechanic`** здебільшого **`low`/опційно**; **`tag_missing_from_taxonomy`** (**`severity=medium`**) для токенів із seed‑полів тегів, яких немає в union таксономії (на поточному seed очікується **0** після MVP **0.6.13**).
- **Схема CSV не ламалась:** **`identity_effects_audit_report.csv`** / **`identity_effects_audit_summary.csv`** лишаються з тими ж колонками, що й раніше (**опційні taxonomy\_*** колонки не додавались**, щоб не чіпати downstream без потреби).
- Після прогону (**регенерація звітів**): **`identity_effects_audit_report.csv`** (**1843** рядки-порушення порівняно з консольним baseline **1049** для MVP **0.6.12.4** — зростання через збагачений набір очікувань із таксономії), **`identity_effects_audit_summary.csv`**, **`identity_review_queue_*.csv`**.
- **`identities_seed.csv` не змінюється`**; **`is_verified`** аудит не чіпає; **merge не виконується**; SHA256 seed до/після аудиту збігається (**`06d4acc3…`** у згенерованому прогоні).

---

## MVP 0.6.14.1 — зниження шуму taxonomy-aware аудиту

- **Шаблон і CSV таксономії:** до **`effect_tag_taxonomy_template.csv`**, **`effect_tag_taxonomy.csv`**, **`effect_tag_taxonomy_auto.csv`** додано опційні колонки **`audit_strength`**, **`audit_expected_when`**, **`audit_notes`** (значення сили: **`required`** / **`recommended`** / **`optional`** / **`context_only`**; для тегів **`*_count`** у manual за замовчуванням **`audit_expected_when=explicit_count`** — очікування лічильника лише за явним «Count» / «N+ Status» у тексті).
- **`scripts/audit_identity_effects.py`:** очікування з тексту фільтруються за **`audit_strength`**; **`context_only`** не потрапляє до індексу фраз і не створює **`missing_expected_tag`**; **`recommended`** знижує суворість на один рівень; **`optional`** для **`unique_mechanic`** дає **`optional_unique_mechanic_tag_missing`** (**`low`**), для інших категорій — **`missing_expected_tag`** (**`low`**); збережено маскування Love/Hate vs загального **`charge`** та **`tag_missing_from_taxonomy`**.
- Додаткове приглушення хибних збігів: маскування «пояснювальних» дужок у тексті перед taxonomy-scan; розширені стоп-слова для коротких аліасів (**`speed`**, **`heal`** тощо).
- Після прогону (**регенеровані звіти**): порівняно з MVP **0.6.14** (**1843** рядки загалом; **`missing_expected_tag`**: **1163**) — **`1683`** рядки загалом; **`missing_expected_tag`**: **989**; **`optional_unique_mechanic_tag_missing`**: **14**; **`high`**: **43** (без зростання); **`tag_missing_from_taxonomy`**: **0**; хибний **`charge`** для **Lobotomy Don Quixote** не повернувся.
- **`identities_seed.csv` не змінюється`**; **`is_verified`** не чіпається; **merge не виконується**.

---

## MVP 0.6.14.3 — імпортер таксономії зберігає колонки ``audit_*``

- **`scripts/import_tag_taxonomy_from_web.py`:** **`TAXONOMY_COLUMNS`** розширено до **18** колонок (**`audit_strength`**, **`audit_expected_when`**, **`audit_notes`** після **`is_verified`**).
- **`--mode seed`:** при наявному **`effect_tag_taxonomy.csv`** нормалізує порядок/набір колонок і **додає порожні ``audit_*`` лише якщо колонки бракувало**; існуючі значення **`audit_*` не перезаписуються**; нові рядки з **`manual_core_rows`** додаються лише для відсутніх **`tag`**.
- **`--mode web`:** **`effect_tag_taxonomy_auto.csv`** / **`effect_tag_taxonomy_sources.csv`** перед перезаписом копіюються в **`data/interim/backups/`**; авто-рядки містять **`audit_notes`** з маркерами (**`auto_imported_*`**, **`mined_from_seed_columns_*`**); **`audit_strength`**/**`audit_expected_when`** лишаються порожніми, якщо не задані.
- **`--mode audit-tags`:** перевірка наявності всіх колонок схеми, дублікатів **`tag`** у manual/auto, покриття тегів seed, окремий sanity-check **Love/Hate** vs **`charge`** у **`aliases`**; SHA256 **`identities_seed.csv`** до/після — без змін.
- **`identities_seed.csv` не змінюється`**; merge **не виконується**.

---

## MVP 0.6.14.2 — менше шуму ``tag_without_text_support``

- **`scripts/audit_identity_effects.py`:** для перевірки підтримки тега у тексті використовується **розширений корпус**: відповідний **`skill_*_effect_text_short`** / **`defense_skill_effect_text_short`**, **рядки `source_note`** за патернами skill_1…3 / defense_skill (включно з alt), значення **`status_tags`** та **`passive_tags`**, а також **інші** стислі тексти скілів/захисту на тому ж рядку seed (без повного сліпого скану всієї нотатки).
- Розширено **`TAG_TEXT_WAIVER_REGEX`** / аліаси (**`unbreakable`** ↔ **`unbreakable_coin`**, додаткові патерни для **coin/clash/base/final power**, **SP heal/loss**, **shield**, **speed**, **assist_defense**, **bloodfiend**, **shimmering_bloodfiend**, **damage_bonus**, **speed_scaling_damage**, **hp_heal**, тощо).
- **`tag_without_text_support`** не випускається для тегів з **`audit_strength`** **`optional`** / **`context_only`**; для **`recommended`** — **`low`**; для **`required`** і ядрового статусу (**`is_core_status`** у таксономії) без підтримки ніде в корпусі — **`medium`** (не **`high`**).
- Після прогону: **`1312`** рядки звіту (було **1683** у MVP **0.6.14.1**); **`tag_without_text_support`**: **186** (було **557**); **`high`**: **43** (без зростання); **`tag_missing_from_taxonomy`**: **0**; **Lobotomy Don Quixote** — без хибного **`charge`** **`missing_expected_tag`**.
- **`identities_seed.csv` не змінюється`**; **`is_verified`** не чіпається; **merge не виконується**.

---

## MVP 0.6.13 — taxonomy ефектів / статусів / унікальних механік

- **Шар таксономії:** **`data/interim/effect_tag_taxonomy_template.csv`** (15 колонок схеми); перевірений ядровий словник **`effect_tag_taxonomy.csv`** (**`is_verified=True`** для ручних рядків MVP); авто-артефакти **`effect_tag_taxonomy_auto.csv`** та діагностика **`effect_tag_taxonomy_sources.csv`**.
- **`scripts/import_tag_taxonomy_from_web.py`:** режими **`--mode seed`** (шаблон + базова manual-таксономія без перезапису наявних перевірених рядків), **`--mode web`** (спроба краулу wiki.gg через MediaWiki API з браузерним UA та фільтром **`ns=0`**; резерв HTML; fallback **неавтоматичного злиття** — доповнення рядками з **`EFFECT_TAG_RULES`** / regex імпортера та «mining» унікальних токенів із колонок тегів **`identities_seed*.csv`**), **`--mode audit-tags`** (порівняння тегів seed/auto з union taxonomy). Авто-файли перед перезаписом копіюються в **`data/interim/backups/`**.
- **Love/Hate** у manual-таксономії окремо від **`charge`** / **`charge_count`** (без небезпечного аліасування унікального ресурсу до загального Charge).
- **`identities_seed.csv`** та **`identities_seed_auto.csv` не змінюються**; рекомендер, аудит і **`pseudo-score`** у цьому майлстоуні **не** підключались до нової таблиці — лише підготовка даних для наступних кроків.

---

## MVP 0.6.12.1 — review patch (high-confidence `apply_safe` only)

- **`scripts/apply_review_patch_mvp_0_6_12_1.py`:** на основі **`identity_review_patch_proposal_next_5.csv`** застосовує **лише** рядки з **`confidence=high`** і **`apply_recommendation=apply_safe`** (**24** з **38** пропозицій MVP 0.6.12). Поля з тегами (`*_effect_tags`, `passive_tags`, `status_tags`, `ego_focus`): **`proposed_added_tags`** дописуються до наявних через **`;`**, без дублікатів і без видалення існуючих тегів (блок **`UNKNOWN_FROM_SOURCE`** як база для merge прибирається).
- До **`source_note`** для кожної із задіяних ідентичностей дописано маркер: **`review_patch_mvp_0_6_12_1: applied high-confidence apply_safe effect/passive tag proposals; is_verified unchanged.`**
- Резервна копія перед записом: **`data/interim/backups/identities_seed_before_review_patch_next_5_<utc>.csv`**. Цільові **`id_code`**: перші п’ять з review batch next-5 (без змін інших рядків seed).
- Після запису: **`python scripts/audit_identity_effects.py`**, **`python scripts/build_identity_review_queue.py`** (оновлення **`identity_effects_audit_*.csv`** та **`identity_review_queue_*.csv`**).
- **Не застосовано:** medium/low confidence, **`apply_after_manual_review`**, **`do_not_apply_yet`**, **`improve_importer_first`**. **`is_verified`** для жодного рядка не змінювався; **merge не виконувався**; перевірені ідентичності не розширювались.

---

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
