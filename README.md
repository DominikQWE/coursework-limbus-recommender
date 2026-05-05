# coursework_limbus_recommender (MVP)

Це курсова робота на тему:
**«Гібридна рекомендаційна система для оптимізації конфігурацій у просторі дискретних синергій на основі методів машинного навчання».**

## Ідея проєкту

Мета проєкту — побудувати систему, яка рекомендує найкращі конфігурації команди у великому дискретному просторі, де важливі синергії між елементами.

Limbus Company використано **лише як демонстраційну предметну область**, тому що вона добре ілюструє:
- великий простір комбінацій;
- наявність взаємодій (синергій) між елементами;
- відсутність простої готової числової оцінки якості конфігурації.

## Що таке pseudo-score

На етапі MVP немає реального повного датасету та навченої LTR-моделі, тому використовується `pseudo-score`:
- ручна композиція кількох субметрик (`syn`, `aff`, `clh`, `sta`, `spd`);
- кожна субметрика нормалізована в діапазоні `0..1`;
- фінальний бал:

`final_score = 0.35*syn + 0.25*aff + 0.20*clh + 0.12*sta + 0.08*spd`

Це дає просту, пояснювану базову евристику для ранжування команд у MVP.

## Встановлення залежностей

```bash
pip install -r requirements.txt
```

## Як запустити рекомендації з Python

```python
from src.data_loader import load_identities
from src.recommender import recommend_top_teams

df = load_identities("data/raw/identities_sample.csv")
top = recommend_top_teams(df, n_teams=1000, top_k=5, random_state=42)
print(top)
```

## Як запустити API

```bash
uvicorn api.main:app --reload
```

Приклади URL:
- http://127.0.0.1:8000/
- http://127.0.0.1:8000/recommend?top_k=5

## Що вже реалізовано

- Ручний демонстраційний CSV-датасет (`data/raw/identities_sample.csv`, ~30 записів).
- Валідація та завантаження даних (`src/data_loader.py`).
- Генерація ознак команди з 5 ID (`src/feature_engineering.py`).
- Pseudo-score симулятор ранжування (`src/simulator.py`).
- Генерація випадкових кандидатних команд і top-N рекомендацій (`src/recommender.py`).
- Базові метрики оцінки (`src/evaluation.py`).
- Просте FastAPI API для отримання рекомендацій (`api/main.py`).

## Наступний етап

- real data scraping
- content-based model
- LightGBM LambdaRank
- SHAP explanations

## Пояснення для викладачки

«На цьому етапі реалізовано MVP: ручний демонстраційний датасет, генерацію команд, ознаки команди, pseudo-score та топ-N рекомендацій. Наступний крок — заміна sample dataset на реальні дані та навчання LTR-моделі».
