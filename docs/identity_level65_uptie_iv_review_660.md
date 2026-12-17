# №660. Перевірка трьох Identity для Level 65 / Uptie IV

**Дата звірки:** 23.11.2026. Вибірка охоплює Blade Lineage Mentor Meursault, Blade Lineage Salsu Faust і LCB Sinner Ryōshū. Для кожної Identity підтверджено склад трьох атакувальних навичок і параметри для оцінювача Sin. Докази окремих дій із Poise достатні для контрольних сценаріїв з явно заданими подіями. Для повного бойового профілю бракує звірки рівнів захисних навичок, порядку ефектів і умов пасивок.

## Джерела та відповідність записів

- Пілот зберігає URL, дату збору, SHA-256 HTML і JSON, `source_slug`, локальний `id_code`, початкове значення або точний шлях до повного оригінального тексту. Усі три HTML повторно розібрано через `parse_identity_html()`. Ідентифікатори джерела, метадані, навички й пасивки збіглися зі staging. Збіг засвідчує походження даних. Усі три локальні JSON мають `target_standard_verified_by_page=false`. [Реєстр №660](../data/interim/identity_target_evidence/pilot_660.json), [парсер LimbusDeck](../src/data_import/limbusdeck_parser.py).
- Два записи Blade Lineage мають точний збіг `id_code`. `lcb-sinner-ryoshu` має перевірений раніше alias до `lcb_sinner_ry_sh`. У числовому staging є 36 рядків для цих трьох Identity. Усі посилаються на відповідні SHA. У чинному реєстрі числових конфліктів для вибірки немає рядків. Нижче наведено розбіжності в інших полях. [Мапінг Identity](../data/interim/limbusdeck_identity_mapping_registry.csv), [числовий staging](../data/interim/limbusdeck_identity_numeric_staging/identity_numeric_review_20261121T122657327108Z.csv), [реєстр конфліктів](../data/interim/identity_conflict_evidence/identity_conflict_evidence_20261121T125042589058Z.csv).
- Project Moon підтверджує назви двох Identity Blade Lineage, історичні виправлення пасивок Meursault у версії 1.38.1 та збільшення ліміту до Level 65 у Season 8 після Chapter 9. Для конкретних чисел застосовано панелі навичок і таблиці Uptie Changes на wiki.gg та сторінки з явним заголовком `HP at level 65` і рядами Uptie на LimbusCompany.Tools. Пряме відкриття трьох сторінок wiki.gg повертало HTTP 403. Для звірки використано індексовані розділи самих сторінок і доступні сторінки другого джерела. Виконання ефектів у клієнті лишається предметом окремої перевірки. [Випуск Identity](https://lcna.whosmalikx.com/notices/195/), [виправлення Project Moon](https://store.steampowered.com/news/app/1973530/view/4184477292923440737), [ліміт Season 8](https://lcna.whosmalikx.com/notices/2026-09-16-guide-on-season-8-punctum/).

## Покриття доказами

Поле має `verified_target`, коли доказ установлює його значення для потрібної осі. HP і Defense Level потребують Level 65, Speed і параметри розвитку навички потребують Uptie IV. Для Offense Level атак зафіксовано обидві осі. Назва, Sinner і перевірений локальний ідентифікатор мають власну область `identity`. `candidate` зберігає повні локальні тексти, з яких перевірено лише окремі фрагменти. `conflict` зберігає розбіжність, `unknown` залишає `null`. `is_verified=false` для всіх трьох Identity. [Реєстр полів](../data/interim/identity_target_evidence/pilot_660.json).

| Identity | `verified_target` | `candidate` | `conflict` | `unknown` |
| --- | ---: | ---: | ---: | ---: |
| Blade Lineage Mentor Meursault | 67 | 8 | 1 | 3 |
| Blade Lineage Salsu Faust | 55 | 6 | 1 | 3 |
| LCB Sinner Ryōshū | 51 | 5 | 2 | 3 |

У таблиці нижче наведено HP, Speed, Defense Level і S1–S3. Для навичок порядок значень такий: Sin, Attack Type, Base, підписаний Coin Power, кількість монет, кількість копій, Offense Level. Окреме поле `atk` у seed порожнє. Для трьох записів джерела наводять Offense Level за навичкою.

| Identity | HP / Speed / Defense Level | S1 | S2 | S3 | Докази |
| --- | --- | --- | --- | --- | --- |
| Blade Lineage Mentor Meursault | 259 / 4–6 / 68 | Pride Slash, 3 / +4 / 2 / 3 / 68 | Pride Slash, 3 / +5 / 3 / 2 / 68 | Wrath Slash, 20 / −8 / 1 / 1 / 65 | [wiki.gg](https://limbuscompany.wiki.gg/wiki/Blade_Lineage_Mentor_Meursault), [Level 65](https://www.limbuscompany.tools/identities/blade-lineage-mentor-meursault) |
| Blade Lineage Salsu Faust | 239 / 3–8 / 63 | Sloth Slash, 3 / +2 / 3 / 3 / 67 | Pride Pierce, 4 / +6 / 2 / 2 / 67 | Gloom Slash, 5 / +6 / 2 / 1 / 67 | [wiki.gg](https://limbuscompany.wiki.gg/wiki/Blade_Lineage_Salsu_Faust), [Level 65](https://www.limbuscompany.tools/identities/blade-lineage-salsu-faust) |
| LCB Sinner Ryōshū | 214 / 3–6 / 61 | Gluttony Slash, 4 / +7 / 1 / 3 / 67 | Lust Slash, 4 / +5 / 2 / 2 / 67 | Pride Slash, 5 / +3 / 3 / 1 / 67 | [wiki.gg](https://limbuscompany.wiki.gg/wiki/LCB_Sinner_Ry%C5%8Dsh%C5%AB), [Level 65](https://www.limbuscompany.tools/identities/lcb-sinner-ryoshu) |

У seed обидва Blade Lineage записи мають Level 60 і невідомий Uptie. У Meursault старі HP / Defense Level дорівнюють 246 / 63, у Faust — 226 / 58. Розбіжності з таблицею вище розглянуто в контексті різних рівнів. Поле `clash_calculator_alv` звірено з явним записом Offense Level 65 плюс модифікатор на панелях навичок. Арифметика посилання LimbusDeck сама по собі рівень знімка не встановлює. [Поточний seed](../data/interim/identities_seed.csv), [спостереження за полями](../data/interim/identity_target_evidence/pilot_660.json).

### Blade Lineage Mentor Meursault

- На Uptie IV `Draw of the Sword` дає +2 Poise Count при використанні й по 1 Poise Potency при влучанні кожною монетою. Поріг 5 Poise для +1 Coin Power є ознакою IV. `Acupuncture` дає +3 Count при використанні, у III було +2. `Yield My Flesh` дає 5 Potency після перемоги у Clash. Після програшу у Clash і отримання удару активується `To Claim Their Bones`. Пілот зберігає його як умовний компонент. У IV його Coin Power +4, у III +3. Звичайний Counter `Overthrow` має власний запис із 2 Potency при влучанні. [Навички та Uptie Changes](https://limbuscompany.wiki.gg/wiki/Blade_Lineage_Mentor_Meursault).
- `In Memoriam` посилює власне отримання Potency і Count від своїх навичок або монет після втрати 3 або 5 інших Blade Lineage союзників. `Swordplay of the Homeland` у бою вимагає 3 Pride Res і передає Potency та Count двом іншим Blade Lineage союзникам за умови власного отримання Poise від навички або монети. Гілка з шістьма Blade Lineage змінює обидва числа. Однойменна Support Passive вимагає **5 Pride Owned**. У чинному CSV для неї стоїть **3 Pride Res**, що збігається з вимогою Combat Passive. Цей імпортований запис має `conflict`. [Пасивки за Uptie](https://www.limbuscompany.tools/identities/blade-lineage-mentor-meursault#passives), [локальні вимоги Support](../data/interim/support_requirements_merged.csv).

### Blade Lineage Salsu Faust

- `Moonlit Blade Dance` і `Acupuncture` дають +2 Count при використанні. У S1 друга монета дає 1 Potency при Heads Hit. У S2 перша монета дає ще +2 Count при On Hit. S3 після Clash Win споживає половину власного Count та дає відповідну Potency до 10. Округлення непарного Count і послідовність подій потребують перевірки. `Redirect` у IV має Gloom і межу бонусу Final Power **5** проти **3** у III. Окремий рівень цього Guard лишається спірним. Wiki.gg показує **65 (65+0)**, LimbusCompany.Tools показує **63**. [Навички та Uptie Changes](https://limbuscompany.wiki.gg/wiki/Blade_Lineage_Salsu_Faust), [панель Redirect](https://www.limbuscompany.tools/identities/blade-lineage-salsu-faust#defense).
- `Sanguine Plum Blossoms` і `Lingering Bladepoint` вимагають 4 Pride Owned. У тексті Combat Passive IV біля заміни Red Plum Blossom на Defense Level Down зазначено ліміт 6 спрацьовувань. Період скидання лишається невідомим. Support Passive накладає 1 Defense Level Down за критичного влучання Slash навичкою першого за Deployment Order союзника, до 3 разів на ціль за хід. [Пасивки за Uptie](https://www.limbuscompany.tools/identities/blade-lineage-salsu-faust#passives), [wiki.gg](https://limbuscompany.wiki.gg/wiki/Blade_Lineage_Salsu_Faust#Uptie_Changes).

### LCB Sinner Ryōshū

- Відмітні зміни IV охоплюють Base Power `Paint` **3 → 4**, Coin Power `Splatter` **+4 → +5**, Coin Power `Brushstroke` **+2 → +3** і Gluttony для `Evade`. `Paint` дає 2 Potency наступного ходу при влучанні першою монетою. `Brushstroke` додає такий ефект на другій монеті в IV. У HTML `Splatter` описано **+30%** шкоди на кожній із двох монет, якщо ціль уже отримувала шкоду цього ходу. Поточний парсер повернув `effects_text=""`. Тест локалізує пропуск у картці без badges. Повний текст у JSON має `conflict`, а окремий параметр +30% підтверджено HTML і карткою IV. [HTML LimbusDeck](../data/external/limbusdeck/html/lcb-sinner-ryoshu.html), [Uptie Changes](https://limbuscompany.wiki.gg/wiki/LCB_Sinner_Ry%C5%8Dsh%C5%AB#Uptie_Changes).
- У seed значення `def` дорівнює **`3~6`** і збігається з форматом Speed. Defense Level самої Identity для Level 65 становить **61**. Рівень `Evade` має окремий `conflict`: wiki.gg показує **63 (65−2)**, LimbusCompany.Tools показує **59**. `Indiscriminate Art` і `Hustle` вимагають 3 Gluttony Res. `Hustle` діє на одного союзника з найменшим Max HP. Правило вибору між рівними Max HP ще потребує перевірки. [Seed](../data/interim/identities_seed.csv), [wiki.gg](https://limbuscompany.wiki.gg/wiki/LCB_Sinner_Ry%C5%8Dsh%C5%AB), [Level 65, Evade та пасивки](https://www.limbuscompany.tools/identities/lcb-sinner-ryoshu).

## Повторне використання і масштабування

Пілот повторно використовує форму №658 `sources` → `records` → `fields`, фіксацію SHA та збереження позацільових спостережень. Ціль для Identity має дві незалежні осі. Поточний резолвер E.G.O прив’язаний до одного `TARGET_THREADSPIN`, конкретного парсера, шляхів staging і правила порівняння локальних значень. Цю логіку доцільно залишити у власному модулі, поки для Identity потрібні окремі правила області поля, старих джерел і пропусків екстракції. Реєстр №660 є вхідними даними пілота без нового резолвера. Тест повторно використовує публічний E.G.O-завантажувач, наявний Identity-парсер і ключі двадцяти компонентів staging. Майбутнє читання wiki.gg може використовувати наявний `_select_uptie4_panel()` для явно позначених панелей. [Підхід E.G.O](../src/data_import/ego_threadspin_evidence.py), [вибір Uptie IV](../scripts/import_identities_from_web.py), [перевірка пілота](../tests/test_identity_target_evidence.py).

Підтверджені Sin affinity і copies пройшли через `estimate_identity_sin_distribution()`. Очікуваний склад колоди Meursault — Pride 5, Wrath 1. Для Faust — Sloth 3, Pride 2, Gloom 1. Для Ryōshū — Gluttony 3, Lust 2, Pride 1. Це придатні входи для оцінки складу колоди. Бойова доступність ресурсів, Resonance та активація пасивок залежать від конкретних виборів і стану. Poise-параметри можна передавати в окремі контрольні сценарії з явними тригерами. `adapt_poise_candidate()` дає кандидати `MechanicEffect` зі знятим підтвердженням стандарту й семантики. Перевірка походження в пілоті не підвищує статуси цих об’єктів. [Sin estimator](../src/recommender/sin_resource_estimator.py), [Poise adapter](../src/mechanics/poise_candidate_adapter.py).

У поточному мапінгу **175** записів `mapped` і **20** `unmatched_review`. Для зіставлених записів можна повторити зв’язування за slug, `id_code`, SHA і ключем компонента. Неоднозначні записи потребують розв’язання перед звіркою значень. Для механічного рекомендатору відкритими залишаються панелі Level 65 / Uptie IV у клієнті для спірних захисних рівнів, добуті з повного тексту атомарні правила, порядок ефектів, округлення й вибір цілей, а також контекстні параметри для перевірки активації пасивок. Історичні рядки Level 60 лишаються окремими спостереженнями. [Реєстр мапінгу](../data/interim/limbusdeck_identity_mapping_registry.csv).

## Підрахунок E.G.O у №658–659

Тест відтворює **13** полів із числом або однозначним значенням IV у діагностиці та **9** полів у `verified_only`. Решта чотири мають `local_value_differs_from_iv`: вимога Resonance і тип монети Corrosion у 9:2 Faust, тип монети Awakening і Burn Potency Corrosion у 4th Match Flame Rodion. Для кожного є значення зовнішнього IV і відмінне локальне значення. Режим `verified_only` виключає всі чотири за статусом `conflict`. [Реєстр №658](../data/interim/ego_threadspin_evidence/pilot_658.json), [відтворення підрахунку](../tests/test_identity_target_evidence.py).

## Відтворення

```powershell
.venv/Scripts/python.exe -B -X utf8 -m pytest -p no:cacheprovider tests/test_identity_target_evidence.py -q
```

Пілот перевіряє SHA, локальні значення та джерельні фрагменти, однозначність трьох ключів, умови `verified_target`, пропуск `Splatter`, межі використання Poise/Sin і поведінку №658–659. Цільовий набір із тестами Identity, Poise, Sin та E.G.O дав **134 passed**. Повна регресія `pytest tests` дала **575 passed**. Обидва запуски з тестами, які записують тимчасові файли, використовували окремий каталог через `--basetemp`.
