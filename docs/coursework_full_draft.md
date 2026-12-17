# РОЗРОБКА РЕКОМЕНДАЦІЙНОЇ СИСТЕМИ ДЛЯ ФОРМУВАННЯ БІЛДІВ У ГРІ LIMBUS COMPANY НА ОСНОВІ АНАЛІЗУ ІДЕНТИЧНОСТЕЙ, ТЕГІВ ЕФЕКТІВ ТА ЯКОСТІ ДАНИХ

**Чернетка пояснювальної записки (MVP 0.8.2)**  
*Для верстки в Microsoft Word: Times New Roman 14, інтервал 1,5, поля 25/15/20/20 мм.*

---

## ТИТУЛЬНА СТОРІНКА

*[Заповнити за вимогами кафедри: назва закладу, кафедра, ПІБ студента, керівник, місто, рік.]*

---

## ЗАВДАННЯ НА КУРСОВУ РОБОТУ

*[Вставити офіційне формулювання завдання від керівника.]*

---

## АНОТАЦІЯ

У роботі розглянуто задачу підтримки гравця у формуванні команд (білдів) у грі Limbus Company на основі структурованих описів Identity — ігрових форм персонажів із набором скілів, пасивів і тегів ефектів. Побудовано конвеєр збору та нормалізації даних із публічних wiki-джерел, впроваджено таксономію тегів, багаторівневий аудит якості та окремий шар обробки пасивних ефектів. Сформовано заморожений датасет із 175 Identity та 62 атрибутами на запис; лише 5 записів позначено як перевірені вручну (`is_verified=True`), що відображає реалістичний стан coursework MVP, а не повну експертну валідацію каталогу.

Реалізовано повний цикл **гібридної рекомендаційної системи** (MVP 0.7.0–0.7.5): quality-aware ранжування Identity, POC-шар E.G.O, комбінаторний оптимізатор команди (beam search), offline proxy evaluation без labeled ground truth та пакет демонстраційної готовності. Система **не є навченою нейронною мережею** — це rule-based / feature-scoring baseline з евристичною оптимізацією комбінацій. Предметна область (Limbus Company) використовується як контрольований бенчмарк для ширшого класу задач: комбінаторна рекомендація за нелінійної взаємодії елементів, неповних даних і відсутності готового числового цільового score. Найкращий proxy score на демо — профіль tremor (87,58/100); найслабший — sinking (69,76). Команда `python scripts/run_full_demo.py` проходить з `demo_status=passed` без зміни seed-файлів.

**Ключові слова:** рекомендаційна система, Limbus Company, інженерія даних, таксономія тегів, аудит якості, гібридний скоринг, пояснюваність.

---

## ЗМІСТ

*[Оновити після верстки з номерами сторінок.]*

---

## ПЕРЕЛІК СКОРОЧЕНЬ

| Скорочення | Розшифровка |
|------------|-------------|
| Identity | Ігрова ідентичність (форма персонажа з унікальним набором скілів) |
| E.G.O | Ігровий шар спорядження/механік (окремий від Identity у проєкті) |
| ML | Machine Learning — машинне навчання |
| CLI | Command Line Interface |
| MVP | Minimum Viable Product |
| CSV | Comma-Separated Values |
| API | Application Programming Interface |
| QA | Quality Assurance / контроль якості |

Повний глосарій — у `docs/coursework_terminology.md`.

---

## ВСТУП

Сучасні рольові ігри з великим ростером персонажів створюють для гравця складний простір рішень: вибір Identity, синергія статусів, типів атак, ресурсів гріха та пасивних здібностей визначає ефективність команди. Limbus Company є **контрольованим бенчмарком** для ширшої методологічної задачі: **комбінаторна рекомендація** за умов нелінійної взаємодії елементів, неповних і шумних даних та **відсутності готового numeric ground-truth score** («ідеальної» команди з числовою міткою). Той самий клас задач виникає в медицині (підбір комбінацій препаратів), esports/sports (drafting і склад команди), HR (формування проєктної команди), хімії/матеріалознавстві (комбінації молекул/матеріалів), AutoML (конфігурації гіперпараметрів і архітектур), гастрономії та парфумерії (поєднання інгредієнтів). У курсовій роботі ці домени згадуються як **аналогічні класи задач**; безпосередньо вони не реалізуються — ілюструють універсальність підходу.

Актуальність роботи полягає у поєднанні класичного циклу розробки систем машинного навчання (від бізнес-розуміння до моніторингу) з практичною задачею рекомендацій у дискретному просторі структурованих сутностей. На відміну від чисто розважального застосування, у курсовому проєкті акцент зроблено на **якісному шарі даних**: прозорій фіксації невизначеності (`UNKNOWN_FROM_SOURCE`), аудиті узгодженості текстів і тегів, окремому pipeline для пасивів і рекомендаціях, що **знижують вагу** ненадійних полів замість ігнорування проблеми.

Мета роботи — розробити та продемонструвати рекомендаційну систему формування білдів на основі нормалізованого датасету Identity, тегів ефектів і метрик якості, придатну для coursework-захисту та подальшого розширення.

Для досягнення мети поставлено такі завдання: (1) зібрати та структурувати каталог Identity; (2) побудувати таксономію тегів і механізми аудиту; (3) обробити пасивні ефекти як окремий шар якості; (4) реалізувати гібридний quality-aware скоринг, шар E.G.O, комбінаторний оптимізатор і proxy evaluation; (5) підготувати пакет демонстраційної готовності; (6) задокументувати pipeline для супроводу та моніторингу.

Об’єкт дослідження — процес підтримки рішень гравця щодо вибору Identity під цільовий білд. Предмет — методи інженерії даних, контролю якості та rule-based / hybrid рекомендацій з пояснюваністю.

У роботі використано публічні wiki-джерела (limbuscompany.wiki.gg, обмежено Fandom), власні CSV-артефакти репозиторію, скрипти Python (pandas, requests, BeautifulSoup) та документацію майлстоунів MVP 0.6.x–0.8.x.

Наукова новизна coursework-рівня полягає в інтегрованому підході «заморозка датасету + quality-aware рекомендації без вимоги ідеальних пасивних тегів», з явним розділенням verified / unverified шару та профілів унікальних механік (зокрема відокремлення Love/Hate від generic Charge).

