# Active learning plan

Labeled teams: **0** (< 30 required for full simulation).

Human-in-the-loop few-shot experiment:
1. Label seed teams (expert_rating_1_5).
2. Train query-by-committee (two RandomForest models).
3. Query top-uncertainty unlabeled teams.
4. Re-train and repeat.

This is not production-ready ML — it reduces manual labeling effort.
