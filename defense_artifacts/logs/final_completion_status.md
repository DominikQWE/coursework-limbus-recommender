# Final completion status (2026-05-28)

## Key files found

| File | Status |
| --- | --- |
| `data/interim/identities_seed.csv` | OK (not modified in this pipeline) |
| `data/interim/source_based_recommended_teams.csv` | OK — 52 manual teams |
| `data/interim/human_annotated_teams.csv` | OK — 52 labeled |
| `data/interim/source_based_team_sources.csv` | OK |
| `data/interim/source_based_identity_external_reference.csv` | OK |
| `data/interim/source_based_ego_external_reference.csv` | OK |
| `docs/coursework_report_final_draft.md` | OK — updated |
| `docs/external_data_sources.md` | OK |
| `reports/limbus_source_based_labeling_queue_52_named_no_links.xlsx` | OK |
| `reports/coursework_limbus_final_report_updated.docx` | OK — generated |
| `reports/coursework_limbus_final_report_google_docs_ready.html` | OK |
| `data/external/limbusdeck/` | OK |
| `defense_artifacts/` | OK — tables, figures, report_inputs |

## Supervisor / prior report artifacts

| File | Status |
| --- | --- |
| `reports/coursework_limbus_report_cited_corrected.docx` | present (prior version) |
| `reports/coursework_limbus_report_supervisor_proxy_fix.docx` | present (prior version) |
| `reports/coursework_limbus_report_ready_with_artifacts.docx` | present (prior version) |

## Scripts created/updated

- `scripts/import_manual_source_based_queue.py`
- `scripts/import_limbusdeck_sources.py` (manual queue preserved)
- `scripts/build_external_tier_validation_dataset.py`
- `scripts/train_few_shot_team_ranker.py`
- `scripts/run_active_learning_simulation.py`
- `scripts/build_final_model_comparison.py`
- `scripts/export_final_report_for_google_docs.py`

## identities_seed.csv

**Unchanged** by automated pipeline (verified: no intentional edits).

## Warnings

- Run `import_manual_source_based_queue.py` **after** `import_limbusdeck_sources.py` if LimbusDeck overwrote `source_based_recommended_teams.csv` (guard + end-of-script sync added).
- `identities_seed.csv` must not be edited for coursework freeze policy.