Практичне значення — наявність відтворюваного pipeline, метрик (`coursework_dataset_metrics.csv`), артефактів демо (`final_demo_summary.csv`, `final_demo_profile_results.csv`) та чернетки звіту для подальшої інтеграції в API чи навчання ранжувальної моделі за наявності feedback.

Структура записки відповідає методології життєвого циклу ML-проєкту: розділи 1–6 охоплюють бізнес-аналіз, інженерія даних, модель, оцінювання, розгортання та моніторинг; наприкінці наведено висновки, джерела та додатки.

**Таблиця 0.1 — Фінальні технічні майлстоуни recommender pipeline**

| Milestone | Результат | Основний артефакт |
|-----------|-----------|-------------------|
| MVP 0.7.0 | Quality-aware ранжування Identity | `quality_aware_recommender.py`, `recommendation_demo_results.csv` |
| MVP 0.7.1 | Імпорт E.G.O POC (5 рядків) | `ego_seed_auto.csv`, `import_ego_from_web.py` |
| MVP 0.7.2 | Інтеграція E.G.O у recommend_team | `ego_recommender.py`, `ego_recommendation_demo_results.csv` |
| MVP 0.7.3 | Комбінаторний оптимізатор команди | `combinatorial_optimizer.py`, `build_optimization_demo_results.csv` |
| MVP 0.7.4 | Offline proxy evaluation | `evaluation.py`, `recommendation_evaluation_summary.csv` |
| MVP 0.7.5 | Demo readiness package | `run_full_demo.py`, `final_demo_summary.csv` |

---

# РОЗДІЛ 1. БІЗНЕС-АНАЛІЗ ТА АНАЛІЗ ДАНИХ

## 1.0 Аналогії предметної області (класи задач)

У таблиці 1.0 наведено **аналогічні класи задач** комбінаторної рекомендації. У coursework реалізовано лише ігровий бенчмарк Limbus Company; інші домени не моделюються, але пояснюють методологічну універсальність.

**Таблиця 1.0 — Аналогічні класи задач (не реалізовані в coursework)**

| Домен | Аналог елементів | Аналог «білду» | Типова складність |
|-------|------------------|----------------|-------------------|
| Медицина | препарати, дози | комбінація ліків | нелінійні взаємодії, обмежені клінічні мітки |
| Esports / sports | гравці, ролі | draft / склад команди | синергії ролей, немає єдиного ground truth |
| HR | співробітники, навички | проєктна команда | soft skills, неповні профілі |
| Хімія / матеріали | компоненти | суміш / композит | експериментальні обмеження |
| AutoML | гіперпараметри, архітектури | конфігурація pipeline | дорогий search space |
| Гастрономія / парфумерія | інгредієнти | рецепт / акорд | суб’єктивна оцінка смаку/аромату |
| **Limbus (цей проєкт)** | Identity, E.G.O | команда 6 Sinners | теги, quality tiers, proxy metrics |

## 1.1 Візія та межі проєкту

### 1.1.1 Бізнес-вимоги

З точки зору «бізнесу» coursework-проєкту зацікавленими сторонами є: гравець (кінцевий користувач рекомендацій), розробник системи (студент) та наглядач (викладач / керівник). Гравцю потрібна підказка, які Identity краще підходять під обраний стиль бою (bleed, rupture тощо), із зрозумілим поясненням. Розробнику потрібен відтворюваний pipeline даних, який не руйнує перевірені записи при масовому імпорті. Наглядачу потрібні прозорі метрики якості та демонстрація, що система враховує обмеження даних, а не приховує їх.

Функціональні бізнес-вимоги зведено до таких груп: (BR-1) наявність повного каталогу Identity за стабільним ключем `id_code`; (BR-2) нормалізовані теги ефектів для порівняння; (BR-3) можливість оцінити ризик помилки запису; (BR-4) рекомендація Identity під профіль білду; (BR-5) рекомендація команди без дублювання одного Sinner; (BR-6) пояснення рекомендації українською або зрозумілою доменною мовою.

Нефункціональні вимоги: (NFR-1) відтворюваність скриптів із кореня репозиторію; (NFR-2) заборона автоматичного злиття auto seed у manual без явної команди; (NFR-3) SHA256-контроль цілісності `identities_seed.csv` після звітних скриптів; (NFR-4) розділення демонстраційного sample dataset (30 ID) і production seed (175 ID).

**Таблиця 1.1 — Ключові метрики датасету Identity (стан на MVP 0.8.0)**

| Показник | Значення | Джерело |
|----------|----------|---------|
| Рядків Identity (manual seed) | 175 | `identities_seed.csv` |
| Колонок схеми | 62 | `identities_seed_template.csv` |
| `is_verified=True` | 5 | `identities_seed.csv` |
| `is_verified=False` | 170 | `identities_seed.csv` |
| Дублікатів `id_code` | 0 | `coursework_dataset_metrics.csv` |
| Статус шару Identity | frozen_for_mvp_with_known_limitations | `coursework_dataset_metrics.csv` |

### 1.1.2 Перетворення бізнес-цілей на задачу машинного навчання

Бізнес-задача «підказати гарний білд» трансформується в задачу **learning-to-rank / recommendation over structured items**: кожен Identity — об’єкт з ознаками (теги, типи атак, гріхи, прапорці якості); цільовий профіль білду — запит; вихід — ранжований список або підмножина для команди.

На поточному етапі **не** застосовується навчання з учителем у класичному сенсі (немає розмічених пар «користувач обрав / не обрав»). Реалізовано **baseline hybrid model**: детермінований скоринг із доменними вагами. У термінології ML lifecycle це коректний перший етап моделі (Model Engineering) перед можливим переходом до learning-to-rank, коли з’являться мітки.

Формально для Identity \(i\) і профілю \(p\):

\[
\text{score}(i,p) = S_{\text{tags}} + S_{\text{sin}} + S_{\text{atk}} + S_{\text{passive}} \cdot w_{\text{passive}}(i) + S_{\text{unique}} + B_{\text{verify}} - P_{\text{quality}}(i)
\]

де \(w_{\text{passive}}\) знижується при `UNKNOWN_FROM_SOURCE` або наявності незастосованої passive proposal; \(P_{\text{quality}}\) залежить від `quality_tier` та audit issues. Деталі — у розділі 3.

## 1.2 Вибір, збір та перевірка даних

Первинні джерела — публічні вікі-сторінки Identity (пріоритет wiki.gg), метадані bulk-імпорту (`identity_import_sources.csv`), ручні уточнення для п’яти verified записів (скріншоти, `source_note`).

