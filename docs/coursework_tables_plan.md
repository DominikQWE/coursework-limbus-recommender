# План таблиць для курсової роботи

Для кожної таблиці: **назва**, **колонки**, **джерело CSV**, **розділ звіту** (з `coursework_report_outline.md`).

Актуальні значення метрик — `data/interim/coursework_dataset_metrics.csv`.

---

## Таблиця 1. Ключові метрики датасету Identity

| Поле | Зміст |
|------|--------|
| **Назва** | Основні показники шару Identity (MVP freeze) |
| **Колонки** | Показник; Значення; Примітка |
| **Джерело** | `coursework_dataset_metrics.csv` (відфільтрувати identity_*, audit_*, passive_*) |
| **Розділ** | 6, 8, додаток Б |

**Приклад рядків:** identity_rows, identity_columns, identity_verified_true/false, duplicate_id_code_count, current_identity_layer_status.

---

## Таблиця 2. Групи колонок схеми seed

| Поле | Зміст |
|------|--------|
| **Назва** | Логічне групування 62 колонок `identities_seed_template.csv` |
| **Колонки** | Група; Поля (перелік або діапазон); Призначення |
| **Джерело** | `identities_seed_template.csv` (ручна агрегація за заголовками) |
| **Розділ** | 6, додаток А |

**Групи:** базові (id_code, display_name, sinner, faction, archetype, stats); skill_1..3; defense_skill; tags; provenance.

---

## Таблиця 3. Verified vs unverified

| Поле | Зміст |
|------|--------|
| **Назва** | Розподіл рядків за прапорцем `is_verified` |
| **Колонки** | is_verified; Кількість рядків; Частка, % |
| **Джерело** | `coursework_dataset_metrics.csv` або підрахунок з `identities_seed.csv` |
| **Розділ** | 6, 8 |

---

## Таблиця 4. Розподіл `quality_tier`

| Поле | Зміст |
|------|--------|
| **Назва** | Класифікація ідентичностей за рівнем якості (final report) |
| **Колонки** | quality_tier; count; короткий опис ризику |
| **Джерело** | `identity_dataset_quality_summary.csv` (поле quality_tier_counts JSON) або groupby з `identity_dataset_final_report.csv` |
| **Розділ** | 8, 11 |

---

## Таблиця 5. Розподіл порушень аудиту за severity

| Поле | Зміст |
|------|--------|
| **Назва** | Порушення аудиту ефектів за рівнем суворості |
| **Колонки** | severity (high/medium/low); кількість рядків звіту; частка |
| **Джерело** | `coursework_dataset_metrics.csv` або `identity_effects_audit_report.csv` |
| **Розділ** | 8 |

---

## Таблиця 6. Топ типів `issue_type` в аудиті

| Поле | Зміст |
|------|--------|
| **Назва** | Найпоширеніші типи зауважень аудиту |
| **Колонки** | issue_type; count; рекомендація (з report) |
| **Джерело** | `identity_dataset_quality_summary.csv` (issue_type_counts) або groupby audit report |
| **Розділ** | 8, 14 |

---

## Таблиця 7. Категорії таксономії тегів

| Поле | Зміст |
|------|--------|
| **Назва** | Розподіл тегів за category у manual/auto taxonomy |
| **Колонки** | category; manual_count; auto_count; приклад tag |
| **Джерело** | `effect_tag_taxonomy.csv`, `effect_tag_taxonomy_auto.csv` |
| **Розділ** | 9 |

---

## Таблиця 8. Статистика passive proposals

| Поле | Зміст |
|------|--------|
| **Назва** | Пропозиції оновлення passive_tags (MVP 0.6.16) |
| **Колонки** | Показник; Значення |
| **Джерело** | `identity_passives_audit_summary.csv`, `coursework_dataset_metrics.csv` |
| **Розділ** | 10 |

**Рядки:** passive_tags_unknown_count, passive_text_extracted_count, passive_proposal_rows, high/medium/low confidence, apply_after_manual_review_count.

---

## Таблиця 9. Топ унікальних механік у passives

| Поле | Зміст |
|------|--------|
| **Назва** | Найчастіші unique mechanics у витягнутих пасивах |
| **Колонки** | mechanic_tag; occurrences; приклад id_code |
| **Джерело** | `identity_passive_unique_mechanics.csv` (groupby mechanic_tag) |
| **Розділ** | 9, 10 |

---

## Таблиця 10. Невирішені обмеження MVP

| Поле | Зміст |
|------|--------|
| **Назва** | Агреговані теми обмежень identity шару |
| **Колонки** | issue_area; issue_summary; affected_count; severity; suggested_future_milestone |
| **Джерело** | `identity_dataset_unresolved_issues.csv` |
| **Розділ** | 14, 15 |

---

## Таблиця 11. Плановані vs реалізовані можливості

| Поле | Зміст |
|------|--------|
| **Назва** | Порівняння запланованого scope coursework та фактичної реалізації |
| **Колонки** | Компонент; Статус (реалізовано / частково / заплановано); MVP / файл |
| **Джерело** | `docs/project_status.md`, `CHANGELOG.md`, `coursework_dataset_metrics.csv` |
| **Розділ** | 1, 15, 16 |

**Приклади рядків:** 175 Identity catalog — реалізовано; E.G.O populate — заплановано; full recommender — частково; API production — заплановано.

---

## Таблиця 12. Roadmap подальшого розвитку

| Поле | Зміст |
|------|--------|
| **Назва** | Дорожня карта після freeze Identity |
| **Колонки** | Етап; Опис; Залежності; Орієнтовний MVP |
| **Джерело** | `identity_dataset_unresolved_issues.csv`, `docs/coursework_report_materials.md` |
| **Розділ** | 15 |

**Етапи:** passive patch batch; E.G.O import; taxonomy cleanup; quality-aware scoring; selective merge verified rows.

---

## Таблиця 13. Порівняння manual vs auto seed

| Поле | Зміст |
|------|--------|
| **Назва** | Збіг наборів `id_code` між manual та auto |
| **Колонки** | Показник; Значення |
| **Джерело** | `coursework_dataset_metrics.csv`, `identity_dataset_quality_summary.csv` |
| **Розділ** | 7, 14 |

**Рядки:** identity_rows, identity_auto_rows, identity_manual_only_count, identity_auto_only_count.

---

## Таблиця 14. Перелік verified Identity (додаток)

| Поле | Зміст |
|------|--------|
| **Назва** | Ідентичності з `is_verified=True` |
| **Колонки** | id_code; display_name; sinner; archetype; source_url |
| **Джерело** | `identities_seed.csv` (filter is_verified=True) |
| **Розділ** | Додаток В |

---

## Поради з оформлення

- Таблиці 1, 3, 5, 8 — **обов’язкові** для звіту 40–60 с.  
- Великі CSV не друкувати повністю — лише агрегати.  
- Під таблицею — одне речення інтерпретації (не лише числа).  
- Нумерація узгодити з рисунками (`Таблиця 3.1` тощо).
