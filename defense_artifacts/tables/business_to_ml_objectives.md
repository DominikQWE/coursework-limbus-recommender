# Business to ML objectives

| Business objective | ML objective | Artifact in project |
| --- | --- | --- |
| Скоротити час ручного підбору команди | Ранжування top-N кандидатних команд | scripts/run_full_demo.py / src/recommender/ |
| Пояснити рекомендацію | Score breakdown / explanation | recommendation outputs (demo/evaluation CSV) |
| Працювати без ground truth | Proxy-score / pseudo-labeling | simulator/scoring/evaluation |
| Підготувати основу для ML | Learning-to-Rank plan | docs / feature engineering |
