# Термінологія курсової роботи (українською)

| Термін | Пояснення |
|--------|-----------|
| **Identity (ідентичність)** | Ігрова «персона-форма» Sinners у Limbus Company з власним набором скілів, пасивів, опорів і тегів ефектів. У датасеті описується одним рядком CSV з ключем `id_code`. |
| **Sinner (грішник)** | Один із дванадцяти playable-персонажів (Yi Sang, Faust, Don Quixote тощо). На одного Sinner у команді зазвичай припадає одна активна Identity. |
| **E.G.O** | Окремий шар спорядження/механік з власними ефектами (awakening, corrosion). У проєкті — схема `ego_seed_template.csv` (15 колонок), дані ще не заповнені. |
| **Sin resource (ресурс гріха)** | Прив’язка скіла або пасива до типу гріха (Lust, Gluttony, Wrath тощо). У seed — поля `skill_*_sin`, вимоги пасивів у `source_note`. |
| **Build profile (профіль білду)** | Доменний шаблон цільової збірки (bleed, rupture, tremor, sinking, burn, poise, charge) з набором бажаних тегів, типів атак і механік. |
| **Status tag (тег статусу)** | Нормалізований ідентифікатор бойового статусу (bleed, rupture, tremor тощо) у полях `status_tags` або skill tags. |
| **Effect tag (тег ефекту)** | Токен у полях `skill_*_effect_tags`, `passive_tags`, `defense_skill_effect_tags`, що описує механіку скіла/пасива. |
| **Passive (пасив)** | Постійна або умовна здібність Identity в активній команді; у wiki — секція Combat Passive(s). |
| **Support passive (пасив підтримки)** | Пасив, активний лише коли Identity на bench/support slot (`support_slot_only`). |
| **Taxonomy (таксономія тегів)** | Словники `effect_tag_taxonomy.csv` (manual) та `effect_tag_taxonomy_auto.csv` з категоріями, аліасами та правилами аудиту. |
| **Audit priority (пріоритет аудиту)** | Агрегована ознака high / medium / low з `identity_effects_audit_summary.csv` для пріоритизації рев’ю. |
| **Quality tier (рівень якості)** | Класифікація ризику рядка: `verified_clean`, `unverified_high_risk` тощо — з `identity_dataset_final_report.csv`. |
| **Quality-aware recommender** | Рекомендаційний модуль MVP 0.7.0, що знижує вагу ненадійних полів і враховує `is_verified` та audit-метрики. |
| **Hybrid recommender (гібридний рекомендаційний підхід)** | Поєднання rule-based скорингу, доменних профілів і ознак якості даних без навченої нейромережі. |
| **Feature (ознака)** | Вхідний сигнал для скорингу: набір тегів, типи атак, гріхи, прапорці якості. |
| **Scoring (скоринг)** | Числова оцінка відповідності Identity профілю білду (`total_score` у демо-результатах). |
| **Explainability (пояснюваність)** | Текстове поле `explanation` у рекомендації з переліком збігів тегів і факторів якості. |
| **Pseudo-score** | Legacy-евристика в `src/simulator.py` для демо-команд із sample dataset; окремий контур від MVP 0.7.0. |
| **is_verified** | Прапорець ручної перевірки рядка seed; не означає повну семантичну валідацію всіх полів. |
| **UNKNOWN_FROM_SOURCE** | Маркер відсутності надійного значення поля після автоімпорту (зокрема `passive_tags`). |