Процес збору: сканування `Category:Identities` → HTTP-завантаження HTML → парсинг скілів і пасивів → запис у `identities_seed_auto.csv` (усі `is_verified=False`) → порівняння з manual seed (`compare_identity_seed_rows.py`) → опційний merge лише за явним `id_code` (`merge_reviewed_identities.py`).

Перевірка даних включає: узгодження 62 колонок із шаблоном; перевірку дублікатів `id_code`; звірку manual vs auto (1 id лише в manual: `liu_assoc_south_section_4_ry_sh`, 1 placeholder у auto: `unknown_from_source`); аудит ефектів; пасивний pipeline MVP 0.6.16.

**Таблиця 1.2 — Verified vs unverified**

| Категорія | Кількість | Частка, % |
|-----------|-----------|-----------|
| Verified (`is_verified=True`) | 5 | 2,9 |
| Unverified (`is_verified=False`) | 170 | 97,1 |
| **Разом** | **175** | **100** |

## 1.3 Оцінка здійсненності проєкту

Технічна здійсненність підтверджена: pipeline виконується на стандартному Python 3.x із pandas; 175 рядків обробляються за секунди (рекомендації) або хвилини (wiki fetch для пасивів). Організаційна здійсненність обмежена: повна ручна верифікація 175 Identity не вкладалась у scope coursework; замість цього застосовано **ризик-орієнтований** підхід.

Ризики: шум auto-import тегів; 989 рядків audit типу `missing_expected_tag` (частково консервативні правила); неповні passive_tags (43 UNKNOWN). Мітигація — quality_tier, penalties, окремі proposals без auto-patch seed.

## 1.4 Бачення рішення

### 1.4.1 Vision Statement

*Для гравця Limbus Company, який формує команду під конкретний стиль бою, система рекомендацій на основі нормалізованого каталогу Identity та оцінки якості даних надає ранжовані поради з поясненням, тоді як альтернатива «ручний перегляд 175 вікі-сторінок» є повільною та схильною до помилок.*

### 1.4.2 ML та Non-ML компоненти системи

**Non-ML:** веб-імпорт HTML, парсери, CSV-схеми, скрипти аудиту, review queue, документація, CLI-демо, резервні копії.

**ML-enabled / ML-ready:** ознаки для ранжування (теги, розподіли гріхів, quality_tier), гібридний скоринг як baseline «моделі», майбутній learning-to-rank; legacy `pseudo-score` для demo sample (окремий контур).

**[Рисунок 1.2 — ML та Non-ML компоненти системи]**  
*На рисунку слід показати два шари: (ліворуч) Data/Non-ML — import, taxonomy, audit, passive extract; (праворуч) ML-enabled — feature extraction, build profiles, quality-aware scorer, optional future LTR. Зв’язок із `identities_seed.csv` як центральним сховищем.*

### 1.4.3 Опис ML-пайплайна

1. Збір і нормалізація → `identities_seed.csv` (frozen).  
2. Таксономія + аудит → звіти issues, `quality_tier`.  
3. Пасивний extract/audit → proposals (без зміни seed).  
4. Build profiles (доменні знання).  
5. Scoring + rank → recommendations (0.7.0).  
6. E.G.O compatibility (0.7.2).  
7. Combinatorial optimization (0.7.3).  
8. Proxy evaluation (0.7.4).  
9. Full demo package (0.7.5).  
10. (Майбутнє) збір feedback → LTR model.

**[Рисунок 1.1 — Загальна архітектура системи]**  
*Блоки: Sources → Import/Auto → Manual Seed → Audit/Taxonomy/Passive → Quality Reports → Recommender → CLI/API → User. Підписати файли CSV на стрілках.*

### 1.4.4 Основні системні компоненти

| Компонент | Призначення |
|-----------|-------------|
| `import_identities_from_web.py` | Bulk/test import з wiki |
| `identities_seed.csv` | Джерело істини (175 rows) |
| `effect_tag_taxonomy*.csv` | Словник тегів |
| `audit_identity_effects.py` | Аудит текст↔теги |
| `extract_identity_passives_from_sources.py` | Витяг passive тексту |
| `audit_identity_passives.py` | Пропозиції passive_tags |
| `quality_aware_recommender.py` | Скоринг і рекомендації |
| `ego_recommender.py` | E.G.O scoring |
| `combinatorial_optimizer.py` | Оптимізація команди |
| `evaluation.py` | Proxy metrics |
| `demo_recommend_build.py` | Демо recommend |
| `demo_optimize_build.py` | Демо optimizer |
| `evaluate_recommendations.py` | Демо evaluation |
| `run_full_demo.py` | Повний прогон |

### 1.4.5 Функціональні та нефункціональні можливості

Функціональні — відповідають BR-1…BR-6 (див. п. 1.1.1). Нефункціональні — NFR-1…NFR-4; додатково логування SHA256 seed після звітних операцій.

### 1.4.6 Припущення та залежності

Припущення: wiki-структура сторінок відносно стабільна; англійські назви скілів/тегів; `id_code` унікальний; користувач приймає, що unverified рядки — кандидати, а не еталон.

Залежності: доступ до wiki.gg; Python ecosystem (pandas, requests, bs4); наявність `identity_dataset_final_report.csv` для quality weights.

### 1.4.7 Обсяг та обмеження

**У межах scope:** 175 Identity, 7 build profiles, quality-aware recommender, CLI demo, passive/taxonomy/audit pipelines, coursework docs.

**Поза scope (зафіксовано):** повний каталог E.G.O (зараз 5 POC-рядків); production UI; навчана нейромережа; автоматичний patch passive_tags у seed; supervised accuracy без user labels.

**Таблиця 1.3 — Реалізоване vs заплановане**

| Компонент | Статус |
|-----------|--------|
| Identity catalog 175 rows | Реалізовано |
| Taxonomy 67+54 tags | Реалізовано |
| Effects audit | Реалізовано |
| Passive extract/proposals | Реалізовано |
| Quality-aware recommender | Реалізовано (MVP 0.7.0) |
| E.G.O POC + integration | Реалізовано (5 рядків, MVP 0.7.1–0.7.2) |
| Combinatorial optimizer | Реалізовано (MVP 0.7.3) |
| Proxy evaluation | Реалізовано (MVP 0.7.4) |
| Full demo package | Реалізовано (MVP 0.7.5, demo_status=passed) |
| Learned ranking model | Заплановано |
| Production API integration | Частково (legacy API на sample) |

