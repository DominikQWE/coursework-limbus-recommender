# РОЗРОБКА РЕКОМЕНДАЦІЙНОЇ СИСТЕМИ ДЛЯ ФОРМУВАННЯ БІЛДІВ У LIMBUS COMPANY

*(Версія для Google Docs — coursework_limbus_report_google_docs_ready)*

# ТИТУЛЬНА СТОРІНКА

*[Placeholder: оформити за вимогами кафедри.]*

---

# ЗАВДАННЯ ТА КАЛЕНДАРНИЙ ПЛАН

*[Placeholder: вставити офіційне завдання та календарний графік.]*

---

# АНОТАЦІЯ

У роботі реалізовано data-centric ML MVP для задачі комбінаторної рекомендації команди під заданий профіль. Предметна область Limbus Company використовується як **контрольована область експерименту**, а не самоціль. Пайплайн охоплює збір і аудит даних, quality-aware rule-based baseline, інтеграцію E.G.O POC, комбінаторну оптимізацію команди, offline proxy evaluation і підготовку демонстраційного пакета.

Система не подається як повноцінна supervised-модель на реальному ground truth. Основний результат — відтворюваний baseline, пояснювані оцінки, і фундамент для Learning-to-Rank на наступному етапі.

---

# ЗМІСТ

*[Placeholder: оновити в Word після верстки.]*

---

# ПЕРЕЛІК СКОРОЧЕНЬ

- **MVP** — minimum viable product
- **EDA** — exploratory data analysis
- **LTR** — Learning-to-Rank
- **POC** — proof of concept
- **API** — application programming interface

---

# ВСТУП

Задача роботи — підтримка вибору оптимальної комбінації елементів у великому дискретному просторі, де між елементами існують нелінійні взаємодії, а числова цільова змінна (ground truth score) відсутня. Такий клас задач має аналогії у медицині (комбінації препаратів), esports/sports (командний драфт), HR (комплектація команди), AutoML (підбір конфігурацій), хімії матеріалів та гастрономії.

У межах курсової ці аналогії наведені як **методологічні паралелі**. Реалізований pipeline працює на контрольованій предметній області Limbus Company.

---

# РОЗДІЛ 1. БІЗНЕС-АНАЛІЗ ТА АНАЛІЗ ДАНИХ

## 1.1 Business objective -> ML objective
| Business objective | ML objective | Artifact in project |
| --- | --- | --- |
| Скоротити час ручного підбору команди | Ранжування top-N кандидатних команд | scripts/run_full_demo.py / src/recommender/ |
| Пояснити рекомендацію | Score breakdown / explanation | recommendation outputs (demo/evaluation CSV) |
| Працювати без ground truth | Proxy-score / pseudo-labeling | simulator/scoring/evaluation |
| Підготувати основу для ML | Learning-to-Rank plan | docs / feature engineering |


## 1.2 Data sources

- `data/interim/identities_seed.csv` — основний frozen seed (175 Identity).
- `data/interim/identity_dataset_final_report.csv` — quality tiers та ризики.
- `data/interim/ego_seed_auto.csv` — E.G.O POC.
- Демо/Eval outputs: `build_optimization_demo_results.csv`, `recommendation_evaluation_summary.csv`.

## 1.3 Data quality / EDA
| Metric | Value | Source |
| --- | --- | --- |
| identity rows | 175 | identities_seed.csv |
| columns | 62 | identities_seed.csv |
| verified rows | 5 | coursework_dataset_metrics.csv / final_demo_summary.csv |
| unverified rows | 170 | coursework_dataset_metrics.csv / final_demo_summary.csv |
| duplicate id_code | 0 | coursework_dataset_metrics.csv |
| audit issues | 1312 | coursework_dataset_metrics.csv |
| high-priority issues | 43 | coursework_dataset_metrics.csv |
| build profiles | requires manual check | final_demo_summary.csv / build_profiles.py |


Зафіксований аудит quality issues; passive uncertainty враховується у штрафах.

# РОЗДІЛ 2. ІНЖЕНЕРІЯ ДАНИХ

1. Збір та імпорт (wiki.gg -> auto CSV).
2. Ручний review і freeze manual seed.
3. Аудит effect/passive тегів, quality tier.
4. Підготовка профілів білдів і допоміжних агрегатів.

Ключове обмеження: seed-файли не змінюються автоматично масовими merge-операціями.

---

