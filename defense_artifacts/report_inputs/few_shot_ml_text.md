# Few-shot ML text

Основний ML-контур на human labels.

# Few-shot ML results

Target: **human_score** / expert_rating_1_5 — not heuristic_proxy_score.

- Labeled teams: **52**
- Few-shot note: seed=10, holdout=5, KNN MAE=0.6667
- Spearman(pred, human_score): **0.8553**

**Warning:** R² is unstable on small few-shot datasets.

| Model | MAE | RMSE | R2 | Notes |
| --- | --- | --- | --- | --- |
| DummyRegressor | 1.1866 | 1.4129 | -0.2658 | KFold=5 |
| KNeighborsRegressor_k3 | 1.0782 | 1.2903 | -0.1337 | KFold=5 |
| Ridge | 1.0368 | 1.1826 | 0.0768 | KFold=5 |
| RandomForestRegressor | 1.0403 | 1.1832 | 0.0761 | KFold=5 |
| Few-shot KNN (seed=10) | 0.6667 | - | - | seed=10, holdout=5, KNN MAE=0.6667 |
