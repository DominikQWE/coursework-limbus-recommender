# Статус проєкту LimbusDiploma

Поточний стан дипломного проєкту та історія курсових майлстоунів. Критерії приймання визначає [головний план](project_reference/LimbusDiploma_PROJECT_MASTER_PLAN.md).

---

## 15.12.2026 — розвиток механічної моделі після КТ‑8.1

У робочій версії командний проєктор переносить фактичний дебет між явно пов’язаними діями одного виконання. Перевірено Final Power Corrosion Repudiation Hong Lu, конверсію Charge у Rupture Count у Rosespanner Gregor і обмежене масштабування Stagger Threshold у Rosespanner Meursault. Чинний сценарій Yi Sang збережено. Оновлення працює на знімку `run_catalog_8398cd776ce195a1`, прийняті контрольні точки й архів подання лишаються зафіксованими. [Звіт розвитку та контрольні сценарії](mechanics/compound_action_projection_2026-12-15.md)

Повна регресія — `1013 passed`, тести інструментів — `2 passed`. У парному прогоні всі 20 результатів за сімома відкритими архетипами й трьома фіксованими сценаріями збіглися з КТ‑5 за складом, рішенням і доказами. [Методика й відбитки](mechanics/compound_action_projection_2026-12-15.md#перевірки)

## КТ‑8.1 — комплект програмного продукту

Власник прийняв КТ‑7 у механічному обсязі та погодив фіналізацію програмного продукту. ZIP КТ‑8.1 має **76 449 514 байтів** і містить фактичний код робочої версії, Builder, CLI, інструкцію, 39 wheels для Windows x64 / CPython 3.14.3 та контрольні сценарії. `release_manifest.json` фіксує SHA-256 коду й комплекту файлів. Компонентний знімок `run_catalog_8398cd776ce195a1` має SHA-256 аудиту `2099dfd12eb6d9d4f55d6afcc4b0eb195d4e08ff464a4655230c12d064e16b6a`. [ZIP КТ‑8.1](../defense_artifacts/submission_2026_12_14/LimbusDiploma_KT8.1.zip) · [Інструкція](submission.md)

Первинні джерела, змішані набори з ігровими описами й компонентний знімок відновлюються з окремої дозволеної копії. У чистому запуску за контрольними сумами відновлено 947 файлів і встановлено залежності офлайн. Передача ZIP дає керівникові програму та інструкцію. Повний запуск на його комп’ютері залежить від доступу до дозволеної копії джерел. Для дистанційного показу доступна демонстрація локального Builder через спільний екран. [Маніфест джерел](../defense_artifacts/submission_2026_12_14/LimbusDiploma_KT8.1/evidence_manifest.json) · [Походження й атрибуція](submission.md#вміст-і-походження)

**Чистий запуск.** ZIP розпаковано окремо. У новому `.venv` з `include-system-site-packages = false` усі 39 пакетів установлено із `wheelhouse` через `--no-index`. Команда `pip check` пройшла. Launcher `py` у контрольному середовищі не виявив інсталяцію, тож для створення середовища використано встановлений виконуваний файл CPython 3.14.3. Сервер запущено з розпакованої копії. Builder працював без кешу портретів. [Звіт чистого запуску](../defense_artifacts/submission_2026_12_14/clean_verification.json)

**Функціональні результати.** Усі 20 HTTP-контролів відтворили зафіксовані склади, спорядження, рішення й хеші контексту. Перевірено сім відкритих архетипів і три склади з фіксаціями в обох режимах. Також пройшли картки Identity, пасивки, E.G.O. й порівняння заміни. Час HTTP у цьому прогоні становив 2,48–13,95 с. На час частини запитів паралельно виконувалася браузерна перевірка, тому для демонстраційного часу одиночного запуску використовуйте вимірювання КТ‑7.

Браузерний сценарій `-VerifyIntegrated` у розпакованій копії завершився `Browser scenarios passed.` Відтворено сім механічних архетипів, базовий Charge, фіксовану LCB Faust, порівняння заміни й відповідність CLI, API та UI. Сім браузерних підборів із частково паралельними HTTP-контролями тривали 5,67–15,14 с. Для автоматизації використано окремий локальний профіль Edge у середовищі Codex. [Знімок Builder без кешу портретів](screenshots/builder-kt81-clean/01-roster.png)

**Версія.** SHA-256 ZIP — `95eed27ee368b78a82385168b585ac37d6578ba88668d55cde5b3eb20302396e`. SHA-256 маніфесту випуску — `a578a8689dcdc953e94566137ac7e66c4726d08a2c32609481efb6e3484bfd3c`. Маніфест фіксує байти робочої копії, включно з потрібними файлами поза поточним Git-індексом.

**Критерії приймання.** Критерії 1 і 3–8 підтверджено для перевіреного локального запуску. Для критерію 2 задокументовано й перевірено відновлення джерел із дозволеної копії. Повноцінний запуск у керівника залежить від її доступності. Незалежний ML-експеримент лишається відкритим.

### Матеріали для диплома й презентації

| Матеріал | Джерело |
| --- | --- |
| Архітектура та етапи обробки даних | [Потік даних](data_pipeline.md) · [Головний план](project_reference/LimbusDiploma_PROJECT_MASTER_PLAN.md) |
| Структура механічних даних і результати КТ‑4 | [Реєстр механік](mechanics_registry.md) · [Контракт і сценарії](data_pipeline.md#командні-розрахунки-кт-4) |
| Алгоритм і порівняльний експеримент КТ‑5 | [Правила відбору](recommender_mvp_0_7.md#кт-5--механічний-відбір-75ego) · [Парні результати](../defense_artifacts/tables/kt5_comparison_2026-12-14.json) |
| КТ‑6, незалежне оцінювання та його обмеження | [Звіт готовності ML](ml_readiness_666.md) · [Машиночитаний аудит](../defense_artifacts/tables/kt6_readiness_2026-12-14.json) |
| КТ‑7, знімки Builder і час виконання | [Механічна інтеграція й браузерні вимірювання](#кт7--інтеграція-механічного-відбору-14122026) · [Charge з поясненням](screenshots/builder-kt7-2026-12-14/charge-mechanical.png) |
| КТ‑8.1, відтворення після розпакування | [20 контролів і час HTTP](../defense_artifacts/submission_2026_12_14/clean_verification.json) · [Склад без кешу портретів](screenshots/builder-kt81-clean/01-roster.png) · [Пояснення Charge](screenshots/builder-kt81-clean/charge-mechanical.png) · [Порівняння заміни](screenshots/builder-kt81-clean/05-comparison.png) |

## КТ‑7 — інтеграція механічного відбору 14.12.2026

**КТ‑7 прийнято в погодженому механічному обсязі.** До КТ‑7 Builder уже мав генерацію КТ‑5, картки складу й E.G.O., аналіз пасивок і порівняння Identity, підтримки та аналітичного резерву. Додано вибір базового Score, пояснення рішення з джерелами та `team_mechanics_v1` для фактично показаного складу. Режим `--builder-request` у чинному CLI викликає той самий Builder. [Запуск і дані для КТ‑8](predefense.md)

| Архетип | Активні / підтримка | E.G.O. | Перевірено кандидатів | Рішення | Час у браузері, с |
| --- | ---: | ---: | ---: | --- | ---: |
| Bleed | 7 / 5 | 10 | 12 | Базовий склад збережено | 6,02 |
| Burn | 7 / 5 | 13 | 12 | Механічна заміна | 6,96 |
| Charge | 7 / 5 | 5 | 7 | Механічна заміна | 5,31 |
| Poise | 7 / 5 | 7 | 9 | Базовий склад збережено | 4,39 |
| Rupture | 7 / 5 | 9 | 10 | Механічна заміна | 6,79 |
| Sinking | 7 / 5 | 16 | 12 | Механічна заміна | 7,82 |
| Tremor | 7 / 5 | 12 | 12 | Базовий склад збережено через рівнозначні або непорівнювані поліпшення | 5,99 |

У кожному запуску були 12 різних Sinners і валідне спорядження за власником і слотом. Edge 145 звірив показаний порядок складу та спорядження з відповіддю API. CLI з тим самим запитом відтворив склад, фіксації, вибір, причину й хеші знімка та контексту. Базовий Charge показав LCB Faust за 4,72 с. Механічний Charge з її фіксацією зберіг її за 3,39 с. Це вимірювання одного локального прогону, від натискання кнопки до побудови результату. Перевірка також пройшла для чотирьох ширин екрана, детальних карток, пасивок, E.G.O., порівняння замін і контрольних сценаріїв. [Склад](screenshots/builder-kt7-2026-12-14/01-roster.png) · [Механічний Charge](screenshots/builder-kt7-2026-12-14/charge-mechanical.png) · [Базовий Charge](screenshots/builder-kt7-2026-12-14/charge-baseline.png) · [E.G.O.](screenshots/builder-kt7-2026-12-14/04-ego.png) · [Порівняння заміни](screenshots/builder-kt7-2026-12-14/05-comparison.png)

Підтверджене джерело ефекту й потенційний зв’язок мають окремі позначки. Активація, оплата спорядження та фактичний результат залежать від стану бою. Вибір обмежений локальним пулом КТ‑5. Незалежний ML-експеримент залишається відкритим у КТ‑6, штатне ранжування використовує механічну політику або обраний baseline.

**Перевірки.** Цільовий тест контракту і порівняння політик дав `1 passed`. Повна регресія `pytest tests -q --tb=short --run-kind=regression` дала `996 passed`. Для `tools/tests` отримано `2 passed`. Браузерний сценарій із `-VerifyIntegrated` завершився `Browser scenarios passed.` У тестовому середовищі Edge працював у виділеному headless-профілі з локальним CDP. `pip check` підтвердив узгодженість установлених залежностей.

**Критерії приймання.** Критерії 1–6 і 8 підтверджено. Для критерію 7 зафіксовано конфігурацію та залежності, а локальний сценарій відтворено. Складання окремого комплекту та його перевірка в чистому середовищі належать до КТ‑8.

Перед поданням 15.12.2026 потрібно зібрати окрему копію запуску з актуальним знімком і джерелами, перевірити її в чистому середовищі й додати результати та знімки до матеріалів захисту 23.12.2026. [Файли та команди](predefense.md#дані-для-комплекту-кт-8)

## КТ‑6 — незалежне оцінювання та ML 14.12.2026

**Власник прийняв інженерну частину КТ‑6, незалежний експеримент залишається відкритим.** На прийнятому знімку перевірено 30 складів і сім ознак із `team_mechanics_v1`. П’ять розбиттів тримають усі 10 сімейств цілими. У двох бланках №668 числових оцінок 0. Серед карток також немає точних збігів із кандидатами КТ‑5 для спільного порівняння політик. [Результати та обмеження](ml_readiness_666.md#кт-6-після-приймання-кт-5--14122026) · [Звіт КТ‑6](../defense_artifacts/tables/kt6_readiness_2026-12-14.json)

Для незалежного експерименту потрібні дві сесії A/B за рубрикою `668-v1`. За достатньої розмітки пакет дасть оцінку Dummy та ML у групованому пілоті. Погоджений обсяг КТ‑7 охоплює механічний відбір. [Картки, бланки й інструкція](team_review_readiness_668_v1.md#розмітка-кт-6)

## КТ‑5 — механічний відбір команди 14.12.2026

**КТ‑5 прийнято 14.12.2026 із задокументованими обмеженнями локального пошуку.** Підбір використовує `team_mechanics_v1` зі знімка `run_catalog_8398cd776ce195a1`. Вибір змінюють конкретні спрямовані взаємодії, а кількості у таблиці описують покриття. [Правила вибору й відтворення](recommender_mvp_0_7.md#кт-5--механічний-відбір-75ego) · [Повний експеримент](../defense_artifacts/tables/kt5_comparison_2026-12-14.json)

| Архетип | Оцінено / запропоновано | Можливості профілю, baseline → вибір | Зміна активного складу | Час baseline / механічного запиту, с |
|---|---:|---:|---|---:|
| Bleed | 12 / 14 | 12 → 12 | Базовий склад збережено | 7,11 / 5,80 |
| Burn | 12 / 15 | 8 → 9 | Firefist Gregor → Dawn Office Gregor | 5,18 / 6,31 |
| Charge | 7 / 7 | 0 → 2 | LCB Faust → W Corp Faust | 4,08 / 4,12 |
| Poise | 9 / 9 | 0 → 0 | Базовий склад збережено | 3,81 / 3,17 |
| Rupture | 10 / 10 | 8 → 10 | Heishou Si Gregor → Rosespanner Gregor | 5,11 / 5,28 |
| Sinking | 12 / 17 | 2 → 3 | Edgar Butler Ishmael → Molar Boatworks Ishmael | 5,16 / 7,01 |
| Tremor | 12 / 15 | 5 → 5 | Базовий склад збережено через рівнозначні або непорівнювані поліпшення | 5,44 / 4,74 |

У семи прогонах змінився активний склад у чотирьох. Підтримка й спорядження цих переможців збіглися з baseline. В окремому опублікованому Sinking-контролі, де всі сім активних Identity зафіксовано, механічна оцінка замінила LCB Ishmael у підтримці на Molar Boatworks Ishmael. Можливий +1 Sinking Count від її Support Passive залежить від союзника з найменшим Max HP, Heads Hit і застосування Tremor Count на тій самій цілі. Цей шлях доповнює залежність S1 Wild Hunt Heathcliff від Sinking Count. Контрольні Charge і Tremor з фіксованими активними залишили baseline. Варіанти E.G.O. оцінено в тому самому пулі, а переможних змін спорядження в десяти прогонах не було.

У Charge до Outis додаються два шляхи отримання Charge Count від Combat Passive W Corp Faust. Отримувач випадковий, тому активація для конкретної Outis лишається `unknown`. Джерельні наслідки Outis включають Base Power та Clash Power за власний Charge Count. Збережений JSON містить повні склади, фіксовані ID, кожного оціненого кандидата, умови, приріст, втрати, джерельні SHA‑256 і причини рішення.

**Продуктивність.** У семи основних запусках аналіз кандидатів у межах запиту займав 0,30–1,58 с, завантаження знімка 0,33–0,43 с, повний механічний запит 3,17–7,01 с. Обидві політики виконували однаковий механічний аналіз, тому різниця парних часів не вимірює накладні витрати порівняно з колишнім API. Компонентні файли, словник і перевірені джерельні картки повторно використовуються в межах запиту.

Повтор десяти парних прогонів відтворив ті самі склади, докази та рішення. В окремому запиті до API з явно заданим запасом Charge Count 14 підтверджено проєкцію витрати 14 і бонусу +2 Coin Power. Штатні прогони не передавали такий контекст.

**Перевірки.** Усі 20 збережених результатів мають 7 активних Identity, 5 підтримок, 12 різних Sinners і валідне спорядження E.G.O. Фіксовані Identity збережено. Цільова інтеграційна добірка дала `4 passed`, повна регресія `pytest tests -q --tb=short --run-kind=regression` — `993 passed`, `pytest tools/tests -q --tb=short --run-kind=tools` — `2 passed`. Браузерний тест Edge пройшов для Poise, Bleed, Burn, контрольного складу, карток, E.G.O., порівняння замін та чотирьох ширин екрана.

**Межі для приймання.** Оцінка покриває обмежені локальні зміни за фіксованого набору активних Sinners. Нуль знайдених зв’язків у Poise описує покриття цього пулу й правила, а ігрова синергія лишається окремим питанням. Кандидатні джерельні зв’язки, невідомі умови, округлення, точна оплата SP і фактичні бойові витрати потребують відповідних даних. Наступний етап після приймання КТ‑5 — незалежна розмітка й оцінювання рекомендацій 7+5+E.G.O. за згрупованими сімействами в КТ‑6.

## КТ‑4 — командна модель 14.12.2026

**КТ‑2/КТ‑3 і КТ‑4 прийнято з обмеженнями.** Вхідний знімок `run_catalog_8398cd776ce195a1` використовується чинним аналізатором. [Рішення власника і критерії](project_reference/LimbusDiploma_PROJECT_MASTER_PLAN.md#7-контрольні-точки-checklist).

| Контроль | Результат за заданих фактів |
|---|---|
| Charge | Yi Sang починає з 8 Count. Задане в сценарії влучання дає +6, витрата 14 дає +2 Coin Power та зменшує запас до 0. Наступна витрата в цьому сценарії недоступна. Якщо перша зміна запасу невідома, її можливий вплив залишається невідомим і для наступної витрати. |
| Tremor | 12 Potency на цілі дає Rodion +2 Coin Power. Окремий поріг Gregor дозволяє +1 Coin Power за 5 Count і виключає бонус за 4. Проєкція Tremor Burst використовує Potency для зміни Stagger Threshold. |
| Sinking | Rime Shank умовно додає +8 Count за влучання відповідною монетою. Для окремо заданого стану тієї самої цілі з 6 Count проєкція S1 Wild Hunt повертає +2 Coin Power. Перевірка звичайної атаки по цілі з SP і 9 Potency дає 9 SP-втрати та зменшення Count на 1. |
| Burn і Bleed | Спільна проєкція правил повертає 5 фіксованої шкоди за 5 Potency й зменшує Count із 3 до 2 за відповідної події кожного статусу. |

За явно вибраних Awakening Dimension Shredder Yi Sang і Lantern Gregor сумарна вартість становить 7 Gluttony та 4 Sloth. За наявних 4 Gluttony і 3 Sloth у тому самому запасі бракує відповідно 3 і 1. Оцінка стосується одного спільного запасу без проміжного надходження. [Наскрізні перевірки](../tests/test_catalog_effects_staging.py).

Заміна Dimension Shredder Yi Sang на LCB Yi Sang у тому самому слоті й контексті прибирає джерело відповідної витрати Charge та проєкцію її бонусу. Запити споряджених E.G.O. до запасу Sin залишаються однаковими. Порівняння повертає ці зміни для подальшого аналізу КТ‑5. [Структуроване порівняння](../src/recommender/catalog_team_comparison.py) · [Контракт](data_pipeline.md#командні-розрахунки-кт-4).

Інтеграційна добірка КТ‑4 дала `5 passed`, повна регресія `pytest tests -q --tb=short --run-kind=regression` — `990 passed`, `pytest tools/tests -q --tb=short --run-kind=tools` — `2 passed`. Опційний CLI повернув блок із 33 навичками та 112 ефектами для складу 7+5 із трьома E.G.O. Чинні поля CLI залишилися ідентичними без нового блоку. Для знімка збіглися SHA‑256 622 входів і двох вихідних файлів.

**Вплив залишку на КТ‑5.** Підтримані числові характеристики й кандидатні зв’язки готові до використання в алгоритмі. Невідомий порядок, ціль, округлення, складні селектори, неповні правила витрат і конфлікти компонентів обмежують конкретний критерій. У таких випадках КТ‑5 має зберігати невідоме й утримуватися від висновку про перевагу за цим критерієм. Бюджет E.G.O. описує оплату Sin. Фактичне застосування, зокрема правила SP, Corrosion й Overclock, потребує відповідних джерел і стану бою. [Задокументований залишок каталогу](mechanics/catalog_effects_staging.md#залишок).

## КТ‑2/КТ‑3 — перевірка 14.12.2026

**Етап II прийнято 14.12.2026 із задокументованими обмеженнями.** Компонентний знімок використано як вхід для КТ‑4.

У знімку `run_catalog_8398cd776ce195a1` зберігаються 197 Identity, 117 E.G.O., 1 762 компоненти й 6 805 записів ефектів із походженням. Структурно повні 616 компонентів, 33 картки Identity і 29 карток E.G.O. Для сили навичок 451 компонент має статус `available`, 676 мають статус `conditional`. У 331 компоненті заблоковано статусні або командні взаємодії. У порівнюваній групі лишаються 2 256 нерозв’язаних або часткових фрагментів. Ці показники описують структуризацію й готовність входів. [Аудит знімка](../data/interim/mechanic_effects_staging/run_catalog_8398cd776ce195a1/audit.json).

Кожен контрольний склад завантажив 7 активних Identity, 5 підтримок і одне валідне призначення E.G.O. Компонентні джерела всіх учасників і спорядження знайдено. LCB-підтримки доповнюють опубліковані активні склади для контрольного прогону.

| Контрольний склад | Компоненти / рядки ефектів | Що підтверджено |
|---|---:|---|
| `charge-rupture-7-season` із Dimension Shredder Yi Sang | 49 / 176 | У S3 одна дія витрати Charge Count на `On Use`. Значення 7 і 14 задовольняють поріг, 6 і 15 виключають дію. Без запасу стан невідомий. Навіть за виконаного порога фактична витрата потребує бойового запису. |
| `alteration-shop-rodion-charge-tremor` із Effervescent Corrosion Rodion | 64 / 284 | Масштабування Rodion пов’язане з Tremor Potency на тій самій цілі. Навичка Rosespanner Gregor має окремий поріг Tremor Count. За 4 дія недоступна, за 5 умову виконано. |
| `classic-sinking-no-key` із Rime Shank Rodion | 65 / 275 | S1 Wild Hunt Heathcliff пов’язує залежність за Sinking Count із можливими постачальниками для тієї самої цілі. Фактичний стан цілі й активація лишаються невідомими. |

Новий знімок створено штатним генератором, повторний запуск повернув `Reused` із тим самим ID. Збіглися SHA‑256 усіх 622 входів і двох вихідних файлів. Штатний CLI з 7+5 і трьома E.G.O. прочитав 50 компонентів і 112 рядків ефектів. [Інструкція відтворення](data_pipeline.md#застосування-механічного-реєстру-кт-2-та-кт-3) · [Регресія Charge](../tests/test_catalog_effects_staging.py).

Після виправлення цільова добірка дала `9 passed`, повна регресія `pytest tests -q --tb=short --run-kind=regression` — `985 passed`, а `pytest tools/tests -q --tb=short --run-kind=tools` — `2 passed`.

**Межі для приймання.** Точний розрахунок конкретного ефекту блокується, коли джерело не встановлює вісь порога, період ліміту, отримувача або запас після конверсії. Це стосується, зокрема, окремих порогів Dieci, Great Mountain, Overcoat та Armure. Такі ефекти можна далі уточнювати адресно. Числові результати для них потребують джерельного підтвердження. Stock, SP, вибрані навички, ціль і фактичні витрати передаються як бойові входи. Умовна доступність компонента й можливість заплатити за конкретний E.G.O. потребують окремих перевірок.

## Історичний статус курсового MVP

**Останній майлстоун рекомендацій: MVP 0.7.5 — demo readiness package:** **`scripts/run_full_demo.py`** (recommend → optimize → evaluate); **`final_demo_summary.csv`**, **`final_demo_profile_results.csv`**; **`docs/demo_scenario.md`**, **`docs/demo_commands.md`**, **`docs/demo_explanation_for_supervisor.md`**; seed **не** змінюється.

**MVP 0.7.4 — recommendation evaluation metrics:** **`src/recommender/evaluation.py`**; offline **proxy** evaluation (coverage, diversity, quality risk, E.G.O, explainability); **`scripts/evaluate_recommendations.py`** → **`recommendation_evaluation_summary.csv`**, **`recommendation_evaluation_profile_details.csv`**; **немає** labeled ground truth; **`identities_seed.csv`** / **`ego_seed*.csv` не змінюються**.

**MVP 0.7.3 — combinatorial build optimizer:** **`src/recommender/combinatorial_optimizer.py`**; beam/greedy пошук команд з team-level synergy bonuses + опційний E.G.O; **`scripts/demo_optimize_build.py`** → **`build_optimization_demo_results.csv`**, **`build_optimization_team_details.csv`**; евристика, не exhaustive search; **`identities_seed.csv`** / **`ego_seed*.csv` не змінюються**.

**MVP 0.7.2 — E.G.O integration in quality-aware recommender:** **`src/recommender/ego_recommender.py`**; **`include_ego`** у **`recommend_team`**; **`ego_recommendation_demo_results.csv`**; **5** POC E.G.O.

Раніше: **MVP 0.7.1 — E.G.O dataset import POC:** **`scripts/import_ego_from_web.py`** → **`ego_seed_auto.csv`** (test: 5 рядків), **`ego_import_sources.csv`**, **`ego_import_discovered_sources.csv`** (~112 discover); схема **`ego_seed_template.csv`** (24 колонки); **`ego_seed.csv`** лишається порожнім verified-шаром; **`identities_seed.csv` не змінюється**; merge auto → verified E.G.O **не** виконується. Деталі — **`docs/ego_data_layer.md`**.

**Останній майлстоун документації: MVP 0.8.2 — coursework draft updated with recommender 0.7.3–0.7.5:** **`coursework_full_draft.md`** — combinatorial optimizer, proxy evaluation, `run_full_demo.py`, таблиці tremor 87.58 … sinking 69.76; **`coursework_source_map.md`**, checklist, word export notes.

**MVP 0.8.2 (Word export) — `scripts/export_coursework_docx.py`** → **`reports/coursework_limbus_recommender_draft.docx`**; після оновлення чернетки — **перегенерувати DOCX** і додати Рис. 3.3, 4.1 вручну.

Раніше: **MVP 0.8.1 — coursework full draft preparation:** **`docs/coursework_full_draft.md`** (повна чернетка записки українською, 40–60 стор. після верстки); **`docs/coursework_source_map.md`**, **`docs/coursework_report_checklist.md`**, **`docs/coursework_terminology.md`**; метрики з **`coursework_dataset_metrics.csv`** вбудовані в текст; **`identities_seed.csv` не змінюється**.

Раніше: **MVP 0.8.0 — coursework report preparation package:** **`scripts/collect_coursework_metrics.py`** → **`coursework_dataset_metrics.csv`**; **`docs/coursework_report_outline.md`**, **`coursework_report_materials.md`**, **`coursework_figures_plan.md`**, **`coursework_tables_plan.md`**.

**MVP 0.7.0 — quality-aware recommendation engine:** **`src/recommender/build_profiles.py`**, **`src/recommender/quality_aware_recommender.py`**, **`scripts/demo_recommend_build.py`** → **`recommendation_demo_results.csv`**; скоринг з `quality_tier` / `is_verified` / зниженою вагою imperfect `passive_tags`; **`identities_seed.csv` не змінюється**. Деталі — **`docs/recommender_mvp_0_7.md`**.

Раніше: **MVP 0.6.16 — passive tags extraction / audit / proposals:** додано **`scripts/extract_identity_passives_from_sources.py`** та **`scripts/audit_identity_passives.py`**; артефакти **`identity_passives_extracted.csv`**, **`identity_passive_tag_proposals.csv`**, **`identity_passive_unique_mechanics.csv`**, **`identity_passives_audit_summary.csv`**; **`identities_seed.csv`** скрипти **не** змінюють; **`is_verified`** не чіпається; merge **не** виконується; passive patch у seed — лише після ручного рев’ю пропозицій.

Раніше: **MVP 0.6.15 — identity dataset freeze / final quality report:** додано **`scripts/finalize_identity_dataset_report.py`** (валідація seed/template/taxonomy, регенерація **`identity_effects_audit_*.csv`** та **`identity_review_queue_*.csv`**, CSV **`identity_dataset_final_report.csv`**, **`identity_dataset_quality_summary.csv`**, **`identity_dataset_unresolved_issues.csv`**); **`identities_seed.csv`** та **`identities_seed_auto.csv`** скрипт **не** змінює; **`is_verified`** не чіпається; merge **не** виконується. Детальний статус шару — **`docs/identity_dataset_final_status.md`**.

Раніше: **MVP 0.6.14.3 — імпортер таксономії й колонки ``audit_*``:** **`scripts/import_tag_taxonomy_from_web.py`** використовує повний список колонок (**18**, включно з **`audit_strength`** / **`audit_expected_when`** / **`audit_notes`**); **`--mode seed`** зберігає наявні значення audit у manual CSV; **`--mode web`** записує audit-колонки в auto та маркує **`audit_notes`** для автоматичних рядків; **`identities_seed.csv`** скрипт **не** змінює.

Раніше: **MVP 0.6.14.2** — зниження шуму **`tag_without_text_support`**: полевий корпус (**короткий текст + релевантні рядки `source_note` + `status_tags`/`passive_tags` + інші стислі ефекти**), розширені regex-звільнення та **`audit_strength`**; без підвищення **`high`** лише від цього типу порушення; Love/Hate vs **`charge`** та інші жорсткі перевірки не послаблені.

Раніше: **MVP 0.6.14.1** — колонки **`audit_strength`** / **`audit_expected_when`** у таксономії та пом’якшення **`missing_expected_tag`**.

Раніше: **MVP 0.6.14** — taxonomy-aware аудит на базі **`effect_tag_taxonomy.csv`** + **`effect_tag_taxonomy_auto.csv`** (manual має пріоритет при однаковому **`tag`**).

Раніше: **MVP 0.6.13** — таксономія тегів ефектів / статусів / унікальних механік (**`effect_tag_taxonomy*.csv`**, **`scripts/import_tag_taxonomy_from_web.py`**). У manual-таксономії **Love/Hate** окремо від **Charge**. **`identities_seed.csv`** і **`identities_seed_auto.csv` не змінюються**; авто-таксономія **не** зливається з перевіреною автоматично; резервні копії перед **`--mode web`** у **`data/interim/backups/`**.

Раніше: **MVP 0.6.12.4** — аудит: Love/Hate vs загальний Charge (**`audit_identity_effects.py`**).

Раніше: **MVP 0.6.12.3** — патч **`passive_tags`** для чотирьох ідентичностей (passive proposal batch); Lobotomy Don Quixote без змін пасива.

Раніше: **MVP 0.6.12.1** — патч за **`high` + `apply_safe`** з **`identity_review_patch_proposal_next_5.csv`** (`scripts/apply_review_patch_mvp_0_6_12_1.py`).

Раніше: **MVP 0.6.10** — черга ручного рев’ю для ефектів/пасивів (`scripts/build_identity_review_queue.py`): три CSV на основі seed + аудиту.

Перед цим: **MVP 0.6.9** — покращення `extract_effect_tags` і узгодження **`audit_identity_effects`** з імпортером.

Раніше: **MVP 0.6.8** — аудит якості skill/defense effects і passive/status (`scripts/audit_identity_effects.py`): лише CSV-звіти на основі manual seed.

Раніше: **MVP 0.6.7** — безпечний merge обраних auto-кандидатів у manual seed (`scripts/merge_reviewed_identities.py`): лише явні `id_code`, `--dry-run`, резервні копії та журнал злиття.

Раніше: **MVP 0.6.6** — масовий авто-імпорт Identity у **`identities_seed_auto.csv`** без злиття у verified seed; **MVP 0.6.5.3** та **MVP 0.6.5 / 0.6.5.2** — порівняння manual vs auto й conflict inspection.

У **0.6.6** імпортер отримав режими **`--mode test`** (за замовчуванням, три POC-ідентіті) та **`--mode bulk`**: сканування списку **wiki.gg** `Category:Identities`, опційне доповнення з **Fandom**, метрики slug-ів з **limbusdeck** (лише для охоплення каталогу). Фільтруються не-ідентіті сторінки-«хаби» (`Identities`, `LCB Sinner …`). Перед перезаписом auto CSV та sources створюються timestamped backup у `data/interim/backups/`. Запис **`identity_import_discovered_sources.csv`** фіксує discovery-метадані. У bulk-рядках **`source_note`** містить **`importer_parser_version: 0.6.9_bulk`** (раніше фіксувалось як `0.6.6_bulk`) та `bulk_import: true`; усі рядки **`is_verified=False`**.

У **0.6.5.3** оновлено логіку парсера (uptie, attack weight, монети vs копії, unbreakable за іконками, scrubbing енциклопедії для тегів, нормалізація faction/ego). **`identities_seed.csv` імпортер не змінює**; автоматичне злиття auto → manual **не** виконується.

**Safety checkpoint (відновлення verified seed):** після випадкового `git checkout HEAD -- data/interim/identities_seed.csv` робоча копія manual seed була повернута до **одного** закоміченого рядка. Перевірений seed **відновлено** до **5** рядків (replay transcript-derived patch-скриптів): форма **5 × 62**, колонки **точно** як у `identities_seed_template.csv`. **Auto merge не виконувався**; `identities_seed_auto.csv` **не** використовувався для перезапису manual seed. Створено байт-в-байт резервну копію: **`data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv`**. Джерело істини для полів лишається **`data/interim/identities_seed.csv`**.

Артефакти:

| Компонент | Шлях |
|-----------|------|
| Перевірений вручну seed (джерело істини) | `data/interim/identities_seed.csv` |
| Авто-кандидати | `data/interim/identities_seed_auto.csv` |
| Діагностика імпорту | `data/interim/identity_import_sources.csv` |
| Discovery-метадані (bulk) | `data/interim/identity_import_discovered_sources.csv` |
| Шаблон колонок | `data/interim/identities_seed_template.csv` |
| Імпортер (POC) | `scripts/import_identities_from_web.py` |
| Порівняння / рев’ю | `scripts/compare_identity_seed_rows.py` |
| Ручний merge обраних кандидатів (MVP 0.6.7) | `scripts/merge_reviewed_identities.py` |
| Журнал операцій merge | `data/interim/merge_review_log.csv` |
| Детальний звіт по полях | `data/interim/identity_seed_comparison_report.csv` |
| Зведення для рев’ю | `data/interim/identity_seed_review_candidates.csv` |
| Перегляд конфліктів і включень тегів | `data/interim/identity_seed_conflict_inspection.csv` |
| Аудит ефектів / пасивів (MVP 0.6.8 → **0.6.9** → taxonomy **0.6.14** → **0.6.14.1** → **0.6.14.2**) | `scripts/audit_identity_effects.py` |
| Детальний аудит полів effects/passive | `data/interim/identity_effects_audit_report.csv` |
| Зведення аудиту на ідентіті | `data/interim/identity_effects_audit_summary.csv` |
| Черга рев’ю high-пріоритет (MVP 0.6.10) | `scripts/build_identity_review_queue.py` |
| High-черга ідентичностей для рев’ю | `data/interim/identity_review_queue_high.csv` |
| Полева черга (high/medium) | `data/interim/identity_review_queue_fields.csv` |
| Зведення черги рев’ю | `data/interim/identity_review_queue_summary.csv` |
| Пропозиції патчу next-5 (звіт MVP 0.6.12) | `data/interim/identity_review_patch_proposal_next_5.csv` |
| Застосування лише high/`apply_safe` (MVP 0.6.12.1) | `scripts/apply_review_patch_mvp_0_6_12_1.py` |
| Passive proposal batch (MVP 0.6.12.2, звіти) | `data/interim/identity_review_passive_proposal_next_5.csv` (та пов’язані CSV) |
| Backup перед пасивним патчем next-5 (MVP 0.6.12.3) | `data/interim/backups/identities_seed_before_passive_patch_next_5_<utc>.csv` |
| Backup перед патчем next-5 | `data/interim/backups/identities_seed_before_review_patch_next_5_<utc>.csv` |
| Backup перед перезаписом taxonomy auto/sources (MVP **0.6.13**) | `data/interim/backups/effect_tag_taxonomy_auto_before_web_<utc>.csv`, **`effect_tag_taxonomy_sources_before_web_<utc>.csv`** |
| Шаблон таксономії тегів (MVP **0.6.13**) | `data/interim/effect_tag_taxonomy_template.csv` |
| Ядрова таксономія тегів (verified manual) | `data/interim/effect_tag_taxonomy.csv` |
| Авто-таксономія тегів (wiki/importer/mined) | `data/interim/effect_tag_taxonomy_auto.csv` |
| Джерела / crawl taxonomy | `data/interim/effect_tag_taxonomy_sources.csv` |
| Імпорт та аудит taxonomy | `scripts/import_tag_taxonomy_from_web.py` |
| Фіналізація звітів identity freeze (MVP **0.6.15**) | `scripts/finalize_identity_dataset_report.py` |
| Фінальний звіт по ідентичностях (tier / рекомендації) | `data/interim/identity_dataset_final_report.csv` |
| Зведення метрик якості identity шару | `data/interim/identity_dataset_quality_summary.csv` |
| Агреговані невирішені теми quality | `data/interim/identity_dataset_unresolved_issues.csv` |
| Документ статусу identity freeze | `docs/identity_dataset_final_status.md` |
| Витяг passive/support passive (MVP **0.6.16**) | `scripts/extract_identity_passives_from_sources.py` |
| Аудит passive tags / пропозиції (MVP **0.6.16**) | `scripts/audit_identity_passives.py` |
| Витягнуті passive поля | `data/interim/identity_passives_extracted.csv` |
| Пропозиції passive_tags (без патчу seed) | `data/interim/identity_passive_tag_proposals.csv` |
| Звіт унікальних механік у passives | `data/interim/identity_passive_unique_mechanics.csv` |
| Зведення passive audit | `data/interim/identity_passives_audit_summary.csv` |
| Шаблон E.G.O (MVP **0.7.1**) | `data/interim/ego_seed_template.csv` |
| Verified E.G.O seed | `data/interim/ego_seed.csv` |
| Auto E.G.O import | `data/interim/ego_seed_auto.csv` |
| Імпорт E.G.O з wiki (MVP **0.7.1**) | `scripts/import_ego_from_web.py` |
| Діагностика імпорту E.G.O | `data/interim/ego_import_sources.csv` |
| Discovery E.G.O | `data/interim/ego_import_discovered_sources.csv` |
| Документація шару E.G.O | `docs/ego_data_layer.md` |
| E.G.O recommender (MVP **0.7.2**) | `src/recommender/ego_recommender.py` |
| Combinatorial optimizer (MVP **0.7.3**) | `src/recommender/combinatorial_optimizer.py` |
| Демо оптимізації збірок | `data/interim/build_optimization_demo_results.csv` |
| Proxy evaluation (MVP **0.7.4**) | `src/recommender/evaluation.py` |
| Звіти оцінки рекомендацій | `data/interim/recommendation_evaluation_summary.csv` |
| Повний демо-прогон (MVP **0.7.5**) | `scripts/run_full_demo.py` |
| Підсумок демо | `data/interim/final_demo_summary.csv` |
| Демо по профілях | `data/interim/final_demo_profile_results.csv` |
| Сценарій / команди демо | `docs/demo_scenario.md`, `docs/demo_commands.md` |
| Демо E.G.O рекомендацій | `data/interim/ego_recommendation_demo_results.csv` |
| Метрики для курсового звіту (MVP **0.8.0**) | `scripts/collect_coursework_metrics.py` |
| Зведені метрики coursework | `data/interim/coursework_dataset_metrics.csv` |
| Зміст звіту (40–60 с.) | `docs/coursework_report_outline.md` |
| Матеріали / формулювання для тексту | `docs/coursework_report_materials.md` |
| План рисунків | `docs/coursework_figures_plan.md` |
| План таблиць | `docs/coursework_tables_plan.md` |
| Повна чернетка записки (MVP **0.8.1**) | `docs/coursework_full_draft.md` |
| Експорт DOCX (MVP **0.8.2**) | `scripts/export_coursework_docx.py` |
| Word-чернетка звіту | `reports/coursework_limbus_recommender_draft.docx` |
| Звіт генерації DOCX | `docs/coursework_docx_generation_report.md` |
| Карта джерел для звіту | `docs/coursework_source_map.md` |
| Чекліст звіту | `docs/coursework_report_checklist.md` |
| Термінологія (укр.) | `docs/coursework_terminology.md` |
| Профілі збірок (MVP **0.7.0**) | `src/recommender/build_profiles.py` |
| Quality-aware recommender | `src/recommender/quality_aware_recommender.py` |
| Демо рекомендацій збірок | `scripts/demo_recommend_build.py` |
| Результати демо рекомендацій | `data/interim/recommendation_demo_results.csv` |
| Документація recommender 0.7 | `docs/recommender_mvp_0_7.md` |
| Legacy pseudo-score recommender (не змінювався в 0.7) | `src/recommender.py`, `src/simulator.py` |
| Резервна копія verified seed (checkpoint після відновлення) | `data/interim/backups/identities_seed_recovered_mvp_0_6_5_3.csv` |

Файл **`identity_seed_conflict_inspection.csv`** (MVP **0.6.5.2**) містить лише рядки зі статусами **`conflict`** або **`tag_set_inclusion_diff`**, з колонками **`field_group`**, **`likely_reason`**, **`recommended_source`**, **`recommended_action`** — щоб швидко вирішити, чи варто виправляти імпортер, чи оновлювати manual seed вручну. Автоматичний merge **не** виконується.

Запуск порівняння з кореня репозиторію:

```bash
python scripts/compare_identity_seed_rows.py
```

Після рев’ю окремих `id_code` можна додати їх у manual seed **лише явною командою** (спочатку `--dry-run`):

```bash
python scripts/merge_reviewed_identities.py --list-candidates
python scripts/merge_reviewed_identities.py --id <id_code> --dry-run
python scripts/merge_reviewed_identities.py --id <id_code>
```

Скрипт порівняння **лише читає** manual seed і **не змінює** `identities_seed.csv`. Автоматичний merge auto → manual **не** передбачений; **merge_reviewed_identities** не запускається автоматично.

**MVP 0.6.8:** аудит не замінює порівняння manual vs auto — він відповідає на окреме питання: чи **довіряти коротким текстам ефектів і наборам тегів** у розширеному seed до їх використання в рекомендерній логіці. Запуск з кореня репозиторію:

```bash
python scripts/audit_identity_effects.py
```

**MVP 0.6.10:** після аудиту зібрати **чергу рев’ю** (лише звіти CSV):

```bash
python scripts/build_identity_review_queue.py
```

Порівняння **розділяє справжні конфлікти** даних і **очікувані / допустимі відмінності** (наприклад: `is_verified` True vs False між verified і auto; різні довгі `source_note`; наявність HTTP `source_url` лише в auto; збіг наборів тегів незалежно від порядку й регістру; збіг чисел `4`/`4.0`; легка нормалізація тексту без fuzzy-match). У зведенні рев’ю **`conflict_count`** рахує лише статус **`conflict`**; **`review_priority=high`** визначається саме ним. Поле **`source_url`** у auto можна використовувати як допомогу при рев’ю; джерело істини для значень полів лишається **manual seed**.

---

## MVP 0.6.4 (попередній етап) — коротко

- Автоімпорт з wiki.gg → fandom → limbusdeck у `identities_seed_auto.csv`; метадані в `identity_import_sources.csv`.
- Залежності: `requests`, `beautifulsoup4` (див. `requirements.txt`).

Останній зафіксований прогін POC імпорту (тестові `id_code`):  
`the_ring_pointillist_student_yi_sang`, `the_one_who_grips_faust`, `the_manager_of_la_manchaland_don_quixote`.

---

## Важливе попередження: не зливати автоматично

**Не виконувати автоматичне злиття** `identities_seed_auto.csv` у `identities_seed.csv` без явного рев’ю людиною. Перевірений seed лишається джерелом істини; MVP 0.6.5 лише допомагає знайти розбіжності й пріоритети для перевірки.

---

## Раніше заплановані дії для курсового seed

Після перегляду `identity_seed_comparison_report.csv` та `identity_seed_review_candidates.csv`:

- точково оновлювати **лише** `identities_seed.csv` вручну (за потреби покращувати імпортер у окремих майлстоунах);
- зберігати правило: auto-рядки — кандидати до перевірки, не автоматичне джерело правди.

Подальші майлстоуни на рівні рекомендаційної системи (окремо від seed pipeline) — у `README.md`.

---

## Історія майлстоунів (коротко)

Розширений журнал: **`CHANGELOG.md`**. Деталі pipeline і семантики полів: **`docs/data_pipeline.md`**.
