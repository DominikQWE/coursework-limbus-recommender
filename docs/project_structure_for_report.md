# Структура проєкту для вставки у звіт

Документ описує структуру проєкту у формі, придатній для пояснювальної записки без зайвих деталей backup/tools.

## 1) Data layer

- `data/raw/identities_sample.csv` — legacy demo dataset (30 Identity).
- `data/interim/identities_seed.csv` — основний frozen seed (175 Identity).
- `data/interim/ego_seed_auto.csv` — E.G.O POC (5 рядків).
- `data/interim/*_summary.csv`, `*_demo_results.csv` — результати демо та оцінювання.

## 2) Data acquisition layer

- `scripts/import_identities_from_web.py` — автоімпорт Identity.
- `scripts/import_ego_from_web.py` — автоімпорт E.G.O POC.
- `scripts/import_tag_taxonomy_from_web.py` — таксономія тегів.

## 3) Data quality layer

- `scripts/audit_identity_effects.py` — аудит тегів і ефектів.
- `scripts/audit_identity_passives.py` — аудит пасивів.
- `scripts/finalize_identity_dataset_report.py` — quality tiers та фінальні quality-звіти.
- `scripts/build_identity_review_queue.py` — high-priority review queue.

## 4) Recommender layer

- `src/recommender/quality_aware_recommender.py` — quality-aware ранжування Identity.
- `src/recommender/ego_recommender.py` — E.G.O сумісність та sin proxy.
- `src/recommender/combinatorial_optimizer.py` — beam/greedy підбір команди.

## 5) Evaluation layer

- `src/recommender/evaluation.py` — offline proxy metrics.
- `scripts/evaluate_recommendations.py` — генерація evaluation summary/details CSV.

## 6) Deployment / demo layer

- `scripts/run_full_demo.py` — основний coursework pipeline (recommend + optimize + evaluate).
- `scripts/run_demo_summary.py` — короткий status summary для захисту.
- `scripts/check_project_consistency.py` — перевірка ключових артефактів.
- `run_demo.py` + `api/main.py` — legacy demo контур.

## 7) Documentation layer

- `docs/coursework_full_draft.md` — повна чернетка звіту.
- `docs/recommender_mvp_0_7.md` — технічна документація recommender.
- `docs/demo_scenario.md`, `docs/demo_commands.md` — сценарій демонстрації.
- `reports/coursework_limbus_report_ready_draft.docx` / `.pdf` — поточна версія звіту.

## Legacy vs main pipeline

- **Legacy demo:** `run_demo.py` + `api/main.py` + `data/raw/identities_sample.csv`.
- **Main coursework pipeline:** `scripts/run_full_demo.py` + `src/recommender/` + `data/interim/identities_seed.csv`.

## ASCII-схема

```text
Wiki/wiki.gg
  -> auto import
  -> manual review/audit
  -> identities_seed.csv
  -> quality-aware recommender
  -> combinatorial optimizer
  -> offline proxy evaluation
  -> final demo summary
```
