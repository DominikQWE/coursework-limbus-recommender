# РОЗРОБКА РЕКОМЕНДАЦІЙНОЇ СИСТЕМИ ДЛЯ ФОРМУВАННЯ БІЛДІВ У LIMBUS COMPANY

*(Фінальна версія звіту — coursework_limbus_final_report)*

# ТИТУЛЬНА СТОРІНКА

*[Placeholder: оформити за вимогами кафедри.]*

---

# ЗАВДАННЯ ТА КАЛЕНДАРНИЙ ПЛАН

*[Placeholder: вставити офіційне завдання та календарний графік.]*

---

# АНОТАЦІЯ

У роботі реалізовано data-centric ML MVP для комбінаторної рекомендації команди під build profile. Limbus Company — контрольована предметна область. Пайплайн: збір і аудит даних, rule-based baseline, LimbusDeck weak supervision, human annotations, few-shot ML та active learning.

Система не подається як supervised-модель на офіційному ground truth. **proxy-score** — rule-based heuristic baseline; основний ML — few-shot на `human_score` з human-in-the-loop active learning.

---

# ЗМІСТ

*[Placeholder: оновити після верстки.]*

---

# ПЕРЕЛІК СКОРОЧЕНЬ

- **MVP** — minimum viable product
- **EDA** — exploratory data analysis
- **LTR** — Learning-to-Rank
- **POC** — proof of concept
- **API** — application programming interface
- **AL** — active learning

---

# ВСТУП

Задача — підтримка вибору комбінації Identity у дискретному просторі з нелінійними взаємодіями без зовнішньої числової цілі (ground truth). Реалізовано на даних Limbus Company з методологічними паралелями до інших доменів (командний драфт, підбір конфігурацій).

---

# РОЗДІЛ 1. БІЗНЕС-АНАЛІЗ ТА АНАЛІЗ ДАНИХ

## 1.1 Business objective -> ML objective

| Business objective | ML objective | Artifact |
|---|---|---|
| Скоротити час ручного підбору | Ранжувати top-N команд | `scripts/run_full_demo.py` |
| Пояснюваність | score breakdown | evaluation CSV |
| Працювати без official GT | proxy-score + weak external prior | `evaluation.py`, LimbusDeck import |
| Few-shot ML | human_score + active learning | `human_annotated_teams.csv` |

## 1.2 Data sources

- `identities_seed.csv` — frozen seed (175 Identity), не змінюється mass merge.
- LimbusDeck — fan-resource (`data/external/limbusdeck/`, `source_based_*`).
- Demo/eval: `final_demo_summary.csv`, `recommendation_evaluation_summary.csv`.

## 1.3 Data quality / EDA

- 175 rows, 5 verified / 170 unverified.
- Audit issues зафіксовані; passive uncertainty у штрафах.

## 1.4 Зовнішні джерела даних та weak supervision