## 1.5 Вимоги користувача

Користувач (гравець) вводить: профіль білду (наприклад, `bleed`); опційно `top_n`; для команди — `team_size` (типово 6); фільтри `require_verified` / `allow_unverified`.

Очікуваний вихід: таблиця з `rank`, `display_name`, `total_score`, `quality_tier`, `is_verified`, `explanation`, `source_url` для переходу на wiki.

Нефункціонально: відповідь CLI — кілька секунд; збереження результатів у `recommendation_demo_results.csv`.

### 1.5.1 Сценарії використання (Use Cases)

**UC-1 Підбір Identity під профіль.** Актор — гравець або демонстратор на захисті. Передумова: наявний frozen seed. Основний потік: обрати `profile_id` → запустити CLI → отримати top-N з explanation. Постумова: CSV з результатами для звіту.

**UC-2 Формування команди.** Актор — гравець. Обмеження: не більше однієї Identity на Sinner. Базовий режим (MVP 0.7.0) — жадібний відбір; розширений (MVP 0.7.3) — beam search з team-level synergy bonuses.

**UC-5 Повний демо-прогон.** Актор — студент на захисті. Команда `python scripts/run_full_demo.py` виконує recommend → optimize → evaluate; перевіряє SHA256 seed; формує `final_demo_summary.csv`.

**UC-3 Рев’ю якості даних.** Актор — розробник даних. Потік: аудит → review queue high → ручний patch (окремий milestone) → регенерація final report.

**UC-4 Збір метрик для звіту.** Актор — студент. `collect_coursework_metrics.py` агрегує показники без зміни seed.

### 1.5.2 Порівняння з альтернативами

Альтернатива A — повністю ручний підбір: максимальна точність для окремих Identity, але не масштабується на 175 записів. Альтернатива B — чистий collaborative filtering без структурованих тегів: потребує історії виборів гравців, якої немає. Альтернатива C — LLM «на очі» по wiki: ризик галюцинацій і відсутність відтворюваності. Обраний підхід D — структуровані дані + прозорий скоринг — балансує автоматизацію, пояснюваність і відповідність coursework-методології ML lifecycle.

---

# РОЗДІЛ 2. ІНЖЕНЕРІЯ ДАНИХ

## 2.1 Джерела даних

Основне джерело — **limbuscompany.wiki.gg** (MediaWiki HTML). Додатково: Fandom (fallback), limbusdeck (метрики listing, не повний парсинг). Для verified записів — `source_note` зі скріншотів і ручною нормалізацією.

Метадані імпорту: `identity_import_sources.csv` (HTTP status, parsed/missing fields), `identity_import_discovered_sources.csv` (bulk discovery).

## 2.2 Структура identity dataset

Кожен рядок описує одну Identity. Ключ — `id_code` (snake_case slug). Групи колонок: ідентифікація (`display_name`, `sinner`, `faction`, `archetype`); бойові параметри; три attack skills + defense skill (назви, типи атак, гріхи, power, coins, tags, short text); агреговані `status_tags`, `passive_tags`, `ego_focus`; provenance (`source_url`, `source_note`, `is_verified`).

**Таблиця 2.1 — Групи полів схеми (62 колонки)**

| Група | Приклади полів | Призначення |
|-------|----------------|-------------|
| Базові | id_code, display_name, sinner, faction, archetype | Ідентифікація |
| Stats | hp, def, speed_min, speed_max | Базові stats |
| Skill 1–3 | skill_N_name, skill_N_effect_tags, … | Атаки |
| Defense | defense_skill_name, defense_skill_effect_tags, … | Захист |
| Tags | status_tags, passive_tags, ego_focus | Нормалізовані механіки |
| Provenance | source_url, source_note, is_verified | Походження і якість |

**[Рисунок 2.1 — Пайплайн збору та нормалізації даних]**  
*Від Category:Identities → fetch HTML → parse → auto CSV → compare → (optional) merge → manual seed frozen; паралельно taxonomy seed/web.*

## 2.3 Автоматизований імпорт даних

Скрипт `import_identities_from_web.py` підтримує режими `--mode test` (3 POC Identity) та `--mode bulk` (повний listing). Парсер витягує skills, resistances, passive blobs, нормалізує skill copies vs coin count, додає `importer_parser_version` у `source_note`. Усі bulk-рядки в auto seed мають `is_verified=False`. Manual seed **не** перезаписується автоматично.

Етапи bulk-імпорту деталізовано так. Спочатку виконується discovery slug-ів із категорії вікі з фільтрацією hub-сторінок. Для кожного slug — HTTP GET із фіксацією статусу в `identity_import_sources.csv`. HTML парситься через BeautifulSoup: таблиці скілів, блоки passive, опори (resistances). Результат записується в `identities_seed_auto.csv` (175 рядків у поточному стані репозиторію). Паралельно `compare_identity_seed_rows.py` будує `identity_seed_comparison_report.csv` для рев’ю розбіжностей manual vs auto. Це критично, бо єдиний рядок лише в manual (`liu_assoc_south_section_4_ry_sh`) і placeholder `unknown_from_source` в auto свідчать про асиметрію джерел, а не про «помилку» одного з файлів без контексту.

### 2.3.1 Версіонування імпортера

У `source_note` фіксується `importer_parser_version` (наприклад, `0.6.9_bulk`). Зміна парсера без зміни seed-рядків може змінити auto CSV при повторному bulk — тому manual seed залишається frozen, а auto — ефемерний шар кандидатів для merge.

## 2.4 Нормалізація та стандартизація даних

Нормалізація включає: snake_case `id_code`; lowercase semicolon-separated теги; правила passive scope (`active_combat_only`, `support_slot_only`); захист verified seed (merge лише явний); резервні копії перед небезпечними операціями в `data/interim/backups/`.

## 2.5 Таксономія тегів ефектів

Manual taxonomy (`effect_tag_taxonomy.csv`) — 67 рядків, `is_verified=True` для curated core. Auto taxonomy — 54 рядки з importer rules і mining seed columns. При дублікаті `tag` перемагає manual. Колонки `audit_strength`, `audit_expected_when` керують шумом аудиту (MVP 0.6.14.1). Love/Hate **окремо** від generic `charge`.

**Таблиця 2.2 — Таксономія**

