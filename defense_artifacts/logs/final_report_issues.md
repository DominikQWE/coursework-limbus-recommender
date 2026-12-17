# Final report pipeline — issues log

## Resolved during run

- `build_final_model_comparison.py`: syntax error in `parse_table_metric` — fixed.
- `export_final_report_for_google_docs.py`: `re.sub` escape on Windows paths in embedded tables — fixed with lambda replacer.
- `parse_spearman`: corrected to extract ρ, not p-value.

## Warnings (expected until manual labeling)

- **Human labels:** 0 / 21 teams — few-shot ML and AL simulation skipped metrics.
- **Action:** fill `expert_rating_1_5` in `source_based_recommended_teams.csv` or `human_annotated_teams.csv`, then re-run train/active-learning scripts.

## Metrics obtained

- External tier validation: **198** items; team Spearman **ρ ≈ -0.32**, **p ≈ 0.15**, **n = 21** (weak agreement; not proof of quality).
- Demo: **passed**, best proxy tremor **87.58**.

## Commands OK

- `check_project_consistency.py` — all required paths found.
- `run_demo_summary.py` — passed.