[LimbusDeck](https://limbusdeck.com/) — **fan-resource external source**, не official ground truth. Recommended comps імпортуються як weak prior (`aggregated_external_tier_score`). Деталі: `docs/external_data_sources.md`.

## 1.5 Machine Learning Canvas (скорочено)

| Section | Content |
|---|---|
| Predictive task | Релевантність команди під profile |
| Тип моделі | **Rule-based heuristic baseline** (ваги не навчені) |
| ML-контур | Few-shot + active learning на human labels |
| Metrics | Proxy metrics; MAE/ρ на human/external weak labels |

## 1.6 Висновки до розділу 1

Зафіксовано бізнес-цілі, джерела та обмеження даних (мало verified). LimbusDeck підключено як weak supervision. Наступний етап — інженерія ознак і baseline без претензії на ML ground truth.

---

# РОЗДІЛ 2. ІНЖЕНЕРІЯ ДАНИХ

1. Імпорт wiki.gg / Fandom; freeze manual seed.
2. Аудит тегів; quality tiers.
3. `import_limbusdeck_sources.py` → source-based teams.
4. `prepare_human_annotated_team_dataset.py` → human annotation layer.

Ключове: seed не змінюється автоматичними merge.

## 2.8 Висновки до розділу 2

Побудовано reproducible data layer: internal seed + external fan-resource + таблиця для human labels. Source URL зберігаються окремо від робочої розмітки.

---

# РОЗДІЛ 3. ІНЖЕНЕРІЯ МОДЕЛІ МАШИННОГО НАВЧАННЯ

## 3.1 Baseline (rule-based, not ML)

- quality-aware recommender + combinatorial optimizer
- **proxy-score** — внутрішня евристика (не target для ML)
- few-shot + active learning — основний ML-контур

## 3.2 Формула final_score (legacy weighted heuristic)

\[
final\_score = 0.35 \cdot syn + 0.25 \cdot aff + 0.20 \cdot clh + 0.12 \cdot sta + 0.08 \cdot spd
\]

**Ваги 0.35 / 0.25 / 0.20 / 0.12 / 0.08 не є навченими параметрами моделі.** Вони визначені евристично на основі доменних знань і використовуються виключно як стартовий baseline для порівняння з навченою моделлю. Оптимізація ваг є частиною наступного етапу.

`final_score` у `run_demo.py` — **Rule-based heuristic baseline (ваги не навчені)**, не ML-модель.

## 3.3 Coursework pipeline

`quality_aware_recommender.py`, `ego_recommender.py` (POC), `combinatorial_optimizer.py`. Система не гарантує глобальний optimum.

## 3.4 Формування анотованого датасету команд

Ручна розмітка виконана у таблиці `reports/limbus_source_based_labeling_queue_52_named_no_links.xlsx` (лист `named_queue_no_links`) і імпортована скриптом `import_manual_source_based_queue.py` [1].

- **52** source-based команди з повними назвами Identity;
- **52** human labels (`expert_rating_1_5` → `human_score`, шкала 1–5);
- `keep_for_ml=yes` для всіх релевантних рядків; `aggregated_external_tier_score` з LimbusDeck — **опційний weak prior**, не target.

Артефакти: `data/interim/source_based_recommended_teams.csv`, `data/interim/human_annotated_teams.csv`. LimbusDeck raw comps (21) зберігаються окремо в `data/external/limbusdeck/` і **не перезаписують** ручну таблицю.

## 3.5 Few-shot фаза

`scripts/train_few_shot_team_ranker.py` — target **human_score**, не heuristic_proxy_score / final_score [8].

На **52** labels (KFold=5): Ridge MAE≈**1.04**, RandomForest MAE≈**1.04**; few-shot KNN (seed=10, holdout=5) MAE≈**0.67**. R² на малій вибірці нестабільний і не інтерпретується як доказ якості рекомендацій.

## 3.6 Active Learning loop

`scripts/run_active_learning_simulation.py` — query-by-committee (два RandomForest, disagreement = |pred₁−pred₂|) [9]. При **52** labels виконано 5 ітерацій симуляції.

У поточній симуляції active learning використано query-by-committee на двох RandomForestRegressor. Отримана крива **не демонструє стабільної переваги QBC** над випадковим добором: на окремих ітераціях random sampling має менший MAE. Тому результат слід трактувати обережно. У межах курсової роботи active learning показує не гарантоване покращення якості моделі, а **працездатність human-in-the-loop pipeline**: система може вибирати наступні приклади для розмітки за критерієм невизначеності.

**Таблиця 3.3 — Результати active learning симуляції**

| Ітерація | Train size | MAE QBC | MAE random | Кращий підхід на ітерації |
| --- | --- | --- | --- | --- |
| 1 | 10 | 0.9711 | 1.2319 | QBC |
| 2 | 15 | 0.9652 | 0.7246 | Random sampling |
| 3 | 20 | 1.0539 | 0.8886 | Random sampling |
| 4 | 25 | 1.0238 | 0.8901 | Random sampling |
| 5 | 30 | 0.9584 | 0.9845 | QBC |

За даними таблиці 3.3 QBC має кращий MAE на ітераціях **1 та 5**, тоді як random sampling кращий на ітераціях **2–4**. Це означає, що на малому наборі з 52 ручними мітками **перевага QBC статистично не підтверджена**. Основним результатом цього експерименту є не доведення переваги конкретної query strategy, а демонстрація можливості організувати цикл: розмітка → навчання → вибір наступних прикладів → повторне навчання.

QBC не має стабільної переваги в усіх ітераціях. Це очікувано для малого набору міток і нестабільного holdout. Тому результат AL-симуляції використовується як **POC процесу**, а не як доказ переваги QBC.

**Рисунок 3.2 – Порівняння QBC та випадкового добору в active learning симуляції** (`defense_artifacts/figures/active_learning_curve.png`).

З графіка видно, що QBC не забезпечує стабільного виграшу на всіх ітераціях. На малому наборі міток random sampling у частині ітерацій має менший MAE. Тому рисунок використовується для демонстрації AL-процесу, **а не як доказ переваги QBC**.

## 3.7 External weak supervision через LimbusDeck

[LimbusDeck](https://limbusdeck.com/) [1] — fan-resource: recommended comps, identities, E.G.O (`import_limbusdeck_sources.py`, rate-limited). Це **weak external prior**, не official ground truth [10].

## 3.8 Технічна sanity-check апроксимації proxy-score

`train_proxy_score_model.py` (R²≈0.99) — **sanity-check апроксимації власної rule-based евристики**, не ML-результат і не метрика якості рекомендацій для користувача.

## 3.9 Висновки до розділу 3

Розділено rule-based baseline (ненавчені ваги) та ML-контур на human labels. Few-shot реалізовано на 52 командах. **Active learning** у роботі реалізовано як human-in-the-loop механізм, а не як остаточно доведений спосіб підвищення точності: порівняння QBC із random sampling показало змішані результати (табл. 3.3). Цей блок — proof of concept для майбутнього розширення датасету, а не фінальне підтвердження переваги query strategy. Наступний етап — більша розмітка, Learning-to-Rank [11] та user study.

---

# РОЗДІЛ 4. ОЦІНЮВАННЯ МОДЕЛІ

## 4.1 Offline proxy evaluation

Coverage, diversity, quality risk, overall proxy score — для порівняння команд без official GT.

## 4.2 Результати по профілях (best proxy)
# Evaluation summary

| Metric | Value | Source |
| --- | --- | --- |
| demo_status | passed | final_demo_summary.csv |
| build_profiles_count | 7 | final_demo_summary.csv / recommendation_evaluation_summary.csv |
| best profile by proxy score | tremor | final_demo_summary.csv |
| best proxy score | 87.58 | final_demo_summary.csv |
| weakest profile by proxy score | sinking | final_demo_summary.csv |
| weakest proxy score | 69.76 | final_demo_summary.csv |
| average proxy score | 79.78 | final_demo_summary.csv |


## 4.3 External weak validation / Spearman

`build_external_tier_validation_dataset.py` — порівняння profile-level heuristic proxy (1–5) із fan-resource та human сигналами.

- Spearman ρ (heuristic_proxy vs **human_score**, n=52): **≈−0.09** (p≈0.53) — слабкий зв’язок підтверджує, що rule-based baseline не замінює експертну оцінку.
- Для LimbusDeck comps із `aggregated_external_tier_score` (n=21) ρ(heuristic, external) **≈−0.32** — також не доказ якості евристики.

Рисунок: `defense_artifacts/figures/external_tier_validation_scatter.png`.

## 4.4 Few-shot results

Див. `defense_artifacts/tables/few_shot_ml_results.md`, рисунок `few_shot_model_comparison.png`. Target: human_score. **Не** подавати proxy-RF R²≈0.99 як ML-результат.

## 4.5 Active learning

`defense_artifacts/tables/active_learning_results.md`, рисунок 3.2 — симуляція на 52 labels.

### 4.5.1 Оцінювання active learning

Результати active learning оцінювалися обережно, оскільки кількість ручних міток становить **52** команди. Порівняння QBC із random sampling **не показало стабільної переваги QBC**: випадковий добір мав нижчий MAE на ітераціях 2, 3 і 4 (табл. 3.3). Це свідчить, що в межах поточного MVP active learning варто розглядати як **організаційний механізм добору прикладів** для наступної розмітки, а не як доведений спосіб покращення точності моделі.

Active learning simulation у роботі демонструє реалізацію human-in-the-loop процесу добору прикладів, але **не доводить стабільної переваги QBC** над random sampling на малому наборі з 52 ручними мітками.

## 4.6 Фінальна порівняльна таблиця моделей

`defense_artifacts/tables/final_model_comparison.md` — proxy baseline, few-shot KNN, Ridge/RF, active learning iterations. Порожні метрики позначені «not available», без вигаданих чисел.

## 4.7 Обмеження оцінювання

- LimbusDeck / tier — fan-resource weak supervision, не official ground truth [1], [10].
- Одноанотатор (`student_annotator_1`) — обмеження без inter-rater agreement.
- 52 labels достатні для few-shot POC, але недостатні для стабільного production ML.
- **Active learning simulation** має обмеження: малий labeled dataset, один анотатор, невеликий holdout і висока варіативність MAE. Через це **перевага QBC над random sampling не може вважатися доведеною**.

## 4.8 Висновки до розділу 4

Proxy evaluation, external weak validation та ML на human labels **розведені методологічно**. Слабкий Spearman між евристикою та human_score — аргумент на користь few-shot ML, а не «провал» проєкту. Наступний крок — більша розмітка та LTR [11].

---

# РОЗДІЛ 5. РОЗГОРТАННЯ MVP

## 5.1 Контури

- Legacy: `run_demo.py`, `api/main.py`
- Main: `scripts/run_full_demo.py`, `src/recommender/`

## 5.2 Deployment commands

```bash
python run_demo.py
python scripts/run_full_demo.py
python scripts/import_manual_source_based_queue.py
python scripts/import_limbusdeck_sources.py
python scripts/train_few_shot_team_ranker.py
python scripts/run_active_learning_simulation.py
python scripts/export_final_report_for_google_docs.py
```

## 5.3 Web-MVP / roadmap

LimbusDeck [1] — **functional reference** (аналог функцій), без копіювання дизайну, текстів або branding.

Плановий web-MVP (FastAPI [6] + frontend):

| Модуль | Призначення |
| --- | --- |
| Deck Builder | збір команди під profile |
| Recommended Teams | top-N з rule-based + few-shot ranker |
| Identities Database | перегляд seed + weak external refs |
| Team Analysis | score breakdown, пояснюваність |
| My Pool | персоналізація (майбутній етап) |

Поточний POC: `run_demo.py`, `api/main.py`, `scripts/run_full_demo.py`.

## 5.4 Моніторинг розгортання

Логи демо, `check_project_consistency.py`, експорт звіту в DOCX/HTML для Google Docs.

## 5.5 Висновки до розділу 5

Демонстраційний контур відтворюваний локально. Інтегровано LimbusDeck weak supervision та 52 human-labeled команди. Повноцінний web-UI — roadmap без копіювання стороннього продукту.

---

# РОЗДІЛ 6. МОНІТОРИНГ ТА СУПРОВІД

## 6.1 Monitoring plan

Audit drift, schema drift, proxy score drift, retraining trigger після human labels.

## 6.2 Source-based dataset monitoring

- оновлення LimbusDeck import (rate-limited);
- контроль `source_based_team_sources.csv`;
- перевірка розбіжності weak prior vs human_score.

## 6.3 Active learning як цикл підтримки

Після накопичення labels — `train_few_shot_team_ranker.py` + `run_active_learning_simulation.py` → `active_learning_next_batch.csv`. QBC використовується як query strategy для POC; **стабільна перевага над random sampling не доведена** — потрібні більший labeled set і повторні експерименти.

## 6.4 Обмеження MVP

- proxy-score ≠ бойова ефективність;
- few-shot потребує ≥20–40 human labels;
- proxy ML R²≈0.99 — лише sanity-check евристики.

## 6.5 Висновки до розділу 6

Monitoring включає human-in-the-loop, source-based dataset і retraining trigger після накопичення `expert_rating_1_5`.

---

# ВИСНОВКИ

Реалізовано data-centric MVP: rule-based baseline, LimbusDeck weak supervision, human annotation dataset (52 команди), few-shot ML на `human_score`. Додатково реалізовано **active learning simulation**. Її результати **не доводять стабільної переваги QBC** над випадковим добором, однак показують, як у подальшому організувати human-in-the-loop цикл: модель пропонує приклади для наступної ручної оцінки, а після розмітки ці приклади додаються до навчального набору.

ML target — human_score; proxy-score залишається евристикою (ваги не навчені); LimbusDeck — fan-resource weak supervision, не official ground truth.

---


## Ілюстрації

![Рисунок — Proxy score за build profile (rule-based baseline)](../defense_artifacts/figures/build_profile_proxy_scores.png)

*Рисунок — Proxy score за build profile (rule-based baseline)*

![Рисунок — Few-shot ML (CV MAE)](../defense_artifacts/figures/few_shot_model_comparison.png)

*Рисунок — Few-shot ML (CV MAE)*

![Рисунок 3.2 – Порівняння QBC та випадкового добору в active learning симуляції](../defense_artifacts/figures/active_learning_curve.png)

*Рисунок 3.2 – Порівняння QBC та випадкового добору в active learning симуляції*

![Рисунок — Розподіл verified/unverified](../defense_artifacts/figures/identity_verification_distribution.png)

*Рисунок — Розподіл verified/unverified*

# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ

1. Limbus Deck. Limbus Company Team Builder & Deck Comp Guide. URL: https://limbusdeck.com/ (дата звернення: 27.05.2026).
2. Limbus Company Wiki (wiki.gg). URL: https://limbuscompany.wiki.gg/ (дата звернення: 27.05.2026).
3. Project Moon. *Limbus Company* — предметна область.
4. Ricci F., Rokach L., Shapira B. Recommender Systems Handbook. Springer.
5. Burges C. From RankNet to LambdaRank to LambdaMART: An Overview. Learning-to-Rank, 2010.
6. FastAPI Documentation. URL: https://fastapi.tiangolo.com/ (дата звернення: 27.05.2026).
7. Pedregosa F. et al. scikit-learn: Machine Learning in Python. JMLR, 2011.
8. Scikit-learn User Guide — Regression metrics. URL: https://scikit-learn.org/ (дата звернення: 27.05.2026).
9. Settles B. Active Learning Literature Survey. UW-Madison, 2009.
10. Sambasivan N. et al. Everyone wants to do the model work, not the data work: Data Cascades in ML. CHI, 2021.
11. Sculley D. et al. Hidden Technical Debt in Machine Learning Systems. NIPS, 2015.
12. Lundberg S., Lee S.-I. A Unified Approach to Interpreting Model Predictions (SHAP). NeurIPS, 2017.
13. Chen T., Guestrin C. XGBoost: A Scalable Tree Boosting System. KDD, 2016.

---

# ДОДАТКИ

## ДОДАТОК А. Посилання на репозиторій та команди запуску

```bash
python scripts/check_project_consistency.py
python scripts/import_manual_source_based_queue.py
python scripts/import_limbusdeck_sources.py
python scripts/build_external_tier_validation_dataset.py
python scripts/train_few_shot_team_ranker.py
python scripts/run_active_learning_simulation.py
python scripts/build_final_model_comparison.py
python scripts/export_final_report_for_google_docs.py
```

## ДОДАТОК Б. Скорочена структура репозиторію

`data/` (raw, interim, external), `src/recommender/`, `scripts/`, `defense_artifacts/`, `docs/`, `reports/`.

## ДОДАТОК В. Джерела зовнішнього weak supervision

`docs/external_data_sources.md`, `data/external/limbusdeck/`, `source_based_team_sources.csv`.

## ДОДАТОК Г. Результати few-shot та active learning

`defense_artifacts/tables/few_shot_ml_results.md`, `active_learning_results.md`, `final_model_comparison.md`.