| Шар | Рядків | Примітка |
|-----|--------|----------|
| Manual | 67 | Ядро, unique mechanics |
| Auto | 54 | Доповнення з імпортера/seed |
| **Разом (унікальні tag)** | **121** | manual перекриває auto |

**[Рисунок 2.3 — Таксономія тегів ефектів]**  
*Два шари manual/auto, категорії status/buff/unique_mechanic, приклад Love/Hate ≠ charge.*

## 2.6 Аудит якості даних

`audit_identity_effects.py` генерує `identity_effects_audit_report.csv` (1312 rows) та summary per Identity. Типи issues: `missing_expected_tag`, `tag_without_text_support`, `missing_effect_tags`, `optional_unique_mechanic_tag_missing` тощо. Severity: high 43, medium 190, low 1079 (агреговані рядки звіту, не унікальні Identity).

**Таблиця 2.3 — Розподіл audit severity**

| Severity | Кількість рядків звіту |
|----------|------------------------|
| high | 43 |
| medium | 190 |
| low | 1079 |
| **Разом** | **1312** |

`audit_priority` на Identity: high 43, medium 54, low 78. High review queue — 43 Identity (`identity_review_queue_high.csv`).

`finalize_identity_dataset_report.py` обчислює `quality_tier` для кожного `id_code`.

**Таблиця 2.3б — quality_tier**

| quality_tier | Кількість Identity |
|--------------|-------------------|
| unverified_low_risk | 74 |
| unverified_medium_risk | 53 |
| unverified_high_risk | 43 |
| verified_clean | 4 |
| verified_needs_minor_cleanup | 1 |

**[Рисунок 2.2 — Схема аудиту якості даних]**  
*seed → audit_identity_effects → report/summary → review queue → final_report (quality_tier).*

## 2.7 Обробка пасивних ефектів

MVP 0.6.16: `extract_identity_passives_from_sources.py` — `source_note` + wiki.gg → `identity_passives_extracted.csv` (170 з витягнутим текстом). `audit_identity_passives.py` — proposals у `identity_passive_tag_proposals.csv` (172 rows): high 2, medium 105, low 65; apply_after_manual_review 107; **без** auto-patch seed.

**Таблиця 2.4 — Passive audit**

| Показник | Значення |
|----------|----------|
| passive_tags UNKNOWN | 43 |
| Passive text extracted | 170 |
| Proposal rows | 172 |
| Unique mechanic rows | 56 |

## 2.8 Підготовка ознак для рекомендаційної системи

Ознаки для скорингу формуються з: об’єднання tag fields Identity; build profile (core/secondary/passive/unique lists); quality_row (`quality_tier`, issues); passive_quality_weight; boolean `is_verified`. Поля підготовляються в пам’яті при виклику `QualityAwareRecommender` — окремий processed CSV для ML training **не** створювався (baseline rule model).

### 2.8.1 Матриця готовності полів до рекомендацій

| Група полів | Готовність | Примітка |
|-------------|------------|----------|
| id_code, display_name, sinner | Висока | Ключі стабільні |
| skill_*_effect_tags | Середня | Аудит missing_expected_tag |
| status_tags | Середня | Залежить від імпортера |
| passive_tags | Низька–середня | 43 UNKNOWN |
| is_verified | Висока (5 рядків) | Явний прапорець |
| source_url | Висока | Для explainability |

### 2.8.2 Зв’язок із CRISP-ML

Фаза Data Preparation у CRISP-ML охоплює збір, опис, якість і трансформацію. У проєкті трансформація до «feature vector» відбувається лениво в recommender, а не в окремому feature store — свідоме спрощення для coursework MVP, яке не заважає наступному експорту `features.parquet` для LTR.

---

# РОЗДІЛ 3. ІНЖЕНЕРІЯ МОДЕЛІ МАШИННОГО НАВЧАННЯ

## 3.1 Визначення метрик якості моделі

Оскільки навченої моделі немає, метрики розділено на **proxy metrics** coursework MVP:

| Метрика | Опис |
|---------|------|
| Top-k presence | Чи повертаються k Identity для кожного профілю |
| Score spread | Чи є диференціація total_score |
| Verified@top-k | Частка verified у топі (очікувано низька загалом) |
| Explainability fill | Наявність non-empty explanation |
| Team sinner uniqueness | 6 різних Sinners у team demo |
| Runtime | Час виконання demo < 1 хв без wiki fetch |

Класичні ML-метрики (Precision@k, NDCG) потребують ground truth — заплановано на етап з user feedback.

## 3.2 Вибір алгоритмічного підходу

Обрано **гібридний rule-based ranker** з domain profiles замість нейромережі через: відсутність розмічених preference labels; необхідність пояснюваності для захисту; домінування структурованих тегів над сирими текстами.

Legacy `src/recommender.py` + `pseudo-score` залишено для **демо sample 30 ID** і не змішується з 175 frozen seed у MVP 0.7.0.

У науковій літературі рекомендаційні системи поділяють на content-based, collaborative та hybrid. Поточна реалізація належить до **content-based hybrid**: контент — теги та атрибути Identity; «collaborative» шар відсутній через брак матриці взаємодій користувач–об’єкт. Проте архітектура залишає місце для додавання collaborative сигналу пізніше без переписування data pipeline.

### 3.2.1 Чому не нейромережа на поточному етапі

Навчання deep learning вимагає великої розміченої вибірки та стабільних ембедінгів текстів. Короткі skill texts у seed — шумні; 5 verified рядків недостатні для supervised fine-tuning. Rule-based quality-aware scorer дає детерміновану поведінку для захисту та baseline для майбутнього порівняння. Це узгоджується з практикою ML-проєктів: спочатку проста інтерпретована модель, потім ускладнення за метриками на hold-out.

## 3.3 Додавання доменних знань

Доменні знання закодовано в `build_profiles.py`: сім профілів відповідають популярним archetype/status стратегіям Limbus. Для charge явно виключено Love/Hate family (`LOVE_HATE_TAG_BLOCKLIST`).

**Таблиця 3.1 — Профілі білдів (скорочено)**

| profile_id | core_tags (приклад) | unique_mechanics (приклад) |
|------------|---------------------|----------------------------|
| bleed | bleed, bleed_count | bloodfeast, nails, gaze |
| rupture | rupture, rupture_count | deathrite, linebreaker, strider_wu/mao |
| tremor | tremor, tremor_count, tremor_burst | concussion |
| sinking | sinking, sinking_count | — |
| burn | burn | — |
| poise | poise, poise_count | — |
| charge | charge, charge_count | borrowed_time (не love_hate) |

