# Слайди презентації (оновлення Active Learning)

*Якщо у вас є `limbus_coursework_defense_presentation_v5_designer.pptx` поза репозиторієм — скопіюйте текст нижче вручну. У репозиторії `.pptx` не зберігається.*

---

## Слайд: Active learning — POC циклу розмітки

**Заголовок:** Active learning: POC циклу розмітки

**Текст:**

- QBC використано як query strategy (два RandomForest, disagreement).
- На малому наборі (52 мітки) **QBC не був стабільно кращим** за random sampling (кращий на іт. 1, 5; гірший на іт. 2–4).
- Головний результат — реалізовано цикл: train → uncertainty → next batch → retrain.
- Для доведення переваги потрібні більший labeled set і повторні експерименти.

**Не писати на слайді:**

- «QBC краще за random sampling»
- «active learning покращив модель»
- «AL довів перевагу QBC»

---

## Слайд: Ключові результати (фрагмент)

**Було (некоректно):** Active learning: MAE ≈ 0.96

**Стало:** Active learning final: MAE QBC ≈ 0.96, але **перевага QBC не є стабільно доведеною** (змішані результати по ітераціях).

---

## Таблиця для слайду (скорочено)

| Іт. | MAE QBC | MAE random | Кращий |
| --- | --- | --- | --- |
| 1 | 0.97 | 1.23 | QBC |
| 2–4 | … | … | Random |
| 5 | 0.96 | 0.98 | QBC |
