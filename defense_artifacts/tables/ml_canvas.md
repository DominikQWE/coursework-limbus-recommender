# ML canvas

| Section | Description |
| --- | --- |
| Predictive task | Оцінити релевантність комбінації Identity (та E.G.O) під build profile. |
| Decision | Яку команду показати у top-N для вибраного профілю. |
| Value proposition | Швидший і пояснюваний підбір команди за неповних даних. |
| Data sources | identities_seed.csv, audit reports, E.G.O POC, demo/evaluation outputs. |
| Features | Теги, sins, attack types, quality tiers, team-level coverage/diversity. |
| Model | Rule-based baseline + heuristic combinatorial optimizer (beam/greedy). |
| Metrics | Proxy metrics: coverage, risk, explainability, overall_proxy_score. |
| Deployment | CLI: run_demo.py (legacy), scripts/run_full_demo.py (main pipeline), FastAPI demo. |
| Monitoring | Seed integrity, audit issues, score drift, schema drift, re-ranking triggers. |