## 3.4 Опис quality-aware scoring

Ваги: core ×3.0, secondary ×1.5, sin/attack ×1.0, passive ×2.0×w_passive, unique ×2.5, archetype match +2.0, verified +1.0. Penalty від quality_tier (0.45–1.0) та high/medium issues. `passive_quality_weight`: 0.2 якщо UNKNOWN; max 0.5 якщо є proposal row.

**[Рисунок 3.1 — Алгоритм quality-aware scoring]**  
*Блок-схема: input Identity row → extract tags → match profile → apply weights → apply quality/passive weights → total_score.*

## 3.5 Профілі білдів

Профіль — immutable `BuildProfile` dataclass із переліками тегів і useful_attack_types / useful_sins. Розширення — додавання нового ключа в `BUILD_PROFILES`.

## 3.6 Формування рекомендацій identity

`recommend_identities(profile_id, top_n, …)` фільтрує за sinner / verified flags, сортує за `total_score`, повертає dict з matched_* полями та `explanation` українською (генерується в scorer).

## 3.7 Формування команди (базовий режим)

`recommend_team(profile_id, team_size=6)` жадібно обирає топ Identity з унікальним `sinner`; повертає `TeamRecommendation` із covered tags і `quality_risk_summary` (verified count, high_risk count). З опцією `include_ego=True` додає рекомендації E.G.O та проксі sin generation.

## 3.8 Шар E.G.O (MVP 0.7.1–0.7.2)

`ego_recommender.py` завантажує verified `ego_seed.csv` (порожній) та `ego_seed_auto.csv` (**5** POC-рядків). Функції: `parse_sin_resource_cost`, `score_ego_for_profile`, `recommend_ego_for_identity`, `estimate_team_sin_generation` (проксі за `skill_*_sin`). Love/Hate **не** зводиться до generic Charge. E.G.O не зливається в verified seed автоматично.

## 3.9 Комбінаторний оптимізатор (MVP 0.7.3)

`combinatorial_optimizer.py` реалізує `optimize_build(profile_id, team_size=6, candidate_pool_size=40, strategy="beam")`:

1. Формує пул із топ-`candidate_pool_size` Identity за quality-aware score.  
2. **Beam search** (ширина 25): на кожному кроці розширює часткові команди, зберігає top-K за team score.  
3. Обмеження: ≤1 Identity на Sinner.  
4. Альтернатива: `strategy="greedy"` — локальний жадібний добір.

**Чому не exhaustive search:** простір C(175, 6) ≈ 2,3×10¹⁰ комбінацій — обчислювально неприйнятно для coursework; beam search дає практичний компроміс між якістю та часом (~3 хв на 7 профілів).

**Формула team score (спрощено):**

\[
\text{team\_score} = \sum_i \text{score}(i,p) + B_{\text{core}} + B_{\text{sec}} + B_{\text{unique}} + B_{\text{sin}} + B_{\text{ego}} + B_{\text{diversity}} - P_{\text{quality}} - P_{\text{passive}}
\]

де \(B_{\text{core}}\) — бонус за покриття core-тегів профілю командою; \(B_{\text{ego}}\) — сумісність E.G.O (якщо `include_ego=True`); штрафи знижують ризик unverified high-risk та UNKNOWN passive.

**[Рисунок 3.3 — Комбінаторний оптимізатор білдів]**  
*На схемі: candidate pool (top-40) → beam search (≤1 Sinner) → team score components (identity sum, tag coverage, unique mechanics, sin proxy, E.G.O, diversity, quality/passive penalties) → ranked teams з explanation_uk.*

**[Рисунок 3.2 — Процес формування рекомендацій]**  
*Profile select → score all identities → rank → (optional) team pick by sinner / beam optimizer → E.G.O layer → output CSV/CLI.*

**Таблиця 3.2 — Поля виходу рекомендації**

| Поле | Опис |
|------|------|
| rank | Позиція в рейтингу |
| id_code | Ключ Identity |
| display_name | Назва |
| total_score | Підсумковий бал |
| matched_core_tags | Збіг ядра |
| quality_tier | Ризик якості |
| is_verified | Прапорець перевірки |
| explanation | Пояснення |
| source_url | Посилання на wiki |

---

# РОЗДІЛ 4. ОЦІНЮВАННЯ РЕКОМЕНДАЦІЙНОЇ МОДЕЛІ

## 4.1 Offline proxy evaluation (MVP 0.7.4)

Оскільки **немає labeled ground truth** для «найкращих команд», застосовано **offline proxy metrics** — не supervised accuracy, а індикатори покриття, ризику та пояснюваності для explainable recommender.

**Метрики (діапазон 0–1, крім overall_proxy_score 0–100):**

| Метрика | Зміст |
|---------|--------|
| `core_tag_coverage` | Частка core-тегів профілю в команді |
| `secondary_tag_coverage` | Другорядні теги |
| `unique_mechanic_coverage` | Унікальні механіки профілю |
| `sin_coverage` | Покриття `useful_sins` (проксі skill sin) |
| `ego_coverage` | Частка Sinners з E.G.O в POC-датасеті |
| `team_diversity` | Унікальні Sinners / розмір команди |
| `average_identity_quality` | Середній weight за `quality_tier` |
| `quality_risk_score` | ↑ = більше ризику (high_risk, audit) |
| `passive_uncertainty_score` | ↑ = гірша невизначеність пасивів |
| `explainability_score` | Наявність тегів, компонентів, explanation_uk |
| `overall_proxy_score` | Зважена сума 0–100 (див. `evaluation.py`) |

**[Рисунок 4.1 — Схема offline proxy evaluation]**  
*Optimized teams → coverage metrics (core/secondary/unique/sin) → ego_coverage → diversity & quality risk → explainability → overall_proxy_score; без порівняння з ground-truth labels.*

**Таблиця 4.2 — Результати proxy evaluation за профілями (best team, team_rank=1)**

| Profile | Proxy score | Main strengths | Weaknesses |
|---------|-------------|----------------|------------|
| tremor | 87,58 | повне core; другорядні теги; unique mechanics | passive uncertainty |
| bleed | 86,29 | повне core; другорядні; unique mechanics | passive proposals |
| rupture | 85,22 | повне core; Heishou механіки | passive uncertainty |
| burn | 78,87 | повне core burn | quality risk; passives |
| charge | 76,51 | sin/ego proxy | мало unique mechanics |
| poise | 74,24 | core poise | passive uncertainty |
| sinking | 69,76 | secondary/sin | часткове core (50%) |

