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

## Запуск демо

З кореня репозиторію:

```bash
python scripts/demo_recommend_build.py --profile bleed --top-n 10
python scripts/demo_recommend_build.py --profile rupture --top-n 10
python scripts/demo_recommend_build.py --profile tremor --team-size 6
python scripts/demo_recommend_build.py --profile sinking --top-n 10 --allow-unverified
python scripts/demo_recommend_build.py --profile bleed --require-verified
python scripts/demo_recommend_build.py --all-demos
```

Результати зберігаються в **`data/interim/recommendation_demo_results.csv`**.

---

## Команда (`recommend_team`)

- До **6** ідентичностей (за замовчуванням).
- **Перевага одному `id_code` на Sinner** (уникнення дубліката персонажа).
- Підсумок: сумарний score, покриття core/secondary тегів, гріхів, типів атак, `quality_risk_summary`.

---

## Відомі обмеження

- Не використовує шар **E.G.O** (`ego_seed.csv` порожній).
- Не замінює **pseudo-score** у `src/simulator.py` / legacy `src/recommender.py` — окремий контур MVP 0.7.0.
- Теги з auto-import можуть бути шумними; аудитні метрики лише **зменшують** score.
- Не враховує ворога / encounter — немає `enemy_matchup` (на відміну від старого feature engineering).
- API / frontend **не** підключені в цьому майлстоуні.

---

## Наступні кроки

1. Заповнення **E.G.O seed** і sin/resource synergy у team score.
2. Застосування **passive proposals** після ручного рев’ю (покращить passive_quality_weight).
3. Покращення passive parser (MVP 0.6.16+) для зменшення UNKNOWN.
4. За наявності розмічених збірок — **ML / learning-to-rank** поверх тих самих ознак.
5. Інтеграція quality-aware score у production API (окремий майлстоун).

---

## Файли

| Файл | Роль |
|------|------|
| `src/recommender/build_profiles.py` | Профілі збірок |
| `src/recommender/quality_aware_recommender.py` | Скоринг і рекомендації |
| `scripts/demo_recommend_build.py` | CLI + CSV демо |
| `data/interim/recommendation_demo_results.csv` | Експорт демо-прогонів |

`identities_seed.csv` **не змінюється** скриптами MVP 0.7.0.
