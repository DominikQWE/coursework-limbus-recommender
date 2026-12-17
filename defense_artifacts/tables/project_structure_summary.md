# Project structure summary

| Layer | Scope |
| --- | --- |
| data layer | data/raw + data/interim (seed, metrics, demo/eval outputs). |
| data acquisition layer | scripts/import_* (wiki.gg/fallback, discovery, diagnostics). |
| data quality layer | audit/finalize/review queue scripts + taxonomy + passive proposals. |
| recommender layer | src/recommender/: quality-aware scorer + E.G.O + optimizer. |
| evaluation layer | src/recommender/evaluation.py + recommendation_evaluation_*.csv. |
| demo/deployment layer | run_demo.py, scripts/run_full_demo.py, api/main.py. |
| documentation layer | docs/*.md + reports/*.docx/*.pdf. |

## Legacy vs main pipeline

- **legacy demo:** `run_demo.py` + `api/main.py` + `data/raw/identities_sample.csv`
- **main coursework pipeline:** `scripts/run_full_demo.py` + `src/recommender/` + `data/interim/identities_seed.csv`
