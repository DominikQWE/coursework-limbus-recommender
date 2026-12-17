# Manual TODO after Cursor

## 1) Що вставити вручну у `reports/coursework_limbus_report_ready_draft.docx`

Вставити або оновити у Word-звіті такі блоки:

1. **Project structure**:
   - `docs/project_structure_for_report.md`
2. **Коротка структура для слайдів**:
   - `docs/project_structure_short_for_presentation.md`
3. **Оновлений markdown-чернетковий текст**:
   - `docs/coursework_report_final_draft.md` (як база для ручного редагування розділів)
4. **Таблиці з defense_artifacts**:
   - `defense_artifacts/tables/dataset_quality_summary.md`
   - `defense_artifacts/tables/evaluation_summary.md`
   - `defense_artifacts/tables/business_to_ml_objectives.md`
   - `defense_artifacts/tables/ml_canvas.md`
   - `defense_artifacts/tables/deployment_commands.md`
   - `defense_artifacts/tables/monitoring_plan.md`
   - `defense_artifacts/tables/project_structure_summary.md`
   - (опційно) `defense_artifacts/tables/proxy_ml_experiment_results.md`

## 2) Які PNG-графіки вставити

- `defense_artifacts/figures/identity_verification_distribution.png`
- `defense_artifacts/figures/build_profile_proxy_scores.png`
- `defense_artifacts/figures/audit_issues_summary.png`
- (опційно) `defense_artifacts/figures/proxy_ml_model_comparison.png`

## 3) Які markdown-таблиці перенести у звіт

Обов’язково:

- `dataset_quality_summary.md`
- `evaluation_summary.md`
- `business_to_ml_objectives.md`
- `ml_canvas.md`
- `deployment_commands.md`
- `monitoring_plan.md`
- `project_structure_summary.md`

## 4) Що перевірити на титулці

- Назва ЗВО, кафедра, спеціальність, тема, ПІБ студента.
- ПІБ та посада керівника.
- Місто і рік.
- Підписні поля (якщо вимагає кафедра).
- Коректне форматування (TNR 14, поля 25/15/20/20, інтервал 1.5).

## 5) Які команди показувати на захисті

```bash
python scripts/check_project_consistency.py
python scripts/run_demo_summary.py
python scripts/run_full_demo.py
python run_demo.py
uvicorn api.main:app --reload
```

Короткий основний сценарій:

1. `check_project_consistency.py`
2. `run_full_demo.py`
3. показ `final_demo_summary.csv` + `recommendation_evaluation_summary.csv`

## 6) Що не казати на захисті

- Не казати: **«модель навчена на реальних оцінках білдів»**.
- Не казати: **«система знаходить гарантовано оптимальну команду»**.

Натомість коректно казати:

- **proxy-score**
- **rule-based baseline**
- **data-centric ML MVP**
- **heuristic combinatorial optimizer**
- **foundation for Learning-to-Rank**
- **offline proxy evaluation without labeled ground truth**
