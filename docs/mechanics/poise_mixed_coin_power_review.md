# Звірка 19 змішаних умов Poise для Coin Power

Рядки в таблиці посилаються на [вихідний Poise JSONL](../../data/interim/poise_mechanics_candidates/run_20261121T134843Z_22bfeeb8/poise_candidates.jsonl). Нумерація починається з 1. У всіх 19 рядках джерело задає один бонус власнику навички, залежний від суми двох операндів. `On Use` належить блоку навички. У локальному HTML ці умови розміщені до пронумерованих блоків монет. Порядок зчитування Poise й статусу цілі, округлення масштабованого бонусу та вибір цілі за відсутності явного `main target` потребують ігрового підтвердження.

`†` позначає ймовірне прочитання як Potency за підказками статусів і окремими згадками `Count` в описах. Сама формула використовує назву статусу без одиниці. Ці одиниці залишаються невідомими для програмної проєкції. У стовпці «Межа» для фіксованого порога наведено величину одноразового бонусу.

| Рядок | Identity і навичка | Операнди суми | Поріг або крок | Межа Coin Power | Звірка Uptie IV |
|---:|---|---|---|---:|---|
| 87 | Cinq East Hong Lu — Take the Hit to the Last Blow, Please? | власний Poise† + Burn† на цілі | поріг 6 | +1 | Підтримано. Це S3; схожий рядок S2 дає Final Power. |
| 111 | Drifting Blade Ryōshū — Hey, Back Off | власний Poise† + Rupture† на цілі | крок 6 | +2 | Підтримано. |
| 113 | Drifting Blade Ryōshū — Engraved in Flesh and Bone | власний Poise† + Rupture† на цілі | крок 6 | +2 | Підтримано. |
| 116 | Drifting Blade Ryōshū — Aiding Strike | власний Poise† + Rupture† на цілі | крок 6 | +2 | Підтримано. Окремий бонус шкоди монети 4 не входить до цієї умови. |
| 176 | Si Gregor — Snake Fang | власний Poise† + Rupture† на цілі | крок 10 | +2 | Підтримано. |
| 178 | Si Gregor — Blindsiding Cleave | власний Poise† + Rupture† на цілі | крок 10 | +2 | Підтримано. |
| 185 | Si Rodion — Serpent Glint | власний Poise† + Rupture† на цілі | крок 10 | +2 | Підтримано. |
| 187 | Si Rodion — Snake Fang | власний Poise† + Rupture† на цілі | крок 10 | +2 | Підтримано. |
| 190 | Si Rodion — Serpent’s Mortal Flurry | власний Poise† + Rupture† на **головній цілі** | крок 10 | +2 | Підтримано. `main target` стосується Rupture. |
| 226 | LCD OSIR Ishmael — Lucent Rippling Flame | власний Poise† + Bleed† на цілі | крок 6 | +2 | Підтримано. Звірено базову навичку без префікса `Even the Balance`. |
| 263 | S Corp. Hong Lu — Constricting Ohra Bonds | власний Poise† + Bleed† на цілі | крок 6 | +2 | Підтримано. |
| 266 | S Corp. Hong Lu — Avulsion Slash | власний Poise† + Bleed† на цілі | крок 6 | +2 | Підтримано. Окрема монета має власний `On Use`. |
| 269 | S Corp. Hong Lu — Hunter’s Scouring | власний Poise† + Bleed† на цілі | крок 6 | +2 | Підтримано. |
| 277 | Shi Faust — Cleave | власний Poise† + Bleed† на цілі | поріг 4 | +1 | Підтримано в описі навички й таблиці її розвитку. |
| 283 | Shi Faust — Glimmering Bow | власний Poise† + Bleed† на цілі | крок 4 | +2 | Підтримано. |
| 369 | Lord of Hongyuan Hong Lu — I Wish to Open the Path | Rupture† на цілі + власний Poise† | поріг 6 | +1 | Підтримано. Ефект з’являється до IV та зберігається в актуальному описі. |
| 371 | Lord of Hongyuan Hong Lu — Tarnished Blood’s Absolute Cleaver of Ambitions | Rupture† на цілі + власний Poise† | крок 6 | +2 | Підтримано. |
| 374 | Lord of Hongyuan Hong Lu — Answer Me, Heishou Packs | Rupture† на цілі + власний Poise† | крок 4 | +3 | Підтримано. |
| 426 | Wedge Office Rep Outis — Sparking Spear | власна **Poise Potency** + **Tremor Potency** на цілі | крок 6 | `null` у звіті | Крок і +1 підтримано. Локальний текст, Great Limbus Library IV і основний блок wiki дають +2. Таблиця Uptie Changes wiki показує +5 та містить повторений операнд. |

У програмну проєкцію додано рядок 426. `status_sum_scaling` зберігає обидва операнди в одній умові. Локальне `max 2` залишається у вихідному тексті й кандидатному розборі, а `max_bonus=null` у командному звіті відображає стан перевірки. [Реєстр числових доказів](../../data/interim/identity_target_evidence/poise_coin_power_mixed_2026-12-01.json)

Джерела звірки — [Cinq Hong Lu](https://limbuscompany.wiki.gg/wiki/Cinq_Assoc._East_Section_3_Hong_Lu#Uptie), [Drifting Blade Ryōshū](https://limbuscompany.wiki.gg/wiki/Drifting_Blade_of_Hongyuan_Ry%C5%8Dsh%C5%AB#Uptie_Changes), [Si Gregor](https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Si_Branch_Gregor#Uptie_Changes), [Si Rodion](https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Si_Branch_Rodion#Uptie_Changes), [LCD OSIR Ishmael](https://limbuscompany.wiki.gg/wiki/LCD_OSIR_Team_Ishmael#Uptie_Changes), [S Corp. Hong Lu](https://limbuscompany.wiki.gg/wiki/S_Corp._Ch%27unokkun_Hong_Lu#Uptie_Changes), [Shi Faust](https://limbuscompany.wiki.gg/wiki/Shi_Assoc._East_Section_3_Faust#Uptie_Changes), [Lord of Hongyuan Hong Lu](https://limbuscompany.wiki.gg/wiki/The_Lord_of_Hongyuan_Hong_Lu#Uptie_Changes), [Wedge Outis на wiki.gg](https://limbuscompany.wiki.gg/wiki/Wedge_Office_Rep_Outis), [Wedge Outis у Great Limbus Library](https://gll-fun.com/limbus/en/identities/id_193/).
