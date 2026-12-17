# Final model comparison

Порівняння rule-based baseline, few-shot ML на human labels та active learning.

# Final model comparison

| Модель / підхід | MAE | Spearman ρ (tier / external weak proxy) | Тип ground truth / target | Коментар |
| --- | --- | --- | --- | --- |
| Random baseline | not available | not available | n/a | DummyRegressor reference |
| Proxy-score (rule-based heuristic baseline) | not available | -0.0900 | internal proxy / profile baseline | Weights not trained; not ML target |
| Few-shot KNN (seed=10) | 0.6667 | not available | human_score | Few-shot starting point |
| Ridge / RandomForest on human labels | 1.0368 | not available | human_score | Main few-shot regressors |
| Active Learning iteration 3 | 1.0539 | not available | human_score (simulated) | QBC не стабільно кращий за random sampling; результат використовується як POC AL loop. |
| Active Learning final | 0.9584 | not available | human_score (simulated) | На фінальній ітерації QBC має трохи нижчий MAE, але на ітераціях 2–4 random sampling був кращим; стабільну перевагу QBC не доведено. |


Не інтерпретувати proxy ML R²≈0.99 як якість рекомендацій.
