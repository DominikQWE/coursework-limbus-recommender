# Data pipeline та seed-шар

Цей документ описує **шар підготовки даних** для Identity seed у курсовому проєкті. Він **не** описує реалізацію рекомендацій, API-маршрутів, frontend або формул `pseudo-score`.

---

## Застосування механічного реєстру КТ-2 та КТ-3

Після приймання КТ-1 від 03.12.2026 команда `--components` чинного генератора читає локальний каталог LimbusDeck і створює запуск у `data/interim/mechanic_effects_staging/run_catalog_*`. У `mechanic_effects.jsonl` кожен рядок відповідає контракту `MechanicEffect`. `catalog_components.json` містить походження карток, числові поля компонентів, вихідні тексти, джерельні фрагменти, зв’язки `SkillRelation`, посилання на правила й причини прогалин. `audit.json` містить SHA-256 вхідних даних та результатів, показники, контрольні приклади й посилання на наявні опубліковані білди та відеодокази. [Формат і показники запуску](mechanics/catalog_effects_staging.md#застосування-реєстру-кт-2-та-кт-3).

Командний аналізатор читає конкретний знімок через `analyze_team(..., component_run=...)` або `--component-run` і перевіряє його SHA-256 та збіг із джерельними картками обраного складу. Для `battle_context` підтримуються `sin_stock` із відомими числами за Sin, `selected_skills` у підтвердженому порядку й `ego_passives_active` із ключами компонентів. Активація пасивки за цими даними й фактичне спрацювання окремого ефекту мають власні стани.

Актуальний знімок `run_catalog_8398cd776ce195a1` відтворюється з `--components --semantic-components`. Конвеєр накладає накопичені адресні записи на автоматично структурований `run_catalog_f4b75b2114da921b`. У `semantic_delta` він вимірює приріст щодо `run_catalog_7cd7aae6be8da3e9` і перевіряє збереження ID та незалежно підтверджених записів. Для позначених самодостатніх рядків інтерпретація повторно застосовується за точним збігом джерельного тексту, групи й області. Для Discard аналізатор використовує дані Dashboard за ключем компонента в `source_condition_facts`. `incomplete_component_keys` веде до конкретних прогалин картки. [Вхідні інтерпретації](../data/review/catalog_component_semantics.jsonl) · [Поточний аудит](../data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1/audit.json) · [Методика попереднього знімка](mechanics/catalog_effects_staging.md#масштабування-адресного-розбору-каталогу).

```powershell
.venv/Scripts/python.exe -B -X utf8 -m scripts.build_catalog_effects_staging --components --semantic-components
.venv/Scripts/python.exe -B -X utf8 -m src.recommender.team_mechanical_analysis --component-run data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1
```

## Командні розрахунки КТ-4

`analyze_team(active, support, ego, component_run=..., include_team_mechanics=True, battle_context=...)` додає `team_mechanics` версії `team_mechanics_v1`. `compare_team_mechanics(first, second)` приймає два такі блоки з однаковими `component_manifest_sha256` і `context_sha256`. Для ефектів, навичок, проєкцій подій, спільного бюджету E.G.O. та готовності компонентів він повертає `gained`, `lost` і `changed` із вихідними значеннями. Текст джерела доступний у результаті для пояснення.

| Поле | Як його використати |
|---|---|
| `effects` | Індекс за `effect_id` із джерельним компонентом, URL, SHA‑256, роллю, дією, тригером, отримувачем, величинами, умовами й партнерськими зв’язками. `potential`, `condition_status`, `activation` і прапорці верифікації описують окремі властивості. |
| `event_projections`, `status_checks`, `resource_stocks` | Числові наслідки й кінцеві запаси за явно переданими фактами. `projected` означає умовний результат проєкції. `ineligible` відображає виключену подію або вимогу. `unknown` і `null` зберігають брак фактів або підтриманого правила. Точні дроби з реєстру представлені парою `numerator` та `denominator`. |
| `skills`, `coverage`, `missing_entity_sources` | Джерельні характеристики й готовність входів. `nominal_all_heads` використовує наявну формулу зі знаковим Coin Power для номінального опису навички. |
| `ego_budget`, `sin_supply` | Кандидатні джерела афінностей і витрати вибраних E.G.O. за одним спільним запасом Sin без проміжної генерації. Фактичне використання E.G.O. має окремий невідомий стан. |
| `execution_effects`, `skill_form_projections` | Чинні проєкції виконання навичок, включно з Discard і замінами форми за наданими фактами. |

Опційні входи `battle_context` доповнюють наявні `sin_stock`, `selected_skills`, `ego_passives_active`, `source_condition_facts` і `recipient_facts`.

- `resource_stocks` приймає початкові записи з `resource_id`, `unit`, `amount` і `owner_id` для особистого запасу. `effect_events` застосовуються в заданому порядку. Кожна подія містить унікальний `change_id`, `effect_id` та явний `event`. Для адресних або обмежених дій передаються відповідні `target_id`, `coin_index`, `activations_in_period` і `facts`, зокрема `statuses_by_recipient`. Невирішена зміна запасу зупиняє числові проєкції, залежні від його подальшого значення.
- Для окремого ефекту, що читає `spend_effect_id`, подайте подію дебету раніше за залежну, з однаковим `execution_id` та відповідною монетою. Для кількох розв’язань однієї монети в межах навички вкажіть окремі `resolution_id`. Для удару чи Burst потрібна та сама `target_id`. Проєктор звіряє власника, джерельний компонент, ресурс, одиницю й фазу. `stock.receipt` зберігає фактичний дебет, а `resource_stocks[].initial_amount` — початковий запас. [Складені дії та перевірки](mechanics/compound_action_projection_2026-12-15.md)
- `status_checks` приймає `mechanic_id`, `event`, `state` та за потреби `recipient_id` і `skill`. Викликається чинний проєктор правил реєстру. Ці перевірки повертають наслідки заданого стану. Для послідовного аналізу статусів стан наступної події подається явно.
- `ego_modes` зіставляє slug спорядженого E.G.O. з `awakening` або `corrosion`. Аналізатор перевіряє спільний попит за відомих базових витрат цільового режиму. Для невирішеної знижки, варіанта оплати чи режиму бюджет лишається невідомим.

Для масштабування обчислюється точне кратне джерельного кроку, а також значення, однозначно визначене відомою верхньою межею. Дробовий випадок із невідомим округленням повертає `null`. Умови, бойові події та оплата є різними входами проєкції.

```powershell
.venv/Scripts/python.exe -B -X utf8 -m src.recommender.team_mechanical_analysis --component-run data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1 --team-mechanics
.venv/Scripts/python.exe -B -m pytest tests/test_catalog_effects_staging.py -k 'projects_stock_in_event_order or published_status_chains or status_lifecycle_for_other' -q --run-kind=integration
```

До CLI можна додати `--battle-context шлях.json`. Опубліковані активні склади Charge, Tremor і Sinking з LCB-підтримками, приклади E.G.O. та спостережувані сценарії відтворюються наявними тестами. [Поточний стан і результати](project_status.md).

## Ролі файлів (поточний стан після MVP 0.6.5 / … / **0.8.0** / **0.7.0**)

| Файл | Призначення |
|------|-------------|
| `data/interim/identities_seed_template.csv` | Еталонний порядок і набір колонок CSV для seed-рядків. |
| `data/interim/identities_seed.csv` | **Перевірений вручну seed** — джерело істини для продакшн-логіки курсового MVP. |
| `data/interim/identities_seed_auto.csv` | Кандидати після **автоматичного** імпорту з фан-ресурсів; у режимі **bulk** містить повний набір Identity з wiki.gg listing (після фільтрації хабів); усі рядки з `is_verified=False`. |
| `data/interim/identity_import_sources.csv` | Метадані та діагностика імпорту (URL, статус HTTP, `parsed_fields_count`, `missing_fields_count`, **`unknown_fields_count`**, `import_status`, `limitations_summary`). |
| `data/interim/identity_import_discovered_sources.csv` | Аудит bulk-discovery: `id_code_guess`, `display_name_guess`, `sinner_guess`, `source_priority`, `source_url`, `discovery_source_url`, `discovery_status`, `notes`. |
| `scripts/import_identities_from_web.py` | POC-скрипт імпорту: **requests** + **BeautifulSoup**; **`--mode test`** (три ідентіті) або **`--mode bulk`** (Category:Identities + опційний Fandom merge + метрики limbusdeck listing). Пріоритет URL на сторінку ідентіті: wiki.gg → fandom → limbusdeck (лише fallback; верстка deck не MediaWiki). |
| `data/interim/ego_seed_template.csv` | **MVP 0.7.1:** еталон **24 колонок** для шару E.G.O (risk, awakening/corrosion/passive, tag buckets, sin resources). |
| `data/interim/ego_seed.csv` | Verified E.G.O seed (порожній заголовок; auto **не** зливається автоматично). |
| `data/interim/ego_seed_auto.csv` | Auto-import E.G.O з wiki; усі рядки **`is_verified=False`**, **`importer_parser_version: 0.7.1_ego_poc`**. |
| `data/interim/ego_import_sources.csv` | Діагностика імпорту E.G.O (HTTP, parsed/missing/unknown fields). |
| `data/interim/ego_import_discovered_sources.csv` | Discovery з **Category:E.G.O** (wiki.gg). |
| `scripts/import_ego_from_web.py` | **MVP 0.7.1:** **`--mode test`** (5 E.G.O), **`--mode discover`**, **`--mode bulk-lite`**; wiki.gg → fandom; **не** змінює `identities_seed.csv`. |
| `scripts/compare_identity_seed_rows.py` | Порівняння manual vs auto за `id_code`; генерує лише звіти CSV, **не** змінює verified seed. |
| `scripts/merge_reviewed_identities.py` | **MVP 0.6.7:** переносить **обрані** рядки з auto у manual за явним `--id` / `--ids`; **`--dry-run`** без запису; **`--update-existing`** потрібен для перезапису наявного `id_code`; перед записом **`identities_seed_before_merge_<utc>.csv`** у `data/interim/backups/`. |
| `data/interim/merge_review_log.csv` | Дописуваний журнал merge/dry-run/skip: timestamp, action, id_code, backup_path, `marked_verified`, тощо. |
| `data/interim/identity_seed_comparison_report.csv` | Звіт по кожному полю: `manual_value`, `auto_value`, `comparison_status`, `severity`, `recommendation`. |
| `data/interim/identity_seed_review_candidates.csv` | Зведення по Identity: лічильники конфліктів, невідомих значень, пріоритет рев’ю. |
| `data/interim/identity_seed_conflict_inspection.csv` | Лише `conflict` / `tag_set_inclusion_diff`: `field_group`, `likely_reason`, рекомендоване джерело й дія для рев’ю (MVP 0.6.5.2). |
| `scripts/audit_identity_effects.py` | **MVP 0.6.8:** аудит полів skill/defense effect text/tags, `passive_tags`, `status_tags`, фрагментів `source_note` та `source_url`; **не** змінює `identities_seed.csv`. **MVP 0.6.12.4:** знімає хибні **`missing_expected_tag`** для загального **`charge`**/**`charge_count`** у контексті Love/Hate / Hysteria / Magical Arcana (після маскування Charge-бойлерплейту). **MVP 0.6.14:** taxonomy CSV **manual∪auto**; очікування з тексту = **`extract_effect_tags`** ∪ фрази таксономії; **`tag_missing_from_taxonomy`**. **MVP 0.6.14.1:** **`audit_strength`** / **`audit_expected_when`** з таксономії для очікувань. **MVP 0.6.14.2:** **`tag_without_text_support`** сканує полевий корпус (стислі тексти + релевантні рядки **`source_note`** + **`status_tags`**/**`passive_tags`**) і розширені regex-еквіваленти; без **`high`** лише від цього типу. |
| `data/interim/identity_effects_audit_report.csv` | Детальні знахідки аудиту (поле, `issue_type`, `severity`, рекомендація). |
| `data/interim/identity_effects_audit_summary.csv` | Одне зведення на `id_code`: лічильники порушень і `audit_priority`. |
| `scripts/build_identity_review_queue.py` | **MVP 0.6.10:** будує CSV-черги ручного рев’ю за результатами аудиту; **не** змінює seed. |
| `data/interim/identity_review_queue_high.csv` | Ідентіті з високим пріоритетом рев’ю (`audit_priority=high` або `high_issues>0`), відсортовані для роботи людини. |
| `data/interim/identity_review_queue_fields.csv` | Лише **high/medium** знахідки аудиту для ідентичностей із high-черги + колонка підказки перевірки. |
| `data/interim/identity_review_queue_summary.csv` | Зведення метрик черги (`metric`, `value`). |
| `data/interim/identity_review_patch_proposal_next_5.csv` | Звіт MVP **0.6.12**: пропозиції патчу полів seed для першої п’ятірки high-черги (confidence / apply_recommendation / запропоновані теги). |
| `scripts/apply_review_patch_mvp_0_6_12_1.py` | MVP **0.6.12.1:** з **`identity_review_patch_proposal_next_5.csv`** застосовує **лише** рядки **`confidence=high`** та **`apply_recommendation=apply_safe`** до **`identities_seed.csv`**; дописує **`source_note`**; створює **`identities_seed_before_review_patch_next_5_<utc>.csv`**; потім **`audit_identity_effects.py`** і **`build_identity_review_queue.py`**. Medium/low/manual/importer пропозиції **не** застосовує; **`is_verified`** не змінює; merge **не** виконує. |
| `data/interim/identity_review_passive_proposal_next_5.csv` | MVP **0.6.12.2:** звіт пасивних пропозицій для першої п’ятірки high-черги (поля confidence / apply_recommendation / запропоновані passive tags); **сам по собі seed не змінює**. |
| `data/interim/backups/identities_seed_before_passive_patch_next_5_<utc>.csv` | MVP **0.6.12.3:** резервна копія **`identities_seed.csv`** **перед** ручно схваленим оновленням **`passive_tags`** для чотирьох ідентичностей із passive proposal batch; merge **не** виконується. |
| `data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv` | **Резервна копія** перевіреного manual seed після відновлення (байт-в-байт знімок `identities_seed.csv` на момент checkpoint); **не** замінює робочий файл і **не** джерело істини для runtime — джерело істини лишається `identities_seed.csv`. |
| `data/interim/effect_tag_taxonomy_template.csv` | **MVP 0.6.13:** еталонні колонки таксономії тегів; **MVP 0.6.14.1:** додано **`audit_strength`**, **`audit_expected_when`**, **`audit_notes`** для керування очікуваннями аудиту. |
| `data/interim/effect_tag_taxonomy.csv` | **MVP 0.6.13:** перевірений вручну ядровий словник тегів (`is_verified=True` для curated baseline); **не** автоматично перезаписується при повторному `--mode seed`. |
| `data/interim/effect_tag_taxonomy_auto.csv` | **MVP 0.6.13:** авто-рядки (`is_verified=False`) з краулу wiki.gg / резервних шляхів / правил імпортера / видобування тегів із колонок seed — **без** автоматичного merge у verified taxonomy. |
| `data/interim/effect_tag_taxonomy_sources.csv` | **MVP 0.6.13:** журнал спроб завантаження (HTTP, тип джерела, короткий detail). |
| `scripts/import_tag_taxonomy_from_web.py` | **MVP 0.6.13:** `--mode seed` \| `web` \| `audit-tags`; перед `--mode web` створюються backups **`effect_tag_taxonomy_*_before_web_<utc>.csv`** у `data/interim/backups/`. **MVP 0.6.14.3:** **`TAXONOMY_COLUMNS`** включає **`audit_strength`**, **`audit_expected_when`**, **`audit_notes`**; **`--mode seed`** нормалізує CSV і **не перезаписує** наявні audit-поля manual; auto-рядки отримують **`audit_notes`** (джерело імпорту). |
| `scripts/finalize_identity_dataset_report.py` | **MVP 0.6.15:** одноразова валідація seed/template/taxonomy, регенерація **`audit_identity_effects.py`** + **`build_identity_review_queue.py`**, запис **`identity_dataset_final_report.csv`**, **`identity_dataset_quality_summary.csv`**, **`identity_dataset_unresolved_issues.csv`**; SHA256 **`identities_seed.csv`** до/після; **`identities_seed*.csv` не змінює**; merge **не** виконується. |
| `data/interim/identity_dataset_final_report.csv` | **MVP 0.6.15:** один рядок на **`id_code`**: підсумок аудиту, **`quality_tier`**, **`recommended_future_action`**. |
| `data/interim/identity_dataset_quality_summary.csv` | **MVP 0.6.15:** метрики якості та **`current_identity_layer_status`**. |
| `data/interim/identity_dataset_unresolved_issues.csv` | **MVP 0.6.15:** агреговані теми обмежень (не кожен рядок аудиту). |
| `docs/identity_dataset_final_status.md` | **MVP 0.6.15:** опис заморозки identity шару українською. |
| `scripts/extract_identity_passives_from_sources.py` | **MVP 0.6.16:** витяг passive/support passive з **`source_note`** і **wiki.gg**; **`identity_passives_extracted.csv`**; seed **не** змінює. |
| `scripts/audit_identity_passives.py` | **MVP 0.6.16:** taxonomy-aware passive tag proposals, unique mechanics report, audit summary; seed **не** змінює. |
| `data/interim/identity_passives_extracted.csv` | **MVP 0.6.16:** витягнуті імена/вимоги/тексти passives, scope, унікальні механіки. |
| `data/interim/identity_passive_tag_proposals.csv` | **MVP 0.6.16:** пропозиції **`passive_tags`** (`confidence`, `apply_recommendation`); без автопатчу seed. |
| `data/interim/identity_passive_unique_mechanics.csv` | **MVP 0.6.16:** рядок на кожну виявлену унікальну механіку в passive тексті. |
| `data/interim/identity_passives_audit_summary.csv` | **MVP 0.6.16:** метрики passive extraction/proposals. |
| `scripts/collect_coursework_metrics.py` | **MVP 0.8.0:** агрегує метрики з interim CSV для курсового звіту; seed **не** змінює. |
| `data/interim/coursework_dataset_metrics.csv` | **MVP 0.8.0:** `metric` / `value` / `source_file` / `notes` для таблиць у звіті. |
| `docs/coursework_report_outline.md` | **MVP 0.8.0:** зміст пояснювальної записки (українською, 40–60 с.). |
| `docs/coursework_report_materials.md` | **MVP 0.8.0:** готові формулювання та пояснення метрик. |
| `docs/coursework_figures_plan.md` | **MVP 0.8.0:** план рисунків (архітектура, pipeline, passive, E.G.O). |
| `docs/coursework_tables_plan.md` | **MVP 0.8.0:** план таблиць і джерела CSV. |
| `src/recommender/build_profiles.py` | **MVP 0.7.0:** профілі збірок (bleed, rupture, …). |
| `src/recommender/quality_aware_recommender.py` | **MVP 0.7.0:** quality-aware скоринг і recommend_identities / recommend_team. |
| `scripts/demo_recommend_build.py` | **MVP 0.7.0:** CLI-демо рекомендацій; seed **не** змінює. |
| `data/interim/recommendation_demo_results.csv` | **MVP 0.7.0:** експорт демо-рекомендацій. |
| `docs/recommender_mvp_0_7.md` | **MVP 0.7.0:** опис recommender українською. |

Демонстраційний датасет для рекомендера (`data/raw/identities_sample.csv` тощо) — окремий контур; він **не** замінює seed pipeline вище.

**MVP 0.6.6 (bulk):** Усі bulk-рядки лишаються **`is_verified=False`**; **`identities_seed.csv` не змінюється** і **не зливається** з auto автоматично. Перед перезаписом `identities_seed_auto.csv` / `identity_import_sources.csv` створюються резервні копії в `data/interim/backups/` з префіксами `identities_seed_auto_before_bulk_*` та `identity_import_sources_before_bulk_*`.

**MVP 0.6.7 (reviewed merge):** Перенесення в **`identities_seed.csv`** лише через **`merge_reviewed_identities.py`** і лише для зазначених **`id_code`**. За замовчуванням нові рядки мають **`is_verified=False`**; **`--mark-verified`** встановлює **`True`** після явної перевірки людиною. Автоматичний повний merge усіх auto-рядків **заборонений**.

**MVP 0.6.8 (effects audit):** Після того як усі `id_code` присутні в seed, окремо відстежується **якість коротких описів ефектів і тегів** (на відміну від наявності рядка або збігу manual/auto). Скрипт аудиту генерує лише звіти CSV; покращення парсера або ручне редагування seed виконуються в окремих кроках і **не** робляться автоматично цим майлстоуном.

**MVP 0.6.9 (tag extraction + audit alignment):** У **`import_identities_from_web.py`** розширено правила **`extract_effect_tags`** (фрази + regex). **`audit_identity_effects.py`** для перевірки «текст ↔ теги» використовує той самий **`extract_effect_tags`**, щоб уникнути хибних `missing_expected_tag`; додано аліаси та пом’якшені перевірки passive/support passive у `source_note`. Після **`--mode bulk`** оновлюються **`identities_seed_auto.csv`** та **`identity_import_sources.csv`**; manual seed і **`is_verified`** лишаються недоторканими; merge **не** виконується.

**MVP 0.6.10 (review queue):** Після **`audit_identity_effects.py`** скрипт **`build_identity_review_queue.py`** формує три CSV для пріоритизації ручного перегляду ефектів/пасивів; seed і **`is_verified`** не змінюються.

**MVP 0.6.12.1 (conditional patch):** Після звітного файлу **`identity_review_patch_proposal_next_5.csv`** скрипт **`apply_review_patch_mvp_0_6_12_1.py`** може **обрано** оновити **`identities_seed.csv`** лише для узгоджених **`high` + `apply_safe`** рядків пропозицій (решта пропозицій ігнорується). Це **не** маркує ідентичності як перевірені і **не** є merge з auto seed.

**MVP 0.6.12.3 (manual passive_tags patch):** На основі звітів MVP **0.6.12.2** до **`identities_seed.csv`** внесено **лише** узгоджені людиною **`passive_tags`** для **чотирьох** `id_code` (рядок **`lobotomy_e_g_o_in_the_name_of_love_and_hate_don_quixote`** навмисно не змінювався через **`improve_importer_first`**). Якщо попередній **`passive_tags`** був порожнім або **`UNKNOWN_FROM_SOURCE`**, він **замінюється** затвердженим списком; інакше теги **дописуються** без дублікатів. У **`source_note`** додається маркер **`passive_review_patch_mvp_0_6_12_3`**. **`is_verified`** не змінюється; merge **не** виконується; після запису — **`audit_identity_effects.py`** та **`build_identity_review_queue.py`**.

**MVP 0.6.12.4 (audit: Love/Hate vs Charge):** Оновлено лише **`audit_identity_effects.py`** і CSV-звіти аудиту/черги. Seed **не** патчиться; **`charge`** у полях seed **не** додається автоматично; **`is_verified`** не змінюється; merge **не** виконується. Після прогону аудит друкує SHA256 **`identities_seed.csv`** до/після (очікується збіг).

**MVP 0.6.13 (effect/status tag taxonomy):** Додається окремий шар CSV для узгодженої номенклатури тегів (core statuses vs unique mechanics, **`Love/Hate` окремо від generic Charge**). **`identities_seed.csv`** і **`identities_seed_auto.csv` не змінюються**; авто-таксономія **не** зливається в перевірену без рев’ю.

**MVP 0.6.14 (taxonomy-aware effects audit):** **`audit_identity_effects.py`** читає manual + auto taxonomy (manual перший при об’єднанні), використовує **`display_name` / `aliases` / фрази** для узгодження тексту з очікуваними тегами та **`category`/`scope`** для пом’якшення хибних спрацьовувань; збережено правило **Love/Hate vs загальний Charge**. Формат **`identity_effects_audit_report.csv`** / **`identity_effects_audit_summary.csv`** не змінювався (без нових обов’язкових колонок). Після прогону оновлюються **`identity_review_queue_*.csv`**; seed і **`is_verified`** лишаються недоторканими; merge **не** виконується.

**MVP 0.6.14.1 (taxonomy audit controls):** Колонки **`audit_strength`** (**`required`/`recommended`/`optional`/`context_only`**) та **`audit_expected_when`** (наприклад **`explicit_count`** для **`*_count`**) у **`effect_tag_taxonomy*.csv`** керують тим, чи фраза таксономії може створити **`missing_expected_tag`**, з якою суворістю, і чи слід ігнорувати шумні збіги (**`context_only`** не входить до phrase-index очікувань). Додано маскування довгих/бойлерплейтних фрагментів у дужках перед taxonomy-scan. Seed і **`is_verified`** не змінюються; merge **не** виконується.

**MVP 0.6.14.2 (tag vs text support corpus):** Перевірка **`tag_without_text_support`** використовує розширений контекст (полевий короткий текст + сегменти **`source_note`** за skill/defense + **`status_tags`**/**`passive_tags`** + суміжні стислі описи ефектів), додаткові regex-еквіваленти слів для частих тегів і правила суворості за **`audit_strength`** (без **`high`** лише від цього типу порушення). Seed не змінюється; merge **не** виконується.

**MVP 0.6.14.3 (taxonomy importer + audit columns):** **`import_tag_taxonomy_from_web.py`** читає/писати taxonomy CSV з колонками **`audit_*`**; майбутні **`--mode seed`/`web`** не відкидають ці поля; **`identities_seed.csv`** не чіпається.

**MVP 0.6.15 (identity dataset freeze — лише звіти):** **`finalize_identity_dataset_report.py`** підтверджує структурну цілісність seed і таксономії, оновлює аудит і черги рев’ю, формує три підсумкові CSV та консольний звіт; **`identities_seed.csv`** і **`identities_seed_auto.csv`** лишаються незмінними; **`is_verified`** не змінюється; автоматичний merge **не** виконується. Відома розбіжність одного **`id_code`** між manual (**`liu_assoc_south_section_4_ry_sh`**) та auto (**`unknown_from_source`**) документована в **`identity_dataset_unresolved_issues.csv`** та **`docs/identity_dataset_final_status.md`** (не виправлялась у межах 0.6.15).

**MVP 0.7.0 (quality-aware recommender):** Читає **`identities_seed.csv`** + **`identity_dataset_final_report.csv`** (+ passive proposals для ваги пасивів). Не вимагає ідеальних `passive_tags`. **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; merge **не** виконується. Legacy **`src/recommender.py`** (pseudo-score) — окремий контур.

```bash
python scripts/demo_recommend_build.py --profile bleed --top-n 10
python scripts/demo_recommend_build.py --profile tremor --team-size 6
python scripts/demo_recommend_build.py --all-demos
```

**MVP 0.7.2 (E.G.O у recommender):** **`ego_recommender.py`** + **`include_ego`** у **`quality_aware_recommender`**; **`ego_recommendation_demo_results.csv`**; проксі sin generation з skill slots; **не** змінює seed CSV.

**MVP 0.7.3 (combinatorial optimizer):** **`combinatorial_optimizer.py`** — beam/greedy пошук команд із пулу кандидатів, team-level bonuses (tag coverage, unique mechanics, sin proxy, optional E.G.O); **`demo_optimize_build.py`** → **`build_optimization_demo_results.csv`**, **`build_optimization_team_details.csv`**; **не** змінює seed CSV.

**MVP 0.7.4 (proxy evaluation):** **`evaluation.py`** + **`evaluate_recommendations.py`** — offline метрики без ground truth (`overall_proxy_score`, coverage, risk, explainability); **`recommendation_evaluation_summary.csv`**, **`recommendation_evaluation_profile_details.csv`**; **не** змінює seed CSV.

**MVP 0.7.5 (demo readiness):** **`run_full_demo.py`** — один прогон recommend + optimize + evaluate; **`final_demo_summary.csv`**, **`final_demo_profile_results.csv`**; документація **`demo_scenario.md`**, **`demo_commands.md`**, **`demo_explanation_for_supervisor.md`**; **не** змінює seed CSV.

**MVP 0.7.1 (E.G.O import POC):** **`import_ego_from_web.py`** імпортує E.G.O з wiki.gg у **`ego_seed_auto.csv`**; розширена схема **`ego_seed_template.csv`** (24 колонки); discovery **`ego_import_discovered_sources.csv`**; теги через таксономію + **`collect_expected_tags_from_text`**. **`ego_seed.csv`** (verified) лишається порожнім; merge auto → verified **не** виконується. **`identities_seed.csv`** не змінюється.

**MVP 0.8.0 (coursework report package — лише документація та метрики):** **`collect_coursework_metrics.py`** збирає показники з наявних CSV у **`coursework_dataset_metrics.csv`**; готує outline/materials/figures/tables plans для звіту **40–60 сторінок**. **`identities_seed.csv`**, **`identities_seed_auto.csv`**, recommender, API, frontend, demo dataset **не** змінюються; **`is_verified`** не чіпається; merge/patch **не** виконується. Identity шар — **frozen**; E.G.O — **auto POC** (`ego_seed_auto.csv` після test import).

Запуск:

```bash
python scripts/collect_coursework_metrics.py
```

**MVP 0.6.16 (passive extraction / proposals — без зміни seed):** **`extract_identity_passives_from_sources.py`** читає **`identities_seed.csv`** і таксономію, витягує passive текст (спочатку **`source_note`**, потім **wiki.gg** за **`source_url`**), записує **`identity_passives_extracted.csv`**. **`audit_identity_passives.py`** будує taxonomy-aware пропозиції **`passive_tags`** (без видалення наявних тегів; заміна лише коли поточне значення **`UNKNOWN_FROM_SOURCE`**), звіт унікальних механік і **`identity_passives_audit_summary.csv`**. Love/Hate **не** нормалізується до generic **`charge`**. Scope: **`active_combat_only`** для combat passives, **`support_slot_only`** для support passive. **`identities_seed.csv` не змінюється**; **`is_verified`** не чіпається; merge **не** виконується.

Запуск (з кореня репозиторію):

```bash
python scripts/extract_identity_passives_from_sources.py
python scripts/audit_identity_passives.py
```

**Safety checkpoint (2026):** verified seed було відновлено після випадкового `git checkout` на `identities_seed.csv` (повернення до одного рядка в HEAD). Відновлений стан: **5** verified рядків, **62** колонки в тому ж порядку, що й у шаблоні; **без** auto merge і **без** перезапису з `identities_seed_auto.csv`. Копія збережена за шляхом вище.

---

## MVP 0.6.4 — що зроблено

1. Додано runnable Python-імпортер: `scripts/import_identities_from_web.py`.
2. Імпортер записує кандидатів у `identities_seed_auto.csv` з тим самим порядком колонок, що й у `identities_seed_template.csv`.
3. Для кожного авто-рядка: `is_verified=False`, заповнені `source_url` та `source_note` (метадані імпорту та обмеження).
4. Імпортер **не** перезаписує і **не** зливається з `identities_seed.csv`.
5. У `requirements.txt` додано: `requests`, `beautifulsoup4`.

---

## Правила нормалізації та семантики полів (для документації й рев’ю)

Ці правила узгоджені з доменними нотатками проєкту; технічні імена колонок лишаються **англійськими**.

- **`x3` / `x2` / `x1` / `x0` біля назви скілу** — це **кількість копій скілу в колоді** (`skill_*_copies`), а **не** кількість монет (`skill_*_coin_count`).
- **Кількість монет** визначається за іконками монет або за секціями **Coin I / Coin II / Coin III / Coin IV** у структурованому описі скілу.
- Якщо монета **існує**, але для неї **немає окремого переліченого ефекту**, записувати як **«no additional listed effect»**, а не як `UNKNOWN_FROM_SCREENSHOT`.
- **`UNKNOWN_FROM_SOURCE`** — поле з фан-ресурсу **не** видно або **не** інтерпретується однозначно з HTML/тексту без здогадок.
- **`UNKNOWN_FROM_SCREENSHOT`** — скрін обрізаний, нечитабельний або неповний (типово для ручного шляху з ігрових знімків).
- **«Res» під назвою passive / support passive біля іконки гріха** нормалізується як вимога ресурсу **«X [Sin] owned»**, а **не** як опір від шкоди.
- **Опір від шкоди (damage resistances)** береться **лише** з блоку Summary / Resistances, а не з пасивів.
- **Звичайні combat passives** — область застосування **`active_combat_only`**.
- **Support passive** — **`support_slot_only`**.
- Інтерпретація іконок захисту:
  - лише щит → **Guard**;
  - щит + меч → **Counter**;
  - кругова стрілка → **Evade**.

---

## Відомі обмеження автоімпорту (POC)

- Поле **`atk`** часто навмисно залишається **порожнім**, якщо джерело його явно не дає в тій же формі, що й seed.
- **`skill_*_base_power`** у авто-рядках може залишатися **`UNKNOWN_FROM_SOURCE`**, якщо HTML не дає однозначного значення без здогадок.
- Рядки з `identities_seed_auto.csv` — **кандидати**; перед будь-яким merge потрібне **людське рев’ю**.

---

## MVP 0.6.5 — порівняння та рев’ю (завершено)

1. Скрипт `scripts/compare_identity_seed_rows.py` завантажує **pandas**-таблиці з manual seed, auto seed і шаблону; опційно — `identity_import_sources.csv`.
2. Перевіряється наявність `id_code` та **точна відповідність** списку колонок шаблону для manual і auto.
3. Для кожного `id_code` з auto: якщо рядка немає в manual — у звіті статус **`new_auto_candidate`** по всіх полях; якщо є — порівняння поле за полем.
4. **Шумозниження:** частина відмінностей класифікується не як `conflict`, а як очікувані або технічні (див. статуси нижче). У **`identity_seed_review_candidates.csv`** поле **`conflict_count`** і **`review_priority=high`** базуються лише на **реальних** `conflict`; додано лічильники `expected_difference_count`, `auto_source_available_count`, `tag_set_same_count`, `text_similar_count`, `meaningful_unknown_count`.

Додаткові статуси порівняння (англійські імена — як у CSV **`comparison_status`**):

- **`manual_verified_auto_unverified`** — для поля `is_verified`: manual `True`, auto `False` (очікувано для кандидатів auto).
- **`expected_difference`** — наприклад різні HTTP `source_url`, різниця довгих `source_note`, доменні метадані.
- **`auto_source_available`** — у manual немає придатного URL (порожньо / UNKNOWN), у auto є HTTP-посилання (можна розглянути копіювання після рев’ю).
- **`tag_set_same`** — множини тегів збігаються після нормалізації (trim, lowercase, пробіли → `_`, порядок неважливий).
- **`tag_set_inclusion_diff`** — одна множина тегів є **строгим підмножиною** іншої (не класифікується як повний симетричний конфлікт); у рекомендації вказані `manual_only_tags` / `auto_only_tags`.
- **`text_similar`** — рядки збігаються після простої нормалізації (lowercase, згортання пробілів, апострофи/тире без fuzzy-бібліотек).

Числові поля (список у скрипті): порівняння після приведення до числа (`4` ≡ `4.0`). Для **`auto_unknown`** при наявності перевіреного значення в manual **`severity`** знижено до **`low`** (manual лишається джерелом істини). **`UNKNOWN_OR_NOT_APPLICABLE`** дає м’якший **`severity`**, ніж “сильні” невідомі маркери.

5. Текстові поля (за замовчуванням): спочатку точний рядок після `strip()`, інакше проста текстова нормалізація → **`text_similar`** або **`conflict`**.
6. Порожні значення: `""`, `NaN`, `None`. Невідомі маркери: `UNKNOWN_FROM_SOURCE`, `UNKNOWN_FROM_SCREENSHOT`, `UNKNOWN_OR_NOT_APPLICABLE`.
7. **`severity`**: для пріоритетних полів лише справжній **`conflict`** підсилюється до **`high`**; для пріоритетних полів `manual_empty_auto_filled` та включних відмінностей тегів — до **`medium`** де передбачено правилами скрипта.
8. Скрипт **не записує** `identities_seed.csv`; auto-merge у перевірений seed **заборонений**. **`source_url`** з auto можна використовувати як підказку джерела при рев’ю.

Запуск:

```bash
python scripts/compare_identity_seed_rows.py
```

Аудит ефектів і пасивів (після розширення seed):

```bash
python scripts/audit_identity_effects.py
```

Черга ручного рев’ю за результатами аудиту:

```bash
python scripts/build_identity_review_queue.py
```

---

### MVP 0.6.5.2 — conflict inspection

Після побудови основних звітів той самий скрипт створює **`data/interim/identity_seed_conflict_inspection.csv`** — підмножина рядків із **`comparison_status`** у множині **`{conflict, tag_set_inclusion_diff}`**.

Призначення:

- згрупувати поля за **`field_group`** (`core_identity`, `stats`, `skill_*`, `defense`, `tags`, `source`, `other`);
- запропонувати **`likely_reason`** (формулювання ефектів, парсинг монет/копій, нормалізація тегів тощо);
- вказати **`recommended_source`** (типово **`manual_verified_seed`**; **`auto_after_review`** для `source_url` тощо) та **`recommended_action`** (перегляд, доробка парсера, перевірка вікики тощо).

Це допомагає відокремити **реальні розходження даних** від уже відфільтрованого «шуму» в основному звіті й прийняти рішення без автоматичного злиття у **`identities_seed.csv`**.

---

### MVP 0.6.5.3 — уточнення парсера за conflict inspection

Зміни лише в **`scripts/import_identities_from_web.py`** та повторній генерації **`identities_seed_auto.csv`** / **`identity_import_sources.csv`**.

Коротко про правила (узгоджено з `source_note` auto-рядків):

- **`uptie_tier`:** римські (`IV`→`4` тощо) + парсинг лише з тексту **до** заголовка **`Skills`** (щоб відсікти «Uptie Tier III+», «Uptie N Animation», `Hardblood III` тощо); без впевненого значення — `UNKNOWN_FROM_SOURCE`.
- **`skill_*_attack_weight` / `defense_skill_attack_weight`:** тільки явне число біля *Atk Weight* у тексті; без цифри (лише іконка) не підбирається з HTML-«хвоста» після `SkillAttack.png`.
- **`skill_*_coin_count`:** останній блок іконок `Coin.png` перед маркером атаки; **`Amt. x0`** відсікає альтернативний опис у тій же панелі після базового **`Amt. xN`**.
- **`skill_*_unbreakable_coin_count`:** лічильник за HTML **`<img alt="…Unbreakable…Coin…">`** у обрізаній панелі.
- **`extract_effect_tags`:** розширені ключові слова / regex; обрізання тултип-енциклопедії Bloodfeast/Hardblood; **`atk_weight_scaling`** лише за умовами на кшталт «Before Attack … Atk Weight +».
- **`faction` / `ego_focus`:** dedupe, trim, зняття крапки в кінці сегмента для ключа, сортування для стабільності.
- **`source_note`:** `importer_parser_version: 0.6.5.3`, `source_type: web_auto_import`, правила **skill_copy_vs_coin**, **passive_scope**, **passive_res_requirement**, **defense_icon**.

**`identities_seed.csv`** не змінюється імпортером і не зливається з auto автоматично.
