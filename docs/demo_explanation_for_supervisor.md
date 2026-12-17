# Пояснення системи для керівника (MVP 0.7.5)

## Короткий зміст

Розроблено **прототип гібридної рекомендаційної системи** для підбору ігрових (або аналогічних) елементів у **команду** під заданий профіль задачі. Предметна область (Limbus Company) обрана як **документований бенчмарк** з багатими структурованими ознаками; методологія застосовна до інших доменів з комбінаторною взаємодією та слабкими мітками.

---

## Постановка задачі

Потрібно рекомендувати **набір з 6 елементів** (Identity / персонажі) так, щоб:

1. кожен елемент відповідав профілю збірки (bleed, rupture, …);
2. **разом** команда покривала синергійні теги та механіки;
3. враховувалась **якість джерел даних** (verified vs unverified, аудит);
4. опційно підбиралось E.G.O за тими ж правилами.

**Відсутні** розмічені пари «команда → оптимальний результат бою». Тому неможливо навчити класичну регресійну або ranking-модель з ground truth.

---

## Архітектура рішення

1. **Профілі збірок** — експертно задані набори core/secondary тегів, useful sins, unique mechanics (`build_profiles.py`).

2. **Quality-aware скоринг Identity** — лінійна комбінація збігів тегів з вагами `quality_tier`, штрафами за UNKNOWN passive_tags та audit issues (`quality_aware_recommender.py`).

3. **Шар E.G.O (POC)** — окремий скоринг за тегами, sin affinity, проксі resource feasibility (`ego_recommender.py`); датасет наразі 5 рядків.

4. **Комбінаторний оптимізатор** — beam search по топ-кандидатах, team-level бонуси за покриття тегів і механік (`combinatorial_optimizer.py`). Це **евристика**, не гарант глобального оптимуму.

5. **Offline proxy evaluation** — метрики покриття, diversity, ризику, explainability; зведений `overall_proxy_score` 0–100 (`evaluation.py`).

---

## Чому не нейромережа

- Немає **цільової змінної** (немає «правильної» команди з числовою оцінкою).
- Дані **sparse і шумні** (auto-import, UNKNOWN поля).
- Для курсового MVP потрібна **пояснюваність** (теги, компоненти score, текст українською).

Підхід з **feature scoring + combinatorial search + proxy metrics** є **валідним baseline** для weakly labeled recommendation і combinatorial design tasks (див. drug combination screening, team formation без повних матч-логів).

---

## Що показує демонстрація

- Стабільний pipeline: recommend → optimize → evaluate.
- Порівняння **7 профілів** за proxy score (найкращі: tremor, bleed, rupture; найслабший: sinking).
- **Цілісність seed**: `identities_seed.csv` і `ego_seed_auto.csv` не змінюються під час демо.

Команда: `python scripts/run_full_demo.py`

---

## Обмеження (чесно для захисту)

| Обмеження | Наслідок |
|-----------|----------|
| 170/175 unverified Identity | Рекомендації quality-aware, не «тільки перевірені» |
| 5 E.G.O POC | ego_coverage низький для більшості Sinners |
| Proxy metrics ≠ accuracy | Не стверджувати «модель точна на X%» |
| Немає API/frontend | Демо CLI + CSV |

---

## Подальша робота

- Збір **user feedback** / експертних оцінок команд для weak supervision.
- **Learning-to-rank** поверх тих самих ознак при наявності міток.
- Розширення E.G.O dataset, покращення passive parser.
- Інтеграція в production API (окремий етап).

---

*Деталі реалізації: `docs/recommender_mvp_0_7.md`, `docs/demo_scenario.md`.*
