# Active learning results

Query-by-committee: two RandomForestRegressor models; uncertainty = |pred1 - pred2|.

Human-in-the-loop experiment — not production-ready ML.

У поточній симуляції active learning використано query-by-committee на двох RandomForestRegressor. Отримана крива **не демонструє стабільної переваги QBC** над випадковим добором: на окремих ітераціях random sampling має менший MAE. Результат слід трактувати обережно — це POC human-in-the-loop pipeline, а не доказ переваги QBC.

QBC не має стабільної переваги в усіх ітераціях. Це очікувано для малого набору міток і нестабільного holdout. AL-симуляція використовується як POC процесу, а не як доказ переваги QBC.

| iteration | train_size | MAE QBC | MAE random | Кращий підхід на ітерації |
| --- | --- | --- | --- | --- |
| 1 | 10 | 0.9711 | 1.2319 | QBC |
| 2 | 15 | 0.9652 | 0.7246 | Random sampling |
| 3 | 20 | 1.0539 | 0.8886 | Random sampling |
| 4 | 25 | 1.0238 | 0.8901 | Random sampling |
| 5 | 30 | 0.9584 | 0.9845 | QBC |