# РОЗДІЛ 3. ІНЖЕНЕРІЯ МОДЕЛІ МАШИННОГО НАВЧАННЯ

## 3.1 Baseline-підхід

- random/filter baseline для порівняння
- rule-based quality-aware baseline (основний контур)
- proxy-score як внутрішній цільовий сигнал
- майбутній LTR після появи feedback labels

## 3.2 Формула pseudo-score (legacy baseline)

\[
final\_score = 0.35 \cdot syn + 0.25 \cdot aff + 0.20 \cdot clh + 0.12 \cdot sta + 0.08 \cdot spd
\]

Формула використовується як пояснюваний baseline-орієнтир і не є зовнішнім ground truth ефективності.

## 3.3 Основний coursework pipeline

- `quality_aware_recommender.py` — rank Identity з quality penalties.
- `ego_recommender.py` — E.G.O compatibility layer (POC).
- `combinatorial_optimizer.py` — heuristic beam/greedy оптимізація команди.

Важливо: система не стверджує гарантований глобальний optimum.

---

# РОЗДІЛ 4. ОЦІНЮВАННЯ МОДЕЛІ

## 4.1 Offline proxy evaluation

Метрики: core/secondary/unique coverage, sin coverage, ego coverage, diversity, average identity quality, quality risk, passive uncertainty, explainability, overall proxy score.

## 4.2 Результати по профілях (best proxy)
Профілі з найвищим proxy-score: tremor (87.58), bleed (86.29), rupture (85.22). Найнижчий — sinking (69.76). Середній proxy-score: 79.78. Це внутрішня proxy-оцінка для порівняння команд у межах MVP, а не supervised accuracy.

| Profile | Proxy score | Коментар |
| --- | --- | --- |
| tremor | 87.58 | повне core, другорядні теги |
| bleed | 86.29 | повне core, другорядні теги |
| rupture | 85.22 | повне core, Heishou механіки |
| burn | 78.87 | повне core burn |
| charge | 76.51 | sin/ego proxy |
| poise | 74.24 | core poise |
| sinking | 69.76 | часткове core (50%) |

| Metric | Value | Source |
| --- | --- | --- |
| demo_status | passed | final_demo_summary.csv |
| build_profiles_count | 7 | final_demo_summary.csv / recommendation_evaluation_summary.csv |
| best profile by proxy score | tremor | final_demo_summary.csv |
| best proxy score | 87.58 | final_demo_summary.csv |
| weakest profile by proxy score | sinking | final_demo_summary.csv |
| weakest proxy score | 69.76 | final_demo_summary.csv |
| average proxy score | 79.78 | final_demo_summary.csv |


## 4.3 Machine Learning Canvas
| Section | Description |
| --- | --- |
| Predictive task | Оцінити релевантність комбінації Identity (та E.G.O) під build profile. |
| Decision | Яку команду показати у top-N для вибраного профілю. |
| Value proposition | Швидший і пояснюваний підбір команди за неповних даних. |
| Data sources | identities_seed.csv, audit reports, E.G.O POC, demo/evaluation outputs. |
| Features | Теги, sins, attack types, quality tiers, team-level coverage/diversity. |
| Model | Rule-based baseline + heuristic combinatorial optimizer (beam/greedy). |
| Metrics | Proxy metrics: coverage, risk, explainability, overall_proxy_score. |
| Deployment | CLI: run_demo.py (legacy), scripts/run_full_demo.py (main pipeline), FastAPI demo. |
| Monitoring | Seed integrity, audit issues, score drift, schema drift, re-ranking triggers. |


## 4.4 ML approximation (proxy-score experiment)

Додатковий експеримент наближує proxy-score за team-level features. Це не supervised-модель на реальній бойовій ефективності.

# Proxy ML experiment results

**This experiment approximates proxy-score, not external game-performance ground truth.**

| Model | MAE | RMSE | R2 |
| --- | --- | --- | --- |
| DummyRegressor | 0.0475 | 0.0637 | -0.0000 |
| LinearRegression | 0.0114 | 0.0147 | 0.9469 |
| RandomForestRegressor | 0.0007 | 0.0021 | 0.9989 |


# РОЗДІЛ 5. РОЗГОРТАННЯ MVP

## 5.1 Розділення контурів

- **Legacy demo:** `run_demo.py` + `api/main.py` + `data/raw/identities_sample.csv`.
- **Main coursework pipeline:** `scripts/run_full_demo.py` + `src/recommender/` + `data/interim/identities_seed.csv`.

