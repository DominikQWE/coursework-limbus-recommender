# Final completion issues log

## Resolved during final pipeline

1. **Few-shot feature mismatch** — one-hot columns differed between seed/holdout; fixed via `align_features()`.
2. **Active learning predict_committee** — fitted on pool X with train y; fixed to `fit(X_train, y_train); predict(X_pred)`.
3. **pandas to_markdown** — missing `tabulate`; replaced with manual markdown table.
4. **LimbusDeck overwrote manual teams** — guard + sync from `human_annotated_teams.csv` at end of import; re-run `import_manual_source_based_queue.py` after LimbusDeck if needed.

## Operational notes

- `import_limbusdeck_sources.py` takes ~5–6 minutes (rate-limited HTTP).
- Always run `import_manual_source_based_queue.py` before reporting team counts.
- `identities_seed.csv` — do not modify.

## No blocking errors at last run

Pipeline exit code 0; DOCX/HTML export succeeded.

## Methodology fix (AL interpretation, 2026-05-28)

- QBC vs random sampling: mixed results on 52 labels — do not claim QBC superiority.
- Report, tables, figure caption, and `active_learning_interpretation_fix.md` updated accordingly.
