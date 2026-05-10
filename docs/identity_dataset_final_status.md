# Фінальний статус шару Identity (MVP 0.6.15)

Документ фіксує **заморозку identity dataset для coursework MVP**: повнота каталогу, інфраструктура контролю якості та **відомі обмеження**. Це **не** означає, що кожна ідентичність або кожен skill/passive ефект повністю перевірені вручну.

---

## 1. Фінальний статус набору Identity

- У **`data/interim/identities_seed.csv`** присутні **175** рядків ідентичностей (джерело істини для MVP).
- У **`data/interim/identities_seed_auto.csv`** також **175** рядків; більшість відповідають manual за **`id_code`**, але є **одна відома розбіжність наборів `id_code`** (див. нижче та **`identity_dataset_unresolved_issues.csv`**): у manual є **`liu_assoc_south_section_4_ry_sh`**, у auto на відповідному місці зафіксовано placeholder **`unknown_from_source`**.
- Дублікатів **`id_code`** усередині кожного з файлів **немає** (**0**).
- Колонки manual та auto **узгоджені з** **`identities_seed_template.csv`** (**62** колонки).
- **`is_verified=True`** лише у **5** рядках (цільово перевірені); **`170** рядків мають **`is_verified=False`** (автоімпорт / очікування подальшого рев’ю без обов’язку для MVP).

Скрипт звітності (**без зміни seed**): **`scripts/finalize_identity_dataset_report.py`** — перевірки, регенерація аудиту/черги, CSV-звіти та підсумок у консолі.

---

## 2. Що завершено

- Повний **каталог ідентичностей** на рівні структури CSV та **`id_code`** для coursework MVP (**175** записів у verified seed).
- **Таксономія тегів ефектів / статусів**: **`effect_tag_taxonomy.csv`** + **`effect_tag_taxonomy_auto.csv`** з повним набором колонок (включно з **`audit_strength`**, **`audit_expected_when`**, **`audit_notes`**).
- **Аудит якості полів ефектів і пасивів**: **`scripts/audit_identity_effects.py`** → **`identity_effects_audit_report.csv`**, **`identity_effects_audit_summary.csv`**.
- **Черга ручного рев’ю**: **`scripts/build_identity_review_queue.py`** → **`identity_review_queue_high.csv`** та пов’язані файли.
- **Фінальні зведення майлстоуну 0.6.15**:
  - **`identity_dataset_final_report.csv`** — один рядок на ідентичність з **`quality_tier`**, **`recommended_future_action`**, підсумком аудиту.
  - **`identity_dataset_quality_summary.csv`** — метрики та **`current_identity_layer_status=identity_dataset_frozen_for_mvp_with_known_limitations`**.
  - **`identity_dataset_unresolved_issues.csv`** — агреговані теми обмежень (не кожен рядок аудиту).

SHA256 **`identities_seed.csv`** перевіряється до та після регенерації звітів; **`is_verified`** не змінюється скриптом звітності.

---

## 3. Що перевірено (verified)

- **5** ідентичностей мають **`is_verified=True`** у manual seed — це явно позначені перевірені рядки (решта pipeline орієнтується на прапорець та аудит).
- Перевірка **повної семантики** кожного короткого тексту ефекту та кожного тега **не заявляється** для всіх 175 рядків; для цього існують **`audit_priority`** та детальний аудит.

---

## 4. Що лишається неперевіреним

- **170** рядків з **`is_verified=False`**: очікувано для bulk/auto шляху; якість відстежується через аудит і черги.
- Поля з маркерами на кшталт **`UNKNOWN_FROM_SOURCE`** у **`passive_tags`** або інших тегових полях потребують точкового людського або парсерного проходу **за потреби**, але це **не блокує** структурну заморозку MVP.

---

## 5. Відомі обмеження

- **Шум і напівавтоматика аудиту**: великі обсяги **`missing_expected_tag`**, **`tag_without_text_support`**, **`missing_effect_tags`** відображають консервативні правила узгодження текст ↔ теги; частина знахідок — кандидати на cleanup, а не жорсткі помилки даних.
- **Унікальні механіки**: тип **`optional_unique_mechanic_tag_missing`** та обмеження парсера wiki-текстів — окрема зона вдосконалення.
- **Passive / support passive**: рядки з **`UNKNOWN_FROM_SOURCE`** у **`passive_tags`** залишаються відомим ризиком якості до окремих патчів або імпортера (див. **`identity_dataset_unresolved_issues.csv`**).
- **Manual vs auto `id_code`**: одна відома невідповідність між **`liu_assoc_south_section_4_ry_sh`** (manual) та **`unknown_from_source`** (auto); автоматичне злиття **не** виконується в цьому майлстоуні.

Не стверджувати в документації курсової, що всі skill/passive ефекти «повністю звірені з первинним джерелом» без посилання на **`is_verified`** та аудит.

---

## 6. Файли контролю якості

| Файл | Призначення |
|------|-------------|
| `identity_effects_audit_report.csv` | Детальні знахідки по полях і типах порушень |
| `identity_effects_audit_summary.csv` | Зведення на **`id_code`**: лічильники, **`audit_priority`** |
| `identity_review_queue_high.csv` | Пріоритетний список для рев’ю |
| `identity_review_queue_fields.csv` | Поля для ідентичностей з high-черги |
| `identity_review_queue_summary.csv` | Метрики черги |
| `identity_dataset_final_report.csv` | Якісний ярус (**`quality_tier`**) та рекомендовані дії |
| `identity_dataset_quality_summary.csv` | Загальні метрики та статус шару |
| `identity_dataset_unresolved_issues.csv` | Тематичні незакриті питання |

---

## 7. Чому шар Identity заморожено для MVP

- Каталог **структурно повний** (**175** ідентичностей у manual seed).
- **Інфраструктура контролю якості** (таксономія, аудит, черги, підсумкові CSV 0.6.15) дозволяє прозоро бачити ризики без приховування їх за «усі дані ідеальні».
- Подальша робота над кожним ефектом — **інкрементальна** (рев’ю, патчі імпортера, merge окремих **`id_code`**), а не передумова для заморозки MVP на рівні організації даних.

**Рекомендер** має враховувати **`is_verified`**, **`audit_priority`** (і за потреби поля з **`identity_dataset_final_report.csv`**) при скорингу або фільтрації пояснень.

---

## 8. Наступний етап: шар датасету E.G.O

- Наступний логічний етап — окремий шар даних **E.G.O** (не входить у цей freeze identity seed).
- Доки E.G.O не інтегрований, рекомендації базуються на доступних identity-полях та обмеженнях, зафіксованих у аудиті та **`identity_dataset_unresolved_issues.csv`**.