## 5.2 Deployment commands
| Command | Purpose |
| --- | --- |
| python run_demo.py | Legacy demo (sample dataset, pseudo-score). |
| python scripts/run_demo_summary.py | Короткий підсумок legacy/main статусу для захисту. |
| python scripts/check_project_consistency.py | Перевірка структури та ключових артефактів. |
| python scripts/run_full_demo.py | Main coursework pipeline (recommend + optimize + evaluate). |
| uvicorn api.main:app --reload | Запуск legacy demo API. |


# РОЗДІЛ 6. МОНІТОРИНГ ТА СУПРОВІД

## 6.1 Monitoring plan
| Metric | Threshold/action | Reason |
| --- | --- | --- |
| audit issues | Якщо high_issues росте >10% за спринт — перегляд taxonomy/parser. | Контроль деградації якості тегів. |
| verified/unverified ratio | Якщо verified <2% тривалий час — план ручного ревʼю. | Надійність ключових записів. |
| duplicate id_code | Якщо >0 — блокувати merge та виправляти seed. | Порушення унікального ключа. |
| schema drift | Якщо columns != template — оновити parser або схему з changelog. | Сумісність пайплайну. |
| recommendation score drift | Якщо середній top score змінюється аномально — перевірити scoring changes/data shifts. | Стабільність рекомендацій. |
| retraining / re-ranking trigger | При накопиченні feedback labels — запуск LTR експерименту. | Перехід від baseline до навчуваного ранжування. |


## 6.2 Обмеження MVP

- відсутній зовнішній ground truth;
- мала частка verified rows;
- proxy-score не є прямою бойовою ефективністю;
- Learning-to-Rank перенесено на наступний етап/магістерську.

---

# ВИСНОВКИ

У роботі реалізовано data-centric ML MVP з повним циклом: data collection -> data quality -> recommendation -> combinatorial optimization -> proxy evaluation -> demo packaging. Підхід є придатним baseline-рішенням для слабко розмічених задач комбінаторної рекомендації та формує основу для наступного переходу до Learning-to-Rank.

---


## Ілюстрації

![Рисунок 1 — Розподіл verified/unverified Identity](../defense_artifacts/figures/identity_verification_distribution.png)

*Рисунок 1 — Розподіл verified/unverified Identity*

![Рисунок 2 — Розподіл audit issues за severity](../defense_artifacts/figures/audit_issues_summary.png)

*Рисунок 2 — Розподіл audit issues за severity*

![Рисунок 3 — Proxy score за build profile](../defense_artifacts/figures/build_profile_proxy_scores.png)

*Рисунок 3 — Proxy score за build profile*

![Рисунок 4 — Порівняння ML-моделей на proxy-score](../defense_artifacts/figures/proxy_ml_model_comparison.png)

*Рисунок 4 — Порівняння ML-моделей на proxy-score*

# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ

*[Placeholder: оформити за вимогами кафедри/ДСТУ.]*

---

# ДОДАТКИ

## Додаток А — структура проєкту

| Layer | Scope |
| --- | --- |
| data layer | data/raw + data/interim (seed, metrics, demo/eval outputs). |
| data acquisition layer | scripts/import_* (wiki.gg/fallback, discovery, diagnostics). |
| data quality layer | audit/finalize/review queue scripts + taxonomy + passive proposals. |
| recommender layer | src/recommender/: quality-aware scorer + E.G.O + optimizer. |
| evaluation layer | src/recommender/evaluation.py + recommendation_evaluation_*.csv. |
| demo/deployment layer | run_demo.py, scripts/run_full_demo.py, api/main.py. |
| documentation layer | docs/*.md + reports/*.docx/*.pdf. |


## Додаток Б — proxy ML experiment

# Proxy ML experiment results

**This experiment approximates proxy-score, not external game-performance ground truth.**

| Model | MAE | RMSE | R2 |
| --- | --- | --- | --- |
| DummyRegressor | 0.0475 | 0.0637 | -0.0000 |
| LinearRegression | 0.0114 | 0.0147 | 0.9469 |
| RandomForestRegressor | 0.0007 | 0.0021 | 0.9989 |


- Додаток А: dataset quality summary.
- Додаток Б: evaluation summary.
- Додаток В: project structure for report.
- Додаток Г: demo outputs і графіки з `defense_artifacts/`.