Середній best proxy по профілях: **79,78** (`final_demo_summary.csv`). Найкращий — **tremor**; найслабший — **sinking** (неповне покриття `sinking`/`sinking_count` у core).

Джерела: `recommendation_evaluation_summary.csv`, `build_optimization_demo_results.csv`.

## 4.2 Валідація працездатності

Виконано повний прогон:

```
python scripts/run_full_demo.py
```

(внутрішньо: `demo_recommend_build.py --all-demos --include-ego`, `demo_optimize_build.py --all-profiles --include-ego`, `evaluate_recommendations.py`).

`demo_status=passed`; `identities_seed.csv` та `ego_seed_auto.csv` SHA256 не змінювались.

## 4.3 Оцінка якості даних як частина оцінювання моделі

Якість даних — складова валідності рекомендацій. При `unverified_high_risk` penalty знижує score; при UNKNOWN passive — зменшується внесок passive tags. Це запобігає ситуації, коли відсутність даних трактується як «нейтральна».

## 4.4 Пояснюваність рекомендацій

Кожен рядок містить `explanation`, наприклад: «ядро: bleed, bleed_count; другорядні: bloodfeast; якість: unverified_low_risk (вага 0.85)». Це підтримує вимогу interpretability для coursework.

## 4.5 Демонстраційні результати (ранжування Identity)

`recommendation_demo_results.csv` — 77 rows (режим `--all-demos`): 7 профілів × top-10 + tremor team summary.

**Таблиця 4.1 — Приклади топ-1 (демо)**

| Профіль | Identity (rank 1) | score | quality_tier | verified |
|---------|-------------------|-------|--------------|----------|
| bleed | The Manager of La Manchaland Don Quixote | 21.0 | verified_clean | True |
| rupture | Heishou Pack - Wu Branch Adept Yi Sang | 30.5 | verified_clean | True |
| tremor (team lead) | Heishou Pack - Wu Branch Adept Yi Sang | 22.5 | verified_clean | True |
| charge | W Corp. L3 Cleanup Captain Outis | 13.26 | unverified_medium_risk | False |

Спостереження: verified Identity з доменно сильними тегами (Heishou, La Manchaland, Grips Faust) потрапляють у топ; rupture-профіль найбільш «насичений» унікальними механіками.

## 4.6 Обмеження оцінювання

Відсутність ground truth labels — proxy metrics **не** є accuracy; E.G.O лише 5 POC-рядків; passive uncertainty висока для більшості команд; не вимірюється fairness по Sinners; demo CSV перезаписуються при повному прогоні.

### 4.4.1 Аналіз розподілу quality_tier у топ-10

Для профілів bleed, rupture, tremor у top-10 переважають `unverified_low_risk` та `unverified_medium_risk`; verified з’являються на верхніх позиціях, коли доменний збіг тегів сильний (Heishou rupture, La Manchaland bleed). Це підтверджує, що verified bonus (+1.0) не домінує над tag match (+3.0 на core), але все ж піднімає перевірені записи при рівній механіці.

### 4.4.2 Критерії прийняття MVP 0.7.0

| Критерій | Результат |
|----------|-----------|
| Усі 7 профілів повертають ≥1 Identity | Так |
| Team demo: 6 унікальних Sinners | Так |
| explanation не порожній | Так |
| Seed SHA256 стабільний після demo | Так |
| Charge не плутає Love/Hate | Так (окремий blocklist) |

### 4.5.1 План формальної оцінки (майбутнє)

Після появи міток «гравець обрав Identity X для профілю Y» можна обчислити Precision@k, Recall@k, NDCG@k та порівняти rule baseline з learning-to-rank (XGBoost/LightGBM ranker на ознаках із п. 2.8).

---

# РОЗДІЛ 5. РОЗГОРТАННЯ

## 5.1 Поточний спосіб запуску

Середовище: Python 3, `pip install -r requirements.txt` (за фактичним `requirements` репозиторію). Робоча директорія — корінь проєкту. Дані читаються з `data/interim/`.

## 5.2 Demo readiness package (MVP 0.7.5)

**Повна команда демо:**

```bash
python scripts/run_full_demo.py
```

Статус останнього прогону: **`demo_status=passed`**. Скрипт перевіряє SHA256 `identities_seed.csv` та `ego_seed_auto.csv` до і після прогону.

**Таблиця 5.1 — Файли виходу демо**

| File | Purpose |
|------|---------|
| `final_demo_summary.csv` | Агреговані метрики pipeline, demo_status |
| `final_demo_profile_results.csv` | 7 профілів: proxy score, команда, strengths/weaknesses |
| `recommendation_demo_results.csv` | Ранжування Identity (all-demos) |
| `ego_recommendation_demo_results.csv` | E.G.O рекомендації |
| `build_optimization_demo_results.csv` | Оптимізовані команди |
| `build_optimization_team_details.csv` | Учасники команд |
| `recommendation_evaluation_summary.csv` | Proxy evaluation по профілях |
| `recommendation_evaluation_profile_details.csv` | Метрики по командах |

Документація сценарію: `docs/demo_scenario.md`, `docs/demo_commands.md`, `docs/demo_explanation_for_supervisor.md`.

## 5.3 Демонстраційні CLI-сценарії (точкові)

```bash
python scripts/demo_optimize_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_optimize_build.py --profile rupture --team-size 6 --include-ego
python scripts/evaluate_recommendations.py
```

`demo_recommend_build.py` — окремі профілі та `--all-demos --include-ego`.

**[Рисунок 5.1 — Демонстраційний сценарій запуску CLI]**  
*Послідовність: `run_full_demo.py` → recommend → optimize → evaluate → final_demo_*.csv; альтернатива — точкові команди для слайдів.*

## 5.4 Інтеграція в майбутній API/frontend

У репозиторії існує `api/main.py` для legacy sample recommender (`GET /recommend`). Інтеграція quality-aware шару потребує нового endpoint, який викликає `QualityAwareRecommender` і повертає JSON з explanation. Frontend не змінювався в MVP 0.7.0.

## 5.5 Управління версіями та резервними копіями

Git для коду; CSV seed frozen з перевіркою SHA256; `data/interim/backups/` для timestamped copies перед merge/patch операціями (documented у `data_pipeline.md`).

