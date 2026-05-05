# Проміжний результат MVP рекомендаційної системи

## 1) Короткий опис теми

У цій курсовій я фокусуюся не на грі як такій, а на задачі рекомендації оптимальних конфігурацій у складному дискретному просторі.  
Основна складність у тому, що є багато комбінацій, є нелінійні синергії між елементами, і немає готового "офіційного" числового скору.  
Limbus Company використовую як демонстраційну предметну область, щоб на конкретному прикладі показати, як може працювати такий підхід.

## 2) Що реалізовано на цьому етапі

На сьогодні зібрано першу робочу MVP-версію:
- демонстраційний dataset `data/raw/identities_sample.csv` на 30 ID (поки що ручний, не реальний повний);
- завантаження та валідація даних перед розрахунками;
- feature engineering для команди з 5 ID;
- pseudo-score з субметриками `syn`, `aff`, `clh`, `sta`, `spd`;
- генерація 1000 кандидатних команд і ранжування за `final_score`;
- фільтрація рекомендацій за archetype;
- пояснення рекомендацій (`explanation`) для кожної команди;
- endpoint `/archetypes` для списку доступних архетипів;
- проста HTML-сторінка `/demo` для демонстрації рекомендацій у табличному вигляді;
- додано `display_name` та базові поля для attack types, sin skills, passive tags і ego focus;
- у demo склад команд показується людськими назвами, а не лише технічними `id_code`;
- CLI-демо `run_demo.py`, FastAPI endpoint `/recommend`, notebook `02_first_recommendations.ipynb`.

## 3) Як працює pipeline

`dataset → feature engineering → pseudo-score → ranking → top-N recommendations`

Тобто спочатку береться таблиця ID, далі з команди формуються агреговані ознаки, потім обчислюється підсумковий бал, і після цього повертаються найкращі конфігурації.

## 4) Формула pseudo-score

`final_score = 0.35*syn + 0.25*aff + 0.20*clh + 0.12*sta + 0.08*spd`

Коротко про субметрики:
- `syn` — концентрація статусної синергії;
- `aff` — покриття ресурсів;
- `clh` — clash potential;
- `sta` — стабільність / витривалість;
- `spd` — швидкість.

Це поки rule-based оцінка для MVP, щоб мати просту й прозору базу перед переходом до навченої ML-моделі.

## 5) Як запустити

```bash
pip install -r requirements.txt
python run_demo.py
uvicorn api.main:app --reload
```

URL:
- http://127.0.0.1:8000/
- http://127.0.0.1:8000/recommend?top_k=5

## 6) Що показує результат

- топ команд після ранжування;
- склад кожної команди (`members`);
- домінантний архетип (`dominant_status`);
- підсумковий бал (`final_score`);
- внесок субметрик (`syn`, `aff`, `clh`, `sta`, `spd`).

## 7) Обмеження поточного MVP

- dataset поки демонстраційний, не реальний;
- немає скрейпінгу wiki;
- ще немає навченої ML-моделі;
- pseudo-score поки rule-based;
- немає SHAP-пояснень.

## 8) Наступний етап

- підключити реальні дані або напівручний розширений dataset;
- додати content-based similarity;
- додати LightGBM LambdaRank;
- додати evaluation NDCG@5/NDCG@10;
- додати SHAP-пояснення;
- розширити FastAPI.

## 9) Короткий текст для усного пояснення

"На цьому етапі реалізовано перший робочий pipeline: dataset → ознаки команди → pseudo-score → ranking → рекомендації. Це базова MVP-версія, яка підтверджує працездатність підходу. Далі демонстраційний dataset буде замінено або доповнено реальними даними, а rule-based ранжування — ML-моделлю Learning-to-Rank."

## Демонстраційні матеріали MVP

1. `docs/screenshots/01_project_structure.png` — структура проєкту MVP.
2. `docs/screenshots/02_dataset_csv.png` — демонстраційний датасет `identities_sample.csv`.
3. `docs/screenshots/03_run_demo_top10.png` — результат запуску `python run_demo.py` з top-10 рекомендаціями.
4. `docs/screenshots/04_api_root.png` — відповідь FastAPI endpoint `/`.
5. `docs/screenshots/05_api_recommend_json.png` — JSON-відповідь endpoint `/recommend?top_k=5`.
6. `docs/screenshots/06_notebook_top10.png` — демонстрація top-10 рекомендацій у notebook.

Наведені матеріали підтверджують, що MVP-версія системи має робочий pipeline: демонстраційний dataset → feature engineering → pseudo-score → ranking → CLI/API/notebook output.

## MVP 0.5 — Проєктування pipeline збору даних

На цьому етапі додано саме структуру і заготовки для безпечного збору даних, без повного scraper.  
Створено `src/scraping/` і директорії `data/cache/html/`, `data/interim/`, `data/processed/`.  
Додано модуль для обережного ручного кешування HTML (з timeout, delay і ввічливими заголовками) та базову заготовку parser pipeline для роботи з кешованими файлами.  
Поточний dataset залишається демонстраційним: мета MVP 0.5 — підготувати надійну основу, а не виконати масовий автоматичний збір.

## MVP 0.6 — Розширення ознак синергії

На цьому етапі розширено шар `feature engineering` без зміни формули pseudo-score і без додавання ML-моделі.  
Додано нові доменні ознаки: вектори генерації sin, розподіл типів атак, розподіл статусів, baseline-оцінки пасивок, EGO-покриття та enemy-matchup.  
Також додано інтегруючу функцію `build_extended_team_features(...)` і окремий перевірочний скрипт `scripts/check_extended_features.py`.  
Ці зміни готують технічну основу для майбутніх етапів: content-based similarity та Learning-to-Rank.

## MVP 0.6.1 — Підготовка seed dataset schema

На цьому етапі створено `CSV`-шаблон для майбутніх перевірених записів: `data/interim/identities_seed_template.csv`.  
Окремо описано схему й правила заповнення в `data/interim/identities_seed_schema.md`.  
Додано перевірку структури через `scripts/check_seed_schema.py` (валідація наявності/відсутності очікуваних колонок).  
Поточний recommender і demo dataset не змінювалися.

## MVP 0.6.2 — Розширення seed schema під skill mechanics

На цьому етапі seed schema розширено під skill-level механіки (base power, coin power, coin count, offense level, attack weight, skill copies).  
Додано окремі поля для `unbreakable coins` як майбутньої механіки та структуровані `effect_tags` для кожного скіла.  
Створено перший seed-запис: `The Ring Pointillist Student Yi Sang`, із коректним `unbreakable_coin_count = 0` на всіх skills за наданими матеріалами.  
Додано нотатки щодо `Sanity` як глобальної бойової механіки (`docs/game_mechanics_notes.md`), а не як поля конкретної Identity.  
Поточний demo dataset і recommender не змінювалися.  
Це підготовка до точнішого feature engineering і майбутнього ML.
