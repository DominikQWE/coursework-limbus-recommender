# Deployment commands

| Command | Purpose |
| --- | --- |
| python run_demo.py | Legacy demo (sample dataset, pseudo-score). |
| python scripts/run_demo_summary.py | Короткий підсумок legacy/main статусу для захисту. |
| python scripts/check_project_consistency.py | Перевірка структури та ключових артефактів. |
| python scripts/run_full_demo.py | Main coursework pipeline (recommend + optimize + evaluate). |
| uvicorn api.main:app --reload | Запуск legacy demo API. |
