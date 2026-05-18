# План рисунків для курсової роботи

Усі діаграми рекомендовано виконувати в **draw.io / diagrams.net** (вручну) або експортувати з Mermaid у звіт. Для кожної — орієнтовне місце в змісті (`coursework_report_outline.md`).

---

## Рис. 1. Загальна архітектура системи

| Поле | Зміст |
|------|--------|
| **Назва** | Архітектура системи рекомендацій та шару даних Limbus Company |
| **Що показати** | Блоки: Web sources → Import scripts → `identities_seed.csv` → Audit / Taxonomy / Passive layer → Recommender (майбутній) → API/Frontend (майбутній); окремо demo dataset |
| **Джерела** | `docs/data_pipeline.md`, `docs/project_status.md` |
| **draw.io** | Так — блок-схема з прямокутниками та стрілками |

---

## Рис. 2. Конвеєр даних (data pipeline)

| Поле | Зміст |
|------|--------|
| **Назва** | Етапи pipeline підготовки датасету Identity |
| **Що показати** | Ланцюжок: template → manual seed / auto seed → compare → audit → review queue → finalize report → passive extract/audit → coursework metrics |
| **Джерела** | `docs/data_pipeline.md`, `CHANGELOG.md` |
| **draw.io** | Так — горизонтальний flow |

---

## Рис. 3. Огляд схеми Identity seed

| Поле | Зміст |
|------|--------|
| **Назва** | Логічні групи полів `identities_seed.csv` (62 колонки) |
| **Що показати** | Групи: Identity meta; Skill 1–3; Defense; Tags (`status_tags`, `passive_tags`, `ego_focus`); Provenance (`source_url`, `source_note`, `is_verified`) |
| **Джерела** | `identities_seed_template.csv` |
| **draw.io** | Так — діаграма сутності / блоки полів |

---

## Рис. 4. Потік веб-імпорту

| Поле | Зміст |
|------|--------|
| **Назва** | Імпорт Identity з публічних wiki-джерел |
| **Що показати** | Category listing → fetch HTML → parse skills/passives → `extract_effect_tags` → запис у `identities_seed_auto.csv`; **не** запис у manual seed |
| **Джерела** | `scripts/import_identities_from_web.py`, `identity_import_sources.csv` |
| **draw.io** | Так |

---

## Рис. 5. Безпечний merge (safe merge)

| Поле | Зміст |
|------|--------|
| **Назва** | Ручний merge обраних auto-кандидатів у verified seed |
| **Що показати** | `--id` / `--dry-run` → backup → append/update row → log; відсутність bulk merge |
| **Джерела** | `scripts/merge_reviewed_identities.py`, `merge_review_log.csv` |
| **draw.io** | Так — flowchart з ромбом «dry-run?» |

---

## Рис. 6. Аудит і черга рев’ю

| Поле | Зміст |
|------|--------|
| **Назва** | Контроль якості полів ефектів та пріоритизація рев’ю |
| **Що показати** | `identities_seed.csv` → `audit_identity_effects.py` → report + summary → `build_identity_review_queue.py` → high queue |
| **Джерела** | `identity_effects_audit_report.csv`, `identity_review_queue_high.csv` |
| **draw.io** | Так |

---

## Рис. 7. Шар таксономії тегів

| Поле | Зміст |
|------|--------|
| **Назва** | Таксономія тегів ефектів і статусів |
| **Що показати** | manual taxonomy ∪ auto taxonomy → phrase index → audit expectations; приклади категорій: status, buff, unique_mechanic; Love/Hate ≠ Charge |
| **Джерела** | `effect_tag_taxonomy.csv`, `scripts/import_tag_taxonomy_from_web.py` |
| **draw.io** | Так — два шари з пріоритетом manual |

---

## Рис. 8. Витяг і аудит пасивів

| Поле | Зміст |
|------|--------|
| **Назва** | Passive extraction та пропозиції passive_tags (MVP 0.6.16) |
| **Що показати** | source_note + wiki.gg → `identity_passives_extracted.csv` → taxonomy detector → proposals + unique mechanics; **без** патчу seed |
| **Джерела** | `scripts/extract_identity_passives_from_sources.py`, `scripts/audit_identity_passives.py` |
| **draw.io** | Так |

---

## Рис. 9. Майбутній шар E.G.O

| Поле | Зміст |
|------|--------|
| **Назва** | Запланований шар даних E.G.O (окремо від Identity) |
| **Що показати** | `ego_seed_template.csv` → (майбутній import) → `ego_seed.csv` → synergy з Identity у recommender; поточний стан: schema only |
| **Джерела** | `ego_seed_template.csv`, `ego_seed.csv`, `coursework_dataset_metrics.csv` (`ego_seed_rows=0`) |
| **draw.io** | Так — пунктирні майбутні блоки |

---

## Рис. 10. Quality-aware recommender scoring

| Поле | Зміст |
|------|--------|
| **Назва** | Схема quality-aware підрахунку рекомендацій |
| **Що показати** | Вхід: Identity features + `is_verified` + `quality_tier` / `audit_priority` + tags; вихід: ranked list; зниження ваги для unverified_high_risk |
| **Джерела** | `docs/coursework_report_materials.md`, `identity_dataset_final_report.csv` |
| **draw.io** | Так — концептуальна, якщо pseudo-score ще не реалізовано повністю |

---

## Додаткові візуалізації (за бажанням)

| Тип | Назва | Джерело | draw.io |
|-----|-------|---------|---------|
| Стовпчикова діаграма | Розподіл `quality_tier` | `identity_dataset_quality_summary.csv` | Excel / draw.io chart |
| Стовпчикова | severity аудиту (high/medium/low) | `coursework_dataset_metrics.csv` | Excel |
| Кругова | verified vs unverified | metrics | Excel |

---

## Рекомендації оформлення

- Нумерація: «Рисунок 1.1» за розділами або скрізь 1–10.  
- Підпис українською; ключові імена файлів — `monospace`.  
- У пояснювальній записку посилатися: «(див. рис. X)» при першій згаді pipeline.  
- Експорт: PNG 300 dpi або PDF для вставки в Word/LaTeX.
