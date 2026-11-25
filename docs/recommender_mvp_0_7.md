# Рекомендаційний движок MVP 0.7.0 (quality-aware)

Документ описує **демонстраційний** рекомендаційний модуль для підбору Identity під **build profile** (bleed, rupture, tremor тощо) на основі **замороженого** `identities_seed.csv` та звітів якості MVP 0.6.15–0.6.16.

---

## Призначення

Система відповідає на запитання: *«Які ідентичності найкраще підходять під bleed/rupture/… збірку?»* і *«Яку команду з 6 Sinners обрати?»*

Вона **не** вимагає ідеальних `passive_tags`: невідомі або неповні пасиви **знижують вагу**, а не виключають рядок.

---

## Чому quality-aware

1. **170 з 175** рядків мають `is_verified=False` — сліпий рейтинг за тегами завищить ризик.
2. **`quality_tier`** і **`audit_priority`** з `identity_dataset_final_report.csv` відображають агрегований ризик після аудиту.
3. **`passive_tags=UNKNOWN_FROM_SOURCE`** (43 ідентичності) — пасивний внесок у score множиться на **0.2**.
4. Наявність рядка в **`identity_passive_tag_proposals.csv`** (не застосований патч) — вага пасивів **≤ 0.5**.

Перевірені рядки (`is_verified=True`) отримують **verification_bonus +1.0** і зазвичай вищий `quality_tier`.

---

## Використані поля

### З `identities_seed.csv`

- `archetype`, `status_tags`, `passive_tags`, `ego_focus`
- `skill_1_effect_tags` … `skill_3_effect_tags`, `defense_skill_effect_tags`
- `skill_*_attack_type`, `skill_*_sin`
- `is_verified`, `source_url`

### З `identity_dataset_final_report.csv`

- `quality_tier`, `high_issues`, `medium_issues`, `low_issues`, `audit_priority`

### Профілі збірок

`src/recommender/build_profiles.py` — `core_tags`, `secondary_tags`, `passive_tags`, `unique_mechanics`, `useful_attack_types`, `useful_sins`.

**Важливо:** профіль **charge** не враховує Love/Hate / Hysteria / Magical Arcana як Charge.

---

## Формула скорингу (спрощено)

```
total_score =
    core_tag_matches      × 3.0
  + secondary_matches     × 1.5
  + sin_matches           × 1.0
  + attack_type_matches   × 1.0
  + passive_matches       × 2.0 × passive_quality_weight
  + unique_mechanic_matches × 2.5
  + archetype_match_bonus × 2.0   (якщо archetype == profile_id)
  + verification_bonus    × 1.0   (якщо is_verified)
  − quality_penalty               (з quality_tier та audit issues)
```

### Ваги `quality_tier`

| quality_tier | Множник якості |
|--------------|----------------|
| verified_clean | 1.00 |
| verified_needs_minor_cleanup | 0.95 |
| unverified_low_risk | 0.85 |
| unverified_medium_risk | 0.65 |
| unverified_high_risk | 0.45 |

Штраф зростає з `(1 − quality_weight)` та кількістю `high_issues` / `medium_issues`.

---

## E.G.O шар (MVP 0.7.2)

Опційна інтеграція з **`ego_seed_auto.csv`** (зараз **5** POC-рядків):

- `load_ego_dataset()` — verified `ego_seed.csv` має пріоритет над auto при дублікаті `ego_id_code`
- `estimate_team_sin_generation()` — проксі: лічильники гріхів із `skill_*_sin` команди
- `score_ego_for_profile()` — теги профілю + sin affinity + resource feasibility + штраф за UNKNOWN
- `recommend_team(..., include_ego=True)` додає `ego_recommendations`, `team_sin_generation`, `ego_resource_coverage`

**Не** зводиться Love/Hate до Charge. **Не** змінює `identities_seed.csv` / `ego_seed*.csv`.

Окремий CSV: **`data/interim/ego_recommendation_demo_results.csv`**.

---

## Комбінаторний оптимізатор (MVP 0.7.3)

Перехід від **ранжування окремих Identity** / жадібної команди до **евристичної оптимізації комбінацій** під профіль збірки.

