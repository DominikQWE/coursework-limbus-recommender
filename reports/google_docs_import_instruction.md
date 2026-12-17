# Інструкція: імпорт звіту в Google Docs (без Microsoft Word)

## Кроки

1. Відкрити у браузері файл `reports/coursework_limbus_report_google_docs_ready.html`.
2. Виділити весь вміст сторінки: `Ctrl+A`.
3. Скопіювати: `Ctrl+C`.
4. Відкрити Google Docs (новий документ) і вставити: `Ctrl+V`.
5. Перевірити, чи підтягнулися таблиці й рисунки.
6. Якщо рисунки не підтягнулися — вставити їх вручну з `defense_artifacts/figures/`:
   - `identity_verification_distribution.png`
   - `audit_issues_summary.png`
   - `build_profile_proxy_scores.png`
   - `proxy_ml_model_comparison.png`
7. У Google Docs виставити:
   - шрифт Times New Roman, 14 pt;
   - міжрядковий інтервал 1.5;
   - поля: 2.5 см зліва, 1.5 см справа, 2 см зверху/знизу;
   - нумерацію сторінок;
   - оновити зміст (Insert -> Table of contents).

## Альтернатива

- Markdown-джерело: `reports/coursework_limbus_report_google_docs_ready.md`
- DOCX (якщо є Word/LibreOffice): `reports/coursework_limbus_report_google_docs_ready.docx`

Повторна генерація:

```bash
python scripts/export_report_for_google_docs.py
```

## Позиціонування на захисті

- data-centric ML MVP
- rule-based baseline
- proxy-score (не ground truth)
- ML approximation (додатковий експеримент)
- foundation for Learning-to-Rank

Не стверджувати: «supervised-модель на реальних оцінках білдів» або «гарантовано оптимальна команда».
