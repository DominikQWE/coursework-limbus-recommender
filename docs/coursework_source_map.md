# Карта джерел для пояснювальної записки

Легенда колонки «Редагування»: **готово** — чернетка покриває розділ; **частково** — потрібні ілюстрації/оформлення; **людина** — титул, завдання, анотація, підписи.

| Розділ | Файли проєкту | CSV / метрики | Рис./табл. | Редагування |
|--------|---------------|---------------|-----------|-------------|
| Анотація | `coursework_report_materials.md`, `coursework_dataset_metrics.csv` | усі ключові metric | — | людина |
| Вступ | `README.md`, `CHANGELOG.md`, `project_status.md` | `coursework_dataset_metrics.csv` | — | готово |
| 1.1 Бізнес-вимоги | `coursework_report_materials.md`, `identity_dataset_final_status.md` | identity_rows, verified | Табл. 1.1 | готово |
| 1.1.2 ML-задача | `recommender_mvp_0_7.md`, `coursework_full_draft.md` | current_recommender_status | — | готово |
| 1.2 Збір даних | `data_pipeline.md`, `import_identities_from_web.py` | identity_auto_rows, manual_only | Рис. 2.1 | частково |
| 1.3 Здійсненність | `identity_dataset_unresolved_issues.csv` | audit_total, passive_unknown | — | готово |
| 1.4 Vision / компоненти | `coursework_figures_plan.md`, `data_pipeline.md` | — | Рис. 1.1, 1.2 | частково |
| 1.4.3 ML-пайплайн | `data_pipeline.md`, `finalize_identity_dataset_report.py` | — | Рис. 1.2 | частково |
| 1.4.7 Обмеження | `identity_dataset_unresolved_issues.csv` | ego_seed_rows=0 | Табл. 1.2 | готово |
| 1.5 Вимоги користувача | `coursework_report_materials.md` | — | — | готово |
| 2.1 Джерела | `identity_import_sources.csv`, `data_pipeline.md` | wiki.gg URLs | — | готово |
| 2.2 Структура seed | `identities_seed_template.csv` | identity_columns=62 | Табл. 2.1, Рис. 2.1 | частково |
| 2.3 Імпорт | `import_identities_from_web.py` | identity_auto_rows=175 | — | готово |
| 2.4 Нормалізація | `data_pipeline.md`, `compare_identity_seed_rows.py` | duplicate_id_code=0 | — | готово |
| 2.5 Таксономія | `effect_tag_taxonomy.csv`, `import_tag_taxonomy_from_web.py` | 67+54 rows | Рис. 2.3, Табл. 2.2 | частково |
| 2.6 Аудит | `audit_identity_effects.py`, `identity_effects_audit_*.csv` | 1312/43/190/1079 | Рис. 2.2, Табл. 2.3 | готово |
| 2.7 Пасиви | `extract_identity_passives_from_sources.py`, `audit_identity_passives.py` | 170 extracted, 172 proposals | Табл. 2.4 | готово |
| 2.8 Ознаки для recommender | `quality_aware_recommender.py` | — | — | готово |
| 3.1 Метрики моделі | `recommender_mvp_0_7.md` | — | — | готово |
| 3.2 Алгоритм | `quality_aware_recommender.py` | hybrid, not NN | Рис. 3.1 | готово |
| 3.3 Доменні знання | `build_profiles.py` | 7 profiles | Табл. 3.1 | готово |
| 3.4–3.9 Scoring/E.G.O/optimizer | `quality_aware_recommender.py`, `ego_recommender.py`, `combinatorial_optimizer.py` | beam search | Рис. 3.2, 3.3, Табл. 3.2 | готово |
| 4.1–4.6 Proxy evaluation | `evaluation.py`, `recommendation_evaluation_summary.csv` | tremor 87.58 … sinking 69.76 | Рис. 4.1, Табл. 4.2 | готово |
| 5.x Розгортання / demo | `run_full_demo.py`, `final_demo_*.csv` | demo_status=passed | Рис. 5.1, Табл. 5.1 | готово |
| 6.x Моніторинг | `finalize_identity_dataset_report.py`, `build_identity_review_queue.py` | high_review_queue=43 | Рис. 6.1 | готово |
| Висновки | усі MVP docs | — | — | готово |
| Додатки | CSV exports, template, фрагменти коду | metrics CSV | Табл. А.1 | людина |

## Ключові CSV для таблиць у Word

| Таблиця в звіті | Файл |
|-----------------|------|
| Метрики датасету | `data/interim/coursework_dataset_metrics.csv` |
| quality_tier | `identity_dataset_quality_summary.csv` → quality_tier_counts |
| Аудит severity | `coursework_dataset_metrics.csv` |
| Passive audit | `identity_passives_audit_summary.csv` |
| Демо рекомендацій | `recommendation_demo_results.csv` |
| Оптимізація команд | `build_optimization_demo_results.csv`, `build_optimization_team_details.csv` |
| Proxy evaluation | `recommendation_evaluation_summary.csv`, `recommendation_evaluation_profile_details.csv` |
| Фінальний демо-підсумок | `final_demo_summary.csv`, `final_demo_profile_results.csv` |
| Сценарій демо | `docs/demo_scenario.md`, `docs/demo_commands.md` |
| Обмеження | `identity_dataset_unresolved_issues.csv` |

## Рисунки для draw.io

Див. `docs/coursework_figures_plan.md` — експорт PNG для вставки в Word.
