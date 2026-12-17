# Схема `identities_seed_template.csv`

## Для чого потрібен seed dataset

`seed dataset` — це контрольований стартовий набір перших перевірених записів, які поступово формують основу майбутнього реалістичного датасету.  
Він потрібен, щоб акуратно перейти від демонстраційних даних до перевірених записів із джерел.

## Важливе уточнення

Цей seed dataset **не замінює** поточний демонстраційний `data/raw/identities_sample.csv`.  
На етапі MVP 0.6.1 він є перехідним шаром між HTML/cache/parsing pipeline і майбутнім повним `processed dataset`.

## Опис колонок

- `id_code` — технічний унікальний код запису.
- `display_name` — читабельна назва Identity.
- `sinner` — ім'я персонажа.
- `faction` — фракція/належність.
- `archetype` — базовий архетип (наприклад, bleed, burn тощо).
- `hp` — запас здоров'я.
- `atk` — базовий показник атаки.
- `def` — базовий показник захисту.
- `speed_min` — мінімальна швидкість.
- `speed_max` — максимальна швидкість.
- `identity_level` — рівень Identity, для якого зафіксовано параметри.
- `uptie_tier` — рівень Uptie (наприклад, 3 або 4).
- `skill_1_name` / `skill_2_name` / `skill_3_name` — назви атакувальних скілів.
- `skill_1_attack_type` — тип атаки першого скіла.
- `skill_2_attack_type` — тип атаки другого скіла.
- `skill_3_attack_type` — тип атаки третього скіла.
- `skill_1_sin` — sin-тип першого скіла.
- `skill_2_sin` — sin-тип другого скіла.
- `skill_3_sin` — sin-тип третього скіла.
- `skill_*_base_power` — базова сила відповідного скіла.
- `skill_*_coin_power` — сила однієї монети.
- `skill_*_coin_count` — кількість монет у скілі.
- `skill_*_offense_level` — offense level для відповідного скіла.
- `skill_*_attack_weight` — attack weight для скіла.
- `skill_*_copies` — кількість копій цього скіла в skillset.
- `skill_*_unbreakable_coin_count` — кількість unbreakable coins у скілі.
- `skill_*_effect_tags` — короткі структуровані теги ефектів.
- `skill_*_effect_text_short` — стислий текстовий опис ефектів скіла.
- `defense_skill_name` — назва захисного скіла.
- `defense_skill_type` — тип захисту (наприклад, Block, Evade).
- `defense_skill_base_power` — базова сила defense skill.
- `defense_skill_coin_power` — сила монети defense skill.
- `defense_skill_level` — рівень захисного скіла.
- `defense_skill_attack_weight` — attack weight захисного скіла.
- `defense_skill_effect_tags` — теги ефектів захисного скіла.
- `defense_skill_effect_text_short` — короткий опис ефектів захисного скіла.
- `status_tags` — статусні теги.
- `passive_tags` — теги пасивок.
- `ego_focus` — ключові sin-ресурси для EGO.
- `source_url` — посилання на джерело.
- `source_note` — короткий коментар про джерело/особливості мапінгу.
- `is_verified` — чи пройшов запис ручну перевірку.

## Уточнення термінології: «Res» і опір шкоди

Правило для ручного та напівавтоматичного збору seed-даних з інтерфейсу гри:

- Якщо під назвою **пасива** або **support passive** поряд із іконкою гріха відображається **«Res»** (ресурсна вимога активації), трактувати це як **умову активації пасива**, а не як опір до шкоди. У текстових полях (`source_note` тощо) нормалізувати як **`X [Sin] owned`** — те саме поняття володіння sin-ресурсом, що й інші «owned»-вимоги в цьому проєкті.
- **Не** використовувати такий UI-маркер «Res» як джерело для полів **опору шкоди** (Slash / Pierce / Blunt).
- Значення **опору шкоди** брати **лише** з блоку **Resistances** на екрані підсумку (**Summary**), де явно перелічені модифікатори Slash / Pierce / Blunt; у seed зазвичай відображати окремо (наприклад у `source_note`: `Resistances: slash …; pierce …; blunt …`).

## Формат багатозначних полів

- `status_tags`: значення через `;`, приклад: `bleed;rupture`
- `passive_tags`: значення через `;`, приклад: `bleed_support;resource_gain`
- `ego_focus`: якщо значень декілька, теж через `;`, приклад: `gloom;pride`

## Поля перевірки джерела

- `source_url` — пряме посилання на сторінку/матеріал, звідки взято дані.
- `source_note` — короткий контекст: примітка, версія, вручну підтверджене поле тощо.
- `is_verified` — тільки `true` або `false`.

## Skill-level механіки

- `base_power` — стартова сила скіла до додавання внеску монет.
- `coin_power` — внесок кожної монети в потенційний clash/сумарну силу.
- `coin_count` — скільки монет має скіл.
- `offense_level` — параметр, що впливає на бойову ефективність у контексті clash.
- `attack_weight` — вага атаки (впливає на охоплення/мульти-таргет аспекти залежно від механіки).
- `skill_copies` — частота появи скіла в колоді Identity.
- `unbreakable_coin_count` — кількість unbreakable coins; окрема механіка, яку треба фіксувати окремим полем.
- `effect_tags` — структуровані теги для швидкого feature engineering.
- `effect_text_short` — коротка текстова примітка, щоб не втратити важливий контекст ефекту.

Для базової оцінки потенціалу clash можна обчислювати:

`max_clash = base_power + coin_power * coin_count`

Важливо: unbreakable coins — окрема механіка, що зустрічається не у всіх Identity/E.G.O.  
У першому seed-записі Yi Sang значення `unbreakable_coin_count = 0`, бо на наданих матеріалах ця механіка не зафіксована.

Поле `atk` зберігається як legacy/demo-сумісність, але воно **не є достатнім** для реалістичної моделі Limbus Company без skill-level параметрів.

