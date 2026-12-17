# LimbusDiploma

[Запуск Builder і перевірка семи архетипів](docs/predefense.md)

[Комплект КТ‑8.1 та українська інструкція](docs/submission.md)

[Поточний стан і результати КТ‑7](docs/project_status.md) · [Матеріали незалежного оцінювання 7+5+E.G.O](docs/team_review_readiness_668_v1.md#розмітка-кт-6)

## Історичний MVP

## Що це за проєкт

Це перша робоча версія курсового проєкту про рекомендацію оптимальних конфігурацій у дискретному просторі.  
На практиці це виглядає так: система бере набір Identity, збирає команди по 5, оцінює їх і повертає топ рекомендованих варіантів.

## Яку проблему він демонструє

Ідея в тому, що в подібних задачах дуже багато можливих комбінацій, а якість залежить не тільки від сили окремого елемента, а й від синергії між ними.  
При цьому зазвичай немає готового "правильного" числового скору, який можна просто взяти ззовні.

У цьому MVP я використовую `pseudo-score` — зрозумілу евристику з кількох субметрик:
- `syn`, `aff`, `clh`, `sta`, `spd` (кожна у діапазоні `0..1`);
- підсумок рахується так:

`final_score = 0.35*syn + 0.25*aff + 0.20*clh + 0.12*sta + 0.08*spd`

На цьому етапі це ще не навчена ML-модель, а rule-based baseline. Він потрібний для того, щоб сформувати зрозумілу стартову логіку оцінювання і надалі використати її як основу для pseudo-labels та Learning-to-Rank.

## Чому Limbus Company використовується лише як приклад

Limbus Company тут не є метою дослідження сама по собі.  
Це просто зручна демонстраційна область, де добре видно:
- великий простір комбінацій;
- нелінійні синергії між елементами;
- відсутність готової універсальної оцінки якості команди.

## Що вже реалізовано

Зараз у репозиторії реалізовано MVP, тобто базовий, але робочий pipeline:
- демонстраційний CSV-датасет `data/raw/identities_sample.csv` на 30 ID (це не повний реальний dataset);
- завантаження і валідація даних (`src/data_loader.py`);
- формування ознак команди з 5 ID (`src/feature_engineering.py`);
- обчислення pseudo-score (`src/simulator.py`);
- генерація 1000 кандидатних команд і top-N рекомендацій (`src/recommender.py`);
- прості метрики оцінки (`src/evaluation.py`);
- API endpoint для видачі рекомендацій (`api/main.py`);
- демонстраційний запуск через `run_demo.py` і notebook `notebooks/02_first_recommendations.ipynb`.

## Що додано в MVP 0.2

- фільтрацію рекомендацій за `archetype` (`burn`, `bleed`, `rupture`, `sinking`, `poise`, `tremor`, `charge`);
- endpoint `GET /archetypes` для списку доступних архетипів;
- пояснення (`explanation`) для кожної рекомендованої команди;
- підтримку запиту `GET /recommend?top_k=5&archetype=bleed`.

## Що додано в MVP 0.4

- додано поле `display_name` для людських назв Identity;
- додано базові поля для майбутнього розширення датасету:
  - `skill_1_attack_type`, `skill_2_attack_type`, `skill_3_attack_type`;
  - `skill_1_sin`, `skill_2_sin`, `skill_3_sin`;
  - `passive_tags`, `ego_focus`;
- у рекомендаціях збережено технічне поле `members`, і додано `member_names` із читабельними назвами;
- на `/demo` склад команди показується людськими назвами, а технічні `id_code` винесені у другорядний текст.

## Що додано в MVP 0.5

- створено структуру для безпечного `cache-based` pipeline збору даних:
  - `src/scraping/`
  - `data/cache/html/`
  - `data/interim/`
  - `data/processed/`
- додано заготовки модулів:
  - `src/scraping/cache_pages.py` (обережне ручне кешування HTML);
  - `src/scraping/parse_cached_html.py` (базовий parser pipeline з виводом у interim).
- додано документ `docs/data_acquisition_plan.md` з правилами безпечного збору.

Важливо: поточний dataset у проєкті **все ще демонстраційний**, і на цьому етапі не заявляється повний реальний набір даних.

## Що додано в MVP 0.6

- розширено `feature engineering` новими доменними ознаками синергії:
  - `sin_generation_vector`
  - `attack_type_distribution`
  - `status_distribution`
  - `passive_activation_score`
  - `faction_coherence`
  - `ego_activation_score`
  - `enemy_matchup_score`
- додано інтегруючу функцію `build_extended_team_features(team_df, enemy_profile=None)`;
- додано перевірочний скрипт `scripts/check_extended_features.py`.

Це **не** ML-модель і не зміна pseudo-score.  
MVP 0.6 готує новий шар ознак як основу для наступних етапів: content-based similarity та Learning-to-Rank.

## Що додано в MVP 0.6.1

- додано шаблон `data/interim/identities_seed_template.csv` для перших перевірених seed-записів;
- додано опис схеми `data/interim/identities_seed_schema.md`;
- додано скрипт `scripts/check_seed_schema.py` для перевірки структури шаблону.

Важливо: реальний повний dataset ще не зібрано.  
MVP 0.6.1 лише готує контрольовану основу для поступового заповнення seed dataset вручну або напівавтоматично.

## Що додано в MVP 0.6.2

- розширено seed schema під skill-level mechanics;
- додано перший seed-запис `The Ring Pointillist Student Yi Sang`;
- додано нотатки щодо game mechanics (`Sanity`) як глобального контексту.

Важливо: повний реальний dataset ще не зібрано.

## Що додано в MVP 0.6.4

**Автоматизований імпорт seed — proof-of-concept (POC) завершено.** Це стосується шару даних / pipeline для seed-файлів, а не логіки рекомендацій і не `pseudo-score`.

- Додано скрипт `scripts/import_identities_from_web.py` (Python, **requests**, **BeautifulSoup**): з виклику з кореня проєкту `python scripts/import_identities_from_web.py`.
- Джерела за пріоритетом: **wiki.gg** → **fandom** → **limbusdeck**.
- Вихідні артефакти:
  - кандидати автоімпорту: `data/interim/identities_seed_auto.csv` (колонки як у `data/interim/identities_seed_template.csv`, `is_verified=False`, є `source_url` та `source_note`);
  - метадані/діагностика: `data/interim/identity_import_sources.csv`.
- Джерело істини для перевірених записів залишається: `data/interim/identities_seed.csv`. Імпортер **не** перезаписує й **не** зливає її з автофайлом.
- У `requirements.txt` додано залежності: `requests`, `beautifulsoup4`.

Детальний статус майлстоунів, правила нормалізації полів і заборона автоматичного merge описані в **`docs/project_status.md`** та **`docs/data_pipeline.md`**.

## Що додано в MVP 0.6.5

**Шар порівняння та рев’ю «manual vs auto»** — лише звіти CSV, **без** зміни логіки рекомендацій і **без** злиття в перевірений seed.

- Додано скрипт `scripts/compare_identity_seed_rows.py`: з кореня проєкту  
  `python scripts/compare_identity_seed_rows.py`
- Вхідні файли: `data/interim/identities_seed.csv` (manual), `data/interim/identities_seed_auto.csv` (auto), `data/interim/identities_seed_template.csv`; опційно завантажується `data/interim/identity_import_sources.csv`.
- Вихідні звіти:
  - `data/interim/identity_seed_comparison_report.csv` — порівняння полів по `id_code` (статуси `same`, `conflict`, `manual_empty_auto_filled`, невідомі маркери тощо);
  - `data/interim/identity_seed_review_candidates.csv` — зведення по кожній Identity для пріоритизації рев’ю.
- Скрипт **не** записує й **не** перезаписує `identities_seed.csv`; джерело істини для перевірених даних лишається manual seed.

Деталі порівняння тегів (semicolon sets), пріоритетних полів і правил `severity` — у `docs/data_pipeline.md`.

## Веб-демо

- Запустити API:

```bash
uvicorn api.main:app --reload
```

- Відкрити у браузері:
  - http://127.0.0.1:8000/demo

На сторінці можна обрати `archetype` і `top_k`, після чого отримати таблицю рекомендацій без перезавантаження сторінки.

## Як запустити

1) Встановити залежності:

