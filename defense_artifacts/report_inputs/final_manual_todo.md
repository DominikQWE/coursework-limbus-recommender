# Final manual checklist (defense)

## 1. Source-based teams

- **52** команд у `source_based_recommended_teams.csv` / Excel queue `limbus_source_based_labeling_queue_52_named_no_links.xlsx`
- LimbusDeck raw comps: **21** (weak supervision only, `data/external/limbusdeck/`)

## 2. Human labels

- **52 / 52** з `expert_rating_1_5` (human_score)
- Few-shot ML **виконано** (≥20 labels)

## 3. Few-shot ML metrics (target = human_score)

| Model | CV MAE (KFold=5) |
| --- | --- |
| DummyRegressor | 1.19 |
| KNeighbors (k=3) | 1.08 |
| Ridge | 1.04 |
| RandomForest | 1.04 |
| Few-shot KNN seed=10 | **0.67** (holdout=5) |

R² на 52 samples — нестабільний; не використовувати на захисті як головний аргумент.

## 4. External weak validation

- ρ(heuristic_proxy, human_score) ≈ **−0.09** (n=52) — слабий зв’язок
- ρ(heuristic, LimbusDeck tier) ≈ **−0.32** (n=21 comps with tier) — не official GT

## 5. Active learning

- Симуляція: **5** ітерацій; QBC кращий на іт. **1, 5**; random sampling — на іт. **2–4**
- Final holdout MAE (QBC) ≈ **0.96** — **не** означає стабільну перевагу QBC
- Рисунок: `active_learning_curve.png` — демонстрація AL-процесу, не доказ переваги QBC
- Методологічна правка: `active_learning_interpretation_fix.md`

## 6. Tables / figures for report

- `manual_source_queue_summary.md`
- `few_shot_ml_results.md`, `few_shot_model_comparison.png`
- `external_tier_validation_summary.md`, `external_tier_validation_scatter.png`
- `active_learning_results.md`, `active_learning_curve.png`
- `final_model_comparison.md`

## 7. File to open for final review

**Primary:** `reports/coursework_limbus_final_report_updated.docx`  
**Google Docs import:** `reports/coursework_limbus_final_report_google_docs_ready.html`  
**Source:** `docs/coursework_report_final_draft.md`

---

## Казати на захисті

- proxy-score / final_score = **rule-based heuristic baseline**; ваги **не навчені**
- LimbusDeck = **fan-resource weak supervision**, не official ground truth
- ML target = **expert_rating_1_5 / human_score**
- few-shot на **ручній розмітці**; AL = **human-in-the-loop POC**, не доведена перевага QBC
- R²≈0.99 на proxy — лише **sanity-check власної евристики**

## Не казати

- final_score — це ML
- R²≈0.99 доводить якість рекомендацій
- LimbusDeck — official ground truth
- система гарантує оптимальну команду
