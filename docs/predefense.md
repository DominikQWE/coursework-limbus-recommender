# Передзахист LimbusDiploma · 25 листопада 2026

## Локальний запуск

Використайте CPython 3.14.3 (Windows x64) і PowerShell з кореня репозиторію.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-predefense.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

Відкрийте [локальний builder](http://127.0.0.1:8000/builder) і послідовно виберіть готові склади **Poise**, **Bleed** та **Burn**. Кожен склад містить сім активних Identity та п’ять підтримок. Для Bleed відкрийте аналіз E.G.O. Rodion і перевірте окремі слоти та докази для збереження Bleed Count. Коди складів, структуровані дані й докази механік входять до знімка. Після встановлення залежностей усі три сценарії можна запустити офлайн.

## Портрети та іконки

Локальний кеш і скриншоти з ігровим артом залишаються поза знімком. Builder має заглушки й підписи для відсутніх зображень. Джерело, локальний шлях і SHA-256 кожного демо-асета є в [реєстрі демо](../data/interim/builder_demo/run_20261125_predefense/assets.csv). [Загальний реєстр](../data/interim/visual_assets_registry.csv) містить інші спостереження про асети. LimbusDeck атрибутує ігровий арт Project Moon. Політика wiki.gg описує підстави використання зображень на самій вікі. [LimbusDeck](https://limbusdeck.com/en/tier-maker) · [Limbus Company Wiki](https://limbuscompany.wiki.gg/wiki/Limbus_Company_Wiki%3ACopyrights)

За наявності права на локальне використання відновіть кеш із зафіксованих URL. Команда перевіряє SHA-256 завантажених файлів. Якщо джерело змінило або видалило файл, builder використає заглушку, доки немає копії з відповідним хешем.

```powershell
.\.venv\Scripts\python.exe -m scripts.collect_builder_demo_sources --restore-images
```

## Перевірка

У чистій копії виконайте тести без історичного аудиту ML, для якого окремо зберігаються вхідні дані ручного оцінювання.

```powershell
.\.venv\Scripts\python.exe -m pytest tests --ignore=tests/test_ml_readiness_audit.py -q
```

Для повного `pytest` додайте з авторизованого локального архіву `data/interim/human_annotated_teams.csv`, `data/interim/source_based_recommended_teams.csv`, `reports/expert_team_labeling_queue.xlsx` і `reports/limbus_source_based_labeling_queue_52_named_no_links.xlsx` у зазначені шляхи. Потім виконайте `.\.venv\Scripts\python.exe -m pytest -q`. Ці файли стосуються історичного аудиту навчальних даних. Демосценарії від них не залежать.

Браузерний сценарій `tests/browser/builder_smoke.ps1` перевіряє три склади, пасивки та E.G.O. через Chrome DevTools Protocol. Вкажіть URL `/builder` у `-Page`, адресу браузера з увімкненим локальним remote debugging у `-Debugger` і локальну папку результатів у `-ScreenshotDirectory`. Після відновлення зображень додайте `-RequireDemoAssets`, щоб перевірити кеш.
