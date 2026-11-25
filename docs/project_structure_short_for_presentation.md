# Коротка структура проєкту (для презентації)

- Проєкт — **data-centric ML MVP**, а не повноцінна supervised-модель з реальним ground truth.
- Основні дані: `data/interim/identities_seed.csv` (175 Identity), quality audit, E.G.O POC (5 рядків).
- Базова модель: **rule-based quality-aware recommender** (`src/recommender/quality_aware_recommender.py`).
- Команда: **heuristic combinatorial optimizer** (`src/recommender/combinatorial_optimizer.py`, beam/greedy).
- Оцінювання: **offline proxy-score** (`src/recommender/evaluation.py`) без external labels.
- Демо-пайплайн: `python scripts/run_full_demo.py` → recommend + optimize + evaluate.
- Результат: основа для наступного етапу — **Learning-to-Rank** після збору user feedback.

```text
data -> quality audit -> rule-based recommender
     -> combinatorial optimizer -> proxy evaluation
     -> demo summary (defense-ready)
```
