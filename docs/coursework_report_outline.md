# Зміст курсової роботи (орієнтовно 40–60 сторінок)

Документ призначений для написання пояснювальної записки до проєкту **Limbus Company recommender**. Орієнтовний обсяг — **45–55 сторінок** основного тексту (без додатків); додатки — ще **5–15 сторінок**.

Позначення: **~N с.** — рекомендована кількість сторінок розділу.

---

## 1. Вступ (~3–4 с.)

**Що писати:** актуальність рекомендаційних систем у складних іграх; об’єкт дослідження (Limbus Company); мета роботи — підготовка структурованого датасету Identity та основи для quality-aware рекомендацій; короткий перелік завдань і структура роботи.

**Файли проєкту:** `docs/project_status.md`, `docs/coursework_report_materials.md`, `CHANGELOG.md`.

---

## 2. Аналіз предметної області (~4–5 с.)

**Що писати:** поняття Identity, Sinner, E.G.O, sin affinity, combat/support passive; складність механік (статуси, унікальні ресурси Love/Hate, faction synergy); чому вручну підтримувати 175+ ідентичностей без pipeline неможливо.

**Файли:** `data/interim/identities_seed_template.csv` (огляд полів), `docs/data_pipeline.md`, `docs/identity_dataset_final_status.md`.

---

## 3. Постановка задачі (~2–3 с.)

**Що писати:** вхідні дані (wiki, скріншоти, seed CSV); вихід — нормалізований seed + звіти якості + підготовка до скорингу; обмеження coursework MVP (заморозка шару, без повної верифікації всіх рядків).

**Файли:** `docs/coursework_report_materials.md`, `data/interim/identity_dataset_unresolved_issues.csv`.

---

## 4. Огляд підходів до рекомендаційних систем (~3–4 с.)

**Що писати:** контент-базовані vs колаборативні підходи; rule-based / feature-based scoring для ігор; обґрунтування **quality-aware pseudo-score** (врахування `is_verified`, `audit_priority`, `quality_tier`) замість «сліпого» рейтингу.

**Файли:** документація рекомендера в репозиторії (якщо є), `docs/coursework_report_materials.md` (розділ про recommender status).

---

## 5. Архітектура розробленої системи (~4–5 с.)

**Що писати:** шари: джерела → імпорт → manual seed → аудит → черги рев’ю → (майбутній) recommender/API; розділення Identity / E.G.O / demo dataset.

**Файли:** `docs/data_pipeline.md`, `docs/project_status.md`, `docs/coursework_figures_plan.md` (рис. архітектури).

---

## 6. Структура датасету (~4–5 с.)

**Що писати:** 62 колонки `identities_seed.csv`; групи полів (базові, skills 1–3, defense, tags, metadata); `id_code` як первинний ключ; `is_verified` як прапорець людської перевірки, не як «якість гри».

**Файли:** `data/interim/identities_seed_template.csv`, `docs/coursework_tables_plan.md` (таблиця груп колонок), `data/interim/coursework_dataset_metrics.csv`.

---

## 7. Збір та нормалізація даних (~5–6 с.)

**Що писати:** POC/bulk імпорт з wiki.gg; пріоритет джерел; правила skill copies vs coins, passive scope, defense icons; auto seed vs manual seed; **без** автоматичного merge у verified seed.

**Файли:** `scripts/import_identities_from_web.py`, `data/interim/identity_import_sources.csv`, `data/interim/identities_seed_auto.csv`, `docs/data_pipeline.md` (MVP 0.6.5–0.6.9).

---

## 8. Контроль якості даних (~5–6 с.)

**Що писати:** `audit_identity_effects.py`; типи порушень; severity; review queue; фінальний звіт `quality_tier` / `audit_priority`; чому 1312 рядків audit ≠ 1312 помилок у даних.

**Файли:** `data/interim/identity_effects_audit_report.csv`, `identity_effects_audit_summary.csv`, `identity_review_queue_high.csv`, `identity_dataset_final_report.csv`, `scripts/finalize_identity_dataset_report.py`.

---

## 9. Таксономія тегів та унікальних механік (~4–5 с.)