```bash
pip install -r requirements.txt
```

2) Запустити CLI-демо:

```bash
python run_demo.py
```

3) Запустити API:

```bash
uvicorn api.main:app --reload
```

## Як перевірити результат

- У терміналі після `python run_demo.py` з'явиться top-10 команд із `final_score` і субметриками.
- У браузері можна перевірити API:
  - http://127.0.0.1:8000/
  - http://127.0.0.1:8000/recommend?top_k=5
  - http://127.0.0.1:8000/archetypes
  - http://127.0.0.1:8000/recommend?top_k=5&archetype=bleed
  - http://127.0.0.1:8000/demo
- У notebook `notebooks/02_first_recommendations.ipynb` є покрокова демонстрація: від завантаження датасету до top-10 рекомендацій.

## Що буде наступним етапом

На рівні **seed / data pipeline** завершено **MVP 0.6.5** (порівняння / рев’ю; див. `docs/project_status.md`). Подальші кроки — ручне рев’ю звітів і точкові оновлення manual seed; **автоматичне злиття** auto у verified seed **не** виконується скриптами проєкту.

Загальний план розвитку рекомендаційної частини:
- перейти від демонстраційного dataset до реальних або розширених даних;
- додати content-based model;
- перейти до Learning-to-Rank (LightGBM LambdaRank);
- додати SHAP explanations для кращої інтерпретації результатів.