### 5.5.1 Контроль цілісності seed

Після будь-якого скрипта, що торкається interim CSV, у coursework-практиці рекомендується звіряти SHA256 `identities_seed.csv` з еталоном у `coursework_dataset_metrics.csv` (`identities_seed_sha256`). Зміна хешу без документованого milestone — сигнал регресії.

### 5.5.2 Середовища розгортання

| Середовище | Призначення | Стан |
|------------|-------------|------|
| Local dev | Розробка, demo CLI | Реалізовано |
| Coursework demo | Захист, ноутбук | Реалізовано |
| Staging API | JSON recommender | Заплановано |
| Production UI | Веб-інтерфейс | Поза scope |

---

# РОЗДІЛ 6. МОНІТОРИНГ ТА ОБСЛУГОВУВАННЯ

## 6.1 Моніторинг якості даних

Періодичний запуск: `collect_coursework_metrics.py`, `finalize_identity_dataset_report.py`, `audit_identity_effects.py`. Порівняння метрик у часі (rows, UNKNOWN passive count, audit high count). Алерти coursework-рівня: зміна SHA256 seed без approval; зростання `unverified_high_risk` без зміни audit rules.

## 6.2 Оновлення датасету

Нові Identity — через import → auto CSV → manual review → `merge_reviewed_identities.py --id <id_code>`. Заборонено mass merge. Пасивні оновлення — proposals → manual approval → окремий patch milestone (не змішувати з recommender MVP).

## 6.3 Повторний аудит і review queue

Після змін імпортера або taxonomy — регенерація audit і `build_identity_review_queue.py`. Пріоритет — 43 high queue Identity.

## 6.4 Подальше наповнення E.G.O шару

Зараз: **5** POC-рядків у `ego_seed_auto.csv`; verified `ego_seed.csv` порожній. План: bulk import E.G.O → ручний рев’ю → розширення ego_coverage у proxy evaluation.

## 6.5 Підтримка recommender pipeline

Регулярні дії супроводу:

- `python scripts/run_full_demo.py` — повторна перевірка demo_status і seed SHA256.  
- `python scripts/evaluate_recommendations.py` — оновлення proxy metrics після змін optimizer.  
- `python scripts/demo_optimize_build.py --all-profiles --include-ego` — регенерація команд.  
- Покращення passive parser (зменшення UNKNOWN).  
- Збір user feedback для майбутнього supervised ranking / learning-to-rank.

Етапи розвитку моделі: (1) safe passive patches після рев’ю; (2) повний E.G.O dataset; (3) user labels; (4) LTR vs rule baseline; (5) A/B тест.

**[Рисунок 6.1 — Цикл моніторингу та оновлення даних]**  
*Monitor metrics → triage queue → patch/import → re-audit → refresh recommender demo → document in CHANGELOG.*

**Таблиця 6.1 — Відомі обмеження та мітигація**

| Обмеження | Мітигація |
|-----------|-----------|
| 170 unverified | quality_tier, penalties |
| 43 UNKNOWN passive | w_passive=0.2, extract pipeline |
| 1312 audit rows | severity tiers, не block deploy |
| E.G.O POC only (5 rows) | bulk import + review |
| No neural model | hybrid baseline + future LTR |
| No ground truth teams | proxy evaluation only |

---

# ВИСНОВКИ

У курсовій роботі реалізовано **повний цикл** від збору даних до демонстраційного пакету recommender pipeline:

**збір і аудит даних** → **quality-aware рекомендації** → **комбінаторна оптимізація команди** → **offline proxy evaluation** → **demo readiness package**.

Сформовано заморожений датасет із **175** Identity та **62** колонками (**5** verified / **170** unverified). Побудовано таксономію, аудит ефектів і пасивний pipeline. Реалізовано **гібридну рекомендаційну систему** (не нейромережу): rule-based / feature-scoring baseline, шар E.G.O (POC 5 рядків), beam-search оптимізатор з team-level synergy, proxy metrics без labeled ground truth. Команда `python scripts/run_full_demo.py` завершується з **`demo_status=passed`**; seed-файли не змінюються.

За proxy evaluation найкращі профілі — **tremor** (87,58), **bleed** (86,29), **rupture** (85,22); найслабший — **sinking** (69,76), що корелює з неповним core coverage. Доведено, що комбінаторні рекомендації можливі за неповних passive_tags і переважно unverified даних — за умови quality-aware штрафів і пояснюваного виходу.

Методологічно Limbus Company використано як **контрольований бенчмарк** для класу задач комбінаторної рекомендації (аналогії: медицина, esports drafting, HR, AutoML тощо). Практична цінність — відтворюваний репозиторій, `final_demo_summary.csv`, документація для захисту та основа для learning-to-rank за наявності user feedback.

---

# СПИСОК ВИКОРИСТАНИХ ДЖЕРЕЛ

1. Limbus Company Wiki (wiki.gg). Category: Identities. URL: https://limbuscompany.wiki.gg/wiki/Category:Identities (дата звернення: 2026).

2. Документація pandas: DataFrame, read_csv. URL: https://pandas.pydata.org/docs/ (дата звернення: 2026).

3. Матеріали дисципліни з машинного навчання / CRISP-ML — методологія життєвого циклу ML-проєкту [вказати за методичкою кафедри].

4. Project Arts Kagami. Limbus Company [електронний ресурс] — контекст ігрового домену.

5. Репозиторій coursework: `docs/data_pipeline.md`, `docs/recommender_mvp_0_7.md`, `CHANGELOG.md` (внутрішні артефакти, 2026).

---

# ДОДАТКИ

**Додаток А** — Повний експорт `coursework_dataset_metrics.csv`.

**Додаток Б** — Зразок рядків `identities_seed_template.csv` (перелік колонок).

**Додаток В** — Перелік verified Identity (5 `id_code`).

**Додаток Г** — Фрагмент `recommendation_demo_results.csv` (топ-3 на профіль).

**Додаток Ґ** — `final_demo_profile_results.csv` (7 профілів, proxy scores).

**Додаток Д** — Приклад виклику `run_full_demo.py` та точкових demo-команд (листинг у Word, шрифт 12 для коду).

**Додаток Е** — Рисунки з `docs/coursework_figures_plan.md` (експорт PNG).

---

*Кінець чернетки. Орієнтовний обсяг після верстки в Word з таблицями та рисунками: 45–55 сторінок.*