**Що писати:** `effect_tag_taxonomy.csv` + auto; категорії (status, buff, unique_mechanic); Love/Hate окремо від Charge; `audit_strength` для зменшення шуму.

**Файли:** `effect_tag_taxonomy.csv`, `effect_tag_taxonomy_auto.csv`, `scripts/import_tag_taxonomy_from_web.py`, `docs/data_pipeline.md` (0.6.13–0.6.14).

---

## 10. Пасивки та support passive як окремий шар якості (~4–5 с.)

**Що писати:** MVP 0.6.16 — витяг passive тексту, пропозиції тегів без патчу seed; scope `active_combat_only` / `support_slot_only`; 43 UNKNOWN passive_tags; 172 пропозиції.

**Файли:** `identity_passives_extracted.csv`, `identity_passive_tag_proposals.csv`, `identity_passive_unique_mechanics.csv`, `scripts/extract_identity_passives_from_sources.py`, `scripts/audit_identity_passives.py`.

---

## 11. Підготовка до рекомендаційного алгоритму (~3–4 с.)

**Що писати:** `current_recommender_status`; використання `quality_tier`, `is_verified`, passive/ego обмежень; demo dataset vs production seed.

**Файли:** `docs/coursework_report_materials.md`, `data/interim/coursework_dataset_metrics.csv`, `identity_dataset_final_report.csv`.

---

## 12. Реалізація програмних компонентів (~4–5 с.)

**Що писати:** стек (Python, pandas, requests, BeautifulSoup); перелік ключових скриптів pipeline; принципи безпеки (SHA256 seed, no auto-merge, backups).

**Файли:** `scripts/` (перелік з `docs/data_pipeline.md`), `docs/project_status.md`.

---

## 13. Експерименти / демонстраційний сценарій (~3–4 с.)

**Що писати:** демо-набір для UI; приклад рекомендації з урахуванням якості даних; обмеження (не всі Identity в demo).

**Файли:** demo dataset (окремий контур), API/frontend docs якщо є в репозиторії.

---

## 14. Обмеження системи (~3–4 с.)

**Що писати:** 170 unverified; audit noise; passive UNKNOWN; manual vs auto id_code mismatch; E.G.O не заповнено.

**Файли:** `identity_dataset_unresolved_issues.csv`, `docs/identity_dataset_final_status.md`, `docs/coursework_report_materials.md`.

---

## 15. Подальший розвиток (~2–3 с.)

**Що писати:** заповнення E.G.O; selective merge; passive patch після рев’ю; покращення парсера; інтеграція taxonomy у pseudo-score.

**Файли:** `ego_seed_template.csv`, `identity_passive_tag_proposals.csv`, roadmap у `docs/coursework_tables_plan.md`.

---

## 16. Висновки (~2 с.)

**Що писати:** досягнуто структурну повноту 175 Identity; побудовано інфраструктуру якості; підготовлено основу для coursework report і recommender; що залишилось поза MVP.

---

## 17. Список використаних джерел (~2–3 с.)

**Що писати:** wiki.gg, Fandom, limbusdeck (як джерела discovery); документація pandas; література з РС (за вимогами кафедри).

---

## 18. Додатки (~5–15 с.)

**Що включити:**
- Додаток А — повний перелік колонок seed (з `identities_seed_template.csv`).
- Додаток Б — `coursework_dataset_metrics.csv` (таблиця метрик).
- Додаток В — приклади рядків verified Identity (5 рядків).
- Додаток Г — фрагмент audit report / passive proposals.
- Додаток Д — діаграми з `coursework_figures_plan.md`.

**Файли:** усі CSV з `data/interim/` за потреби (вибірково, не друкувати всі 175 рядків повністю).

---

## Підсумок сторінок (орієнтир)

| Блок | Сторінок |
|------|----------|
| Розділи 1–16 (основний текст) | ~42–52 |
| Список джерел | ~2–3 |
| Додатки | ~5–15 |
| **Разом** | **~49–70** (коригувати під вимоги кафедри 40–60) |

Рекомендація: тримати основний текст ближче до **45 сторінок**, деталізацію винести в додатки та таблиці з `coursework_tables_plan.md`.
