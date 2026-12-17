# Запуск і демонстрація LimbusDiploma

## Локальний запуск

Використайте CPython 3.14.3 (Windows x64) і PowerShell з кореня репозиторію.

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-predefense.txt
.\.venv\Scripts\python.exe -m uvicorn api.main:app --host 127.0.0.1 --port 8000
```

У [локальному Builder](http://127.0.0.1:8000/builder) виберіть архетип і натисніть **Підібрати команду**. Початковий метод — **Механічний відбір**. Відкрийте **Чому обрано цей склад**, щоб побачити причину рішення, базовий Score, приріст взаємодій і джерела ефектів. Для повтору з тими самими налаштуваннями виберіть **Базовий Score**. У вкладках **Механіки**, **E.G.O.** і **Порівняння** доступні умови пасивок, джерела Sin, спорядження й перевірка замін. Кнопка демо Poise відкриває фіксований контрольний склад. Для механічного підбору Poise використовуйте головну кнопку.

Однаковий запит для CLI та API можна задати таким чином. Результат містить `roster`, спорядження, `mechanical_search` та `team_mechanics`.

```powershell
$builderRequest = '{"profile_id":"charge","selection_policy":"mechanical","mechanical_support":true,"mechanical_ego":true}'
$builderRequest | .\.venv\Scripts\python.exe -B -X utf8 -m scripts.demo_optimize_build --builder-request -
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/builder/build' -ContentType 'application/json' -Body $builderRequest
```

## Дані для комплекту КТ-8

До комплекту запуску включіть `api/`, `src/`, `web/`, `scripts/demo_optimize_build.py`, `requirements-predefense.txt` та інструкції. Для перевірок додайте `tests/`, `tools/tests/`, їхні модулі, `pytest.ini` і `conftest.py`. Запускайте команди з кореня комплекту, щоб зберегти відносні шляхи доказів.

| Частина | Необхідні локальні файли |
| --- | --- |
| Відбір Identity та підтримки | `data/interim/identities_seed.csv`, `identity_playability_audit_v2.csv`, `limbusdeck_identity_mapping_registry.csv`, `limbusdeck_unmatched_identity_review.csv`, `identity_dataset_final_report.csv`, `identity_passive_tag_proposals.csv`, `support_requirements_merged.csv` і `data/external/limbusdeck/limbusdeck_identities_raw.csv`. |
| Компонентний знімок | Повна папка `data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1/` із `catalog_components.json`, `mechanic_effects.jsonl` та `audit.json`. SHA-256 `audit.json` — `2099dfd12eb6d9d4f55d6afcc4b0eb195d4e08ff464a4655230c12d064e16b6a`. Збережіть файли джерел за шляхами в знімку. |
| Джерела Identity і E.G.O. | `data/interim/limbusdeck_batch/` із вихідним HTML за полями `source_snapshot.html_file`, `identity_target_evidence/`, `limbusdeck_ego_catalog_current.csv`, `limbusdeck_ego_staging/run_20261121T111321468698Z_n117/`, `ego_threadspin_evidence/`, `ego_mechanic_evidence/run_20261125_builder/` і `ego_seed.csv` для детальних карток. Збережіть HTML та gzip-знімки, на які посилаються реєстри. |
| Механіки й опубліковані контролі | `data/interim/limbusdeck_control_evidence/` з локальними словниками статусів, контрольними складами та джерельними HTML. Для відтворення парних прогонів КТ‑5 включіть `data/interim/build_examples/run_d3067f6bf86791b6/dataset.json`. |
| Пояснення та візуальні матеріали | `data/interim/builder_demo/run_20261125_predefense/field_review.json` доповнює джерельні пояснення. `assets.csv`, `data/interim/visual_assets_registry.csv` та дозволені локальні зображення дають портрети й іконки. За відсутності зображень Builder використовує текстові підписи й заглушки. |

Ключовий компонентний знімок, словник статусів та файл зафіксованих залежностей наявні в робочій копії як невідстежувані Git файли. Для КТ‑8 їх потрібно явно включити до комплекту. Архів джерел механік і кеш портретів мають різні ролі. За відсутності джерельних файлів розрахунки та підтвердження можуть втратити покриття. Залежності потрібно встановити або перенести у вигляді сумісних пакетів для платформи одержувача. Контрольне середовище цієї перевірки — Windows x64 з CPython 3.14.3. Перевірка на іншому комп’ютері належить до КТ‑8.

## Портрети та іконки

Для локальної демонстрації Builder читає дозволені зображення з кешу. Публічне комплектування ігрового арту залежить від дозволу на поширення. Джерело, локальний шлях і SHA-256 кожного демо-асета є в [реєстрі демо](../data/interim/builder_demo/run_20261125_predefense/assets.csv). [Загальний реєстр](../data/interim/visual_assets_registry.csv) містить інші спостереження про асети. LimbusDeck атрибутує ігровий арт Project Moon. Політика wiki.gg описує підстави використання зображень на самій вікі. [LimbusDeck](https://limbusdeck.com/en/tier-maker) · [Limbus Company Wiki](https://limbuscompany.wiki.gg/wiki/Limbus_Company_Wiki%3ACopyrights)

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

Браузерний сценарій `tests/browser/builder_smoke.ps1` перевіряє три контрольні сценарії, пасивки та E.G.O. через Chrome DevTools Protocol. `-VerifyIntegrated` додатково перевіряє штатну генерацію семи архетипів, базовий режим, фіксацію Identity й збіг із CLI. Вкажіть URL `/builder` у `-Page`, адресу окремого профілю Edge або Chromium з локальним remote debugging у `-Debugger` і папку результатів у `-ScreenshotDirectory`. Після відновлення зображень додайте `-RequireDemoAssets`, щоб перевірити кеш.

```powershell
$edgePath = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$edgeProfile = Join-Path (Get-Location) '.pytest_cache\runs\integration\builder-edge'
Start-Process -FilePath $edgePath -WindowStyle Hidden -ArgumentList @(
    '--headless=new',
    '--remote-debugging-port=9229',
    ('--user-data-dir="' + $edgeProfile + '"'),
    'http://127.0.0.1:8000/builder'
)
.\tests\browser\builder_smoke.ps1 -Page http://127.0.0.1:8000/builder -Debugger http://127.0.0.1:9229 -ScreenshotDirectory .pytest_cache\runs\integration\builder-release -VerifyIntegrated
```

У середовищі Codex запуск headless Edge через обмеження тестового процесу потребував `--no-sandbox`. Цей прапорець використовувався для виділеного профілю з локальним Builder.
