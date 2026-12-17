# Ручна розмітка — що зробити зараз

## 1. Імпорт LimbusDeck (якщо ще не запускали)

```bash
python scripts/import_limbusdeck_sources.py
```

## 2. Відкрити таблицю для розмітки (без URL)

**`data/interim/source_based_recommended_teams.csv`**

Протокол: `defense_artifacts/tables/expert_labeling_protocol.md`  
Зовнішні джерела: `docs/external_data_sources.md`

## 3. Заповнити `expert_rating_1_5` (рекомендовано ≥30 команд)

- 1 = погана, 5 = дуже добра для колонки `profile`
- Не копіювати `aggregated_external_tier_score` сліпо — це weak prior з fan-site
- Опційно: `expert_is_relevant`, `expert_comment`, `keep_for_ml` (`no` щоб виключити рядок)

## 4. Source URLs (окремо)

`data/interim/source_based_team_sources.csv` — lineage для звіту, не для щоденної розмітки.

## 5. Після розмітки

```bash
python scripts/train_expert_labeled_ranker.py
```

Мінімум **20** рядків з `expert_rating_1_5` для ML-експерименту.

## 6. Позиція на захисті

- LimbusDeck = fan-resource weak supervision, **не** official ground truth
- `proxy-score` = rule-based baseline
- ML target = `expert_rating_1_5` (пріоритет), не heuristic proxy

## Legacy

Стара випадкова черга: `expert_team_labeling_queue.csv` (залишена для порівняння).
