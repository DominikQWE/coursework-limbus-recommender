# Швидкий довідник команд демо (MVP 0.7.5)

Усі команди — з **кореня репозиторію**.

---

## Setup / перевірка

```bash
python --version
python -c "import pandas; print('pandas OK')"
```

Перевірка seed (опційно, PowerShell):

```powershell
Get-FileHash data\interim\identities_seed.csv -Algorithm SHA256
Get-FileHash data\interim\ego_seed_auto.csv -Algorithm SHA256
```

Очікувано: 175 рядків Identity, 5 рядків `ego_seed_auto.csv` (без зміни після демо).

---

## Повний демо-прогон (рекомендовано перед захистом)

```bash
python scripts/run_full_demo.py
```

---

## Recommender (MVP 0.7.0 / 0.7.2)

```bash
python scripts/demo_recommend_build.py --profile bleed --top-n 10
python scripts/demo_recommend_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_recommend_build.py --profile bleed --ego-only
python scripts/demo_recommend_build.py --all-demos --include-ego
```

| Прапорець | Опис |
|-----------|------|
| `--profile` | bleed, rupture, tremor, sinking, burn, poise, charge |
| `--top-n` | Кількість Identity у списку |
| `--team-size 6` | Команда з 6 учасників |
| `--include-ego` | Додати E.G.O рекомендації |
| `--all-demos` | Усі профілі + tremor team |

**Вихід:** `data/interim/recommendation_demo_results.csv`, `ego_recommendation_demo_results.csv`

---

## Optimizer (MVP 0.7.3)

```bash
python scripts/demo_optimize_build.py --profile bleed --team-size 6 --include-ego
python scripts/demo_optimize_build.py --profile rupture --team-size 6 --include-ego
python scripts/demo_optimize_build.py --all-profiles --include-ego
```

| Прапорець | Опис |
|-----------|------|
| `--candidate-pool-size 40` | Розмір пулу кандидатів |
| `--top-teams 3` | Скільки команд повернути |
| `--strategy beam` | beam або greedy |

**Вихід:** `build_optimization_demo_results.csv`, `build_optimization_team_details.csv`

---

## Evaluation (MVP 0.7.4)

```bash
python scripts/evaluate_recommendations.py
python scripts/evaluate_recommendations.py --regenerate
python scripts/evaluate_recommendations.py --profile bleed
```

`--regenerate` спочатку запускає `demo_optimize_build.py --all-profiles --include-ego`.

**Вихід:** `recommendation_evaluation_summary.csv`, `recommendation_evaluation_profile_details.csv`

---

## Фінальні артефакти демо (MVP 0.7.5)

| Файл | Зміст |
|------|--------|
| `final_demo_summary.csv` | Агреговані метрики, demo_status |
| `final_demo_profile_results.csv` | 7 профілів для презентації |

---

## Troubleshooting

| Проблема | Рішення |
|----------|---------|
| `FileNotFoundError: identities_seed.csv` | Запускати з кореня репозиторію |
| Кодування консолі (кирилиця) | Windows: `chcp 65001` або UTF-8 у терміналі |
| Довгий прогон | `--profile bleed` замість `--all-profiles` |
| Відсутній evaluation CSV | Спочатку `demo_optimize_build.py --all-profiles --include-ego` |
| `demo_status = failed_seed_changed` | Seed змінився поза дозволеними скриптами — відновити з git |
| ImportError `src.recommender` | `PYTHONPATH` = корінь або запуск через `python scripts/...` |

---

## Не запускати на демо (змінюють seed)

- `scripts/import_identities_from_web.py` (merge)
- `scripts/apply_review_patch_*.py`
- `scripts/import_ego_from_web.py` у режимах, що перезаписують auto без узгодження

Демо-пакет **лише читає** seed і пише interim CSV-звіти.