**Позиціонування:** Limbus Company — контрольований бенчмарк для ширшого класу задач (комбінації елементів з нелінійною взаємодією, неповні дані, відсутність готового numeric ground truth): drug combinations, esports drafting, team assembly, molecular design, AutoML configs тощо.

**`src/recommender/combinatorial_optimizer.py`:**

1. Пул кандидатів — топ **`candidate_pool_size`** Identity за quality-aware score.
2. Пошук — **beam search** (за замовчуванням) або **greedy**; не exhaustive `C(175,6)`.
3. Обмеження — **≤1 Identity на Sinner** (за замовчуванням).
4. Командний score = сума індивідуальних score + **нелінійні бонуси**:
   - `core_tag_coverage_bonus`, `secondary_tag_coverage_bonus`
   - `unique_mechanic_bonus` (профільні механіки: nails, deathrite, concussion, …)
   - `sin_resource_coverage_bonus` (проксі `estimate_team_sin_generation`)
   - `ego_compatibility_bonus` (опційно, `--include-ego`)
   - `sinner_diversity_bonus`
   - штрафи: `quality_risk_penalty`, `passive_uncertainty_penalty`
5. Пояснення українською — `explanation_uk` для кожної команди.

**Демо:**

```bash
python scripts/demo_optimize_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_optimize_build.py --all-profiles --include-ego
```

CSV: **`build_optimization_demo_results.csv`**, **`build_optimization_team_details.csv`**.

**Не** змінює `identities_seed.csv` / `ego_seed*.csv`.

---

## Offline proxy evaluation (MVP 0.7.4)

**Немає labeled ground truth** для «найкращих команд». Оцінка — **proxy-метрики** для explainable recommender без цільових міток (не supervised accuracy).

**`src/recommender/evaluation.py`** — 11 метрик (0–1) + **`overall_proxy_score`** (0–100):

| Метрика | Зміст |
|---------|--------|
| `core_tag_coverage` | Частка core-тегів профілю в команді |
| `secondary_tag_coverage` | Другорядні теги |
| `unique_mechanic_coverage` | Унікальні механіки профілю |
| `sin_coverage` | `useful_sins` vs skill sin proxy |
| `ego_coverage` | Частка Sinners з E.G.O в POC |
| `team_diversity` | Унікальні Sinners / розмір команди |
| `average_identity_quality` | Середній `quality_tier` weight |
| `quality_risk_score` | ↑ = більше ризику (unverified high risk, audit) |
| `passive_uncertainty_score` | ↑ = гірша невизначеність пасивів |
| `explainability_score` | Наявність тегів, компонентів, `explanation_uk`, E.G.O summary |

```bash
python scripts/evaluate_recommendations.py
python scripts/evaluate_recommendations.py --regenerate
python scripts/evaluate_recommendations.py --profile bleed
```

CSV: **`recommendation_evaluation_summary.csv`**, **`recommendation_evaluation_profile_details.csv`**.

---

## Demo readiness package (MVP 0.7.5)

Підготовка до **живої демонстрації** та захисту курсової — без змін scoring logic і seed.

```bash
python scripts/run_full_demo.py
```

Послідовно: recommend (`--all-demos --include-ego`) → optimize (`--all-profiles --include-ego`) → evaluate.

**Артефакти:** `final_demo_summary.csv` (метрики + **`demo_status=passed`**), `final_demo_profile_results.csv` (7 профілів для слайдів). Останній прогон: best proxy **tremor 87.58**, weakest **sinking 69.76**.

Документація:

- `docs/demo_scenario.md` — сценарій українською
- `docs/demo_commands.md` — швидкий довідник команд
- `docs/demo_explanation_for_supervisor.md` — пояснення для керівника

---

## Запуск демо

З кореня репозиторію:

```bash
python scripts/demo_recommend_build.py --profile bleed --top-n 10
python scripts/demo_recommend_build.py --profile rupture --top-n 10
python scripts/demo_recommend_build.py --profile tremor --team-size 6
python scripts/demo_recommend_build.py --profile sinking --top-n 10 --allow-unverified
python scripts/demo_recommend_build.py --profile bleed --require-verified
python scripts/demo_recommend_build.py --all-demos
python scripts/demo_recommend_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_recommend_build.py --profile bleed --ego-only
python scripts/demo_recommend_build.py --all-demos --include-ego
```

