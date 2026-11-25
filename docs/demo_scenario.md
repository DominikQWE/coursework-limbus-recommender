# Сценарій демонстрації recommender pipeline (MVP 0.7.5)

## 1. Мета демонстрації

Показати робочий прототип **гібридної рекомендаційної системи** для підбору команди Identity (і опційно E.G.O) під профіль збірки (bleed, rupture, tremor тощо) на основі:

- доменних тегів і механік;
- quality-aware ваг даних;
- комбінаторної оптимізації команди;
- offline proxy-оцінки без labeled ground truth.

Демо призначене для **захисту курсової** та перевірки цілісності pipeline без зміни seed-файлів.

---

## 2. Що саме демонструється

| Етап | MVP | Що робить |
|------|-----|-----------|
| Рекомендації Identity + E.G.O | 0.7.0 / 0.7.2 | Ранжування ідентичностей і POC E.G.O за профілем |
| Оптимізація команди | 0.7.3 | Beam search: 6 Sinners, team-level synergy |
| Proxy evaluation | 0.7.4 | Метрики покриття, ризику, пояснюваності |
| Повний прогон | 0.7.5 | Одна команда запускає весь ланцюжок |

---

## 3. Чому це не просто гра, а задача комбінаторної рекомендації

Limbus Company використовується як **контрольований бенчмарк** для ширшого класу задач:

- підбір **комбінацій елементів** (ідентичності, E.G.O) з **нелінійною взаємодією** (синергії тегів, унікальні механіки);
- **неповні дані** (UNKNOWN passive_tags, 170/175 unverified);
- **немає готового numeric ground truth** для «найкращої команди».

Аналогії: drug combinations, esports drafting, team assembly, molecular design, AutoML configs.

---

## 4. Передумови запуску

- Python 3.10+ з залежностями проєкту (`pandas` тощо).
- Робоча директорія — **корінь репозиторію**.
- Наявні файли:
  - `data/interim/identities_seed.csv` (175 рядків)
  - `data/interim/identity_dataset_final_report.csv`
  - `data/interim/ego_seed_auto.csv` (5 POC E.G.O)
- **Не потрібен** інтернет для демо (усі дані локальні).

---

## 5. Команда повного демо

```bash
python scripts/run_full_demo.py
```

Три кроки послідовно:

1. `python scripts/demo_recommend_build.py --all-demos --include-ego`
2. `python scripts/demo_optimize_build.py --all-profiles --include-ego`
3. `python scripts/evaluate_recommendations.py`

Час виконання: **~5–10 хвилин** (оптимізація всіх профілів найдовша).

Результати: `data/interim/final_demo_summary.csv`, `data/interim/final_demo_profile_results.csv` та проміжні CSV.

---

## 6. Команди точкового демо

```bash
python scripts/demo_optimize_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_optimize_build.py --profile rupture --team-size 6 --include-ego
python scripts/evaluate_recommendations.py
```

Окремі профілі — для швидкого показу на захисті (~30 с на профіль + оцінка).

---

## 7. Сценарій пояснення для керівника

1. **Контекст даних:** 175 Identity, 5 verified; quality tiers з аудиту; E.G.O — POC 5 рядків.
2. **Профіль збірки:** наприклад bleed — core-теги `bleed`, `bleed_count`, механіки nails/bloodfeast.
3. **Рекомендації:** система не виключає unverified, а **знижує вагу** за ризиком.
4. **Оптимізатор:** не перебирає всі C(175,6), а beam search по топ-40 кандидатах.
5. **Результат:** команда з 6 різних Sinners, пояснення українською, компоненти score.
6. **Оцінка:** proxy score 0–100 — не accuracy, а покриття тегів + ризики + explainability.
7. **Обмеження:** немає нейромережі та ground truth; це baseline для sparse recommendation.

Детальніше — `docs/demo_explanation_for_supervisor.md`.

---

## 8. Очікувані результати

- `demo_status = passed` у `final_demo_summary.csv`
- **7 профілів** у `final_demo_profile_results.csv`
- Найкращі proxy (орієнтовно): **tremor ~87.6**, **bleed ~86.3**, **rupture ~85.2**
- Найслабший: **sinking ~69.8** (часткове core coverage)
- SHA256 `identities_seed.csv` та `ego_seed_auto.csv` **без змін**

---

## 9. Як інтерпретувати score

**`team_score` (оптимізатор)** — сума індивідуальних score Identity + бонуси за покриття тегів/механік/гріхів/E.G.O − штрафи за quality/passive uncertainty. Вищий = краща **евристична** збірка для профілю. Не порівнювати між різними профілями напряму.

**`individual_score`** — quality-aware збіг однієї Identity з профілем (теги, sins, verification, penalties).

---

## 10. Як інтерпретувати proxy evaluation

**`overall_proxy_score` (0–100)** — зважена комбінація:

- покриття core/secondary/unique тегів;
- sin coverage (проксі skill slots);
- ego coverage (частка Sinners з E.G.O в POC);
- diversity, average identity quality;
- explainability;
- мінус штрафи за quality risk і passive uncertainty.

**Не є** supervised accuracy. Використовується для **порівняння профілів** і демонстрації слабких місць pipeline.

---

## 11. Відомі обмеження

- E.G.O — лише 5 POC-рядків; більшість Sinners без E.G.O.
- Passive tags часто UNKNOWN; proposals не застосовані до seed.
- Sin generation — проксі, не симуляція бою.
- API / frontend не підключені.
- Seed-файли **не змінюються** під час демо.

---

## 12. Що планується далі

- Оновлення **курсового звіту** результатами MVP 0.7.3–0.7.5.
- Масовий імпорт E.G.O, user feedback, supervised ranking (майбутні майлстоуни).

Див. також: `docs/demo_commands.md`, `docs/recommender_mvp_0_7.md`.