Результати Identity: **`data/interim/recommendation_demo_results.csv`**.  
Результати E.G.O (MVP 0.7.2): **`data/interim/ego_recommendation_demo_results.csv`**.  
Результати оптимізатора (MVP 0.7.3): **`build_optimization_demo_results.csv`**, **`build_optimization_team_details.csv`**.

---

## Команда (`recommend_team`)

- До **6** ідентичностей (за замовчуванням).
- **Перевага одному `id_code` на Sinner** (уникнення дубліката персонажа).
- Підсумок: сумарний score, покриття core/secondary тегів, гріхів, типів атак, `quality_risk_summary`.

---

## Відомі обмеження

- Оптимізатор (0.7.3) — **евристика**, не гарант глобального оптимуму; немає розміченого ground truth для команд.
- E.G.O — **POC з 5 рядками** (`ego_seed_auto.csv`); більшість Sinners команди без відповідного E.G.O.
- `corrosion` / `passive` / `attack_type` у E.G.O часто **UNKNOWN_FROM_SOURCE** — знижений score і попередження.
- Генерація ресурсів гріха — **проксі** за skill slots, не симуляція бою.
- Verified шар **`ego_seed.csv`** порожній; auto **не** зливається в verified.
- Не замінює **pseudo-score** у `src/simulator.py` / legacy `src/recommender.py` — окремий контур MVP 0.7.0.
- Теги з auto-import можуть бути шумними; аудитні метрики лише **зменшують** score.
- Не враховує ворога / encounter — немає `enemy_matchup` (на відміну від старого feature engineering).
- API / frontend **не** підключені в цьому майлстоуні.

---

## Наступні кроки

1. Оновити **курсовий звіт** результатами MVP 0.7.3–0.7.5 (optimizer, evaluation, demo package).
2. Масовий імпорт E.G.O (`bulk-lite`) після стабілізації парсера.
3. Застосування **passive proposals** після ручного рев’ю (покращить passive_quality_weight).
4. Покращення passive parser (MVP 0.6.16+) для зменшення UNKNOWN.
5. За наявності розмічених збірок — **ML / learning-to-rank** поверх тих самих ознак.
6. Інтеграція quality-aware score у production API (окремий майлстоун).

---

## Файли

| Файл | Роль |
|------|------|
| `src/recommender/build_profiles.py` | Профілі збірок |
| `src/recommender/quality_aware_recommender.py` | Скоринг і рекомендації |
| `src/recommender/ego_recommender.py` | E.G.O scoring (MVP 0.7.2) |
| `src/recommender/combinatorial_optimizer.py` | Комбінаторна оптимізація команд (MVP 0.7.3) |
| `scripts/demo_recommend_build.py` | CLI + CSV демо Identity/E.G.O |
| `scripts/demo_optimize_build.py` | CLI оптимізатора (MVP 0.7.3) |
| `data/interim/recommendation_demo_results.csv` | Експорт демо-прогонів Identity |
| `data/interim/ego_recommendation_demo_results.csv` | Експорт демо E.G.O |
| `data/interim/build_optimization_demo_results.csv` | Підсумки оптимізованих команд |
| `data/interim/build_optimization_team_details.csv` | Деталі учасників команд |
| `src/recommender/evaluation.py` | Proxy evaluation (MVP 0.7.4) |
| `scripts/evaluate_recommendations.py` | CLI оцінки рекомендацій |
| `data/interim/recommendation_evaluation_summary.csv` | Підсумок по профілях |
| `data/interim/recommendation_evaluation_profile_details.csv` | Метрики по командах |
| `scripts/run_full_demo.py` | Повний демо-прогон (MVP 0.7.5) |
| `data/interim/final_demo_summary.csv` | Підсумок демо |
| `data/interim/final_demo_profile_results.csv` | Результати по профілях для презентації |
| `docs/demo_scenario.md` | Сценарій демонстрації |

`identities_seed.csv` та **`ego_seed*.csv` не змінюються** скриптами MVP 0.7.x.
