Проєкт: магістерська дипломна робота — рекомендаційна система формування команд у Limbus Company із використанням машинного навчання.

Мета: рекомендувати команди з 7 активних Identity та 5 персонажів підтримки з урахуванням загальної механічної синергії Identity, E.G.O. і пасивних здібностей. Не оптимізувати команди під конкретних противників.

Затверджена послідовність:
I. Специфікація ігрових механік, формул та джерел.
II. Повні перевірені датасети Identity, E.G.O. і пасивок із provenance та явними невідомими значеннями.
III. Відтворювані бойові розрахунки і модель механічної сумісності.
IV. Рекомендаційний алгоритм на обґрунтованих механіках. Старий евристичний Score використовувати лише як baseline.
V. ML на змістовних ознаках та незалежних оцінках із чесною валідацією.
VI. API та вебзастосунок.
VII. Тестування, документація та захист.

Обов'язкові правила:
1. Спочатку фундамент даних, потім формули й алгоритми, потім інтерфейс.
2. Не вигадувати ігрових чисел, формул, ефектів чи джерел.
3. Відокремлювати підтверджені дані від припущень і невідомих значень.
4. Не замінювати невідомі значення довільними нулями або середніми без явного обґрунтування.
5. Не підміняти механічну синергію довільним загальним евристичним рейтингом.
6. Не змінювати затверджений план без явної згоди користувача.
7. Перед великими змінами аналізувати наявну реалізацію, пропонувати план і чекати погодження.
8. Зберігати зворотну сумісність та запускати відповідні тести після змін.
9. Не видаляти дані, тести чи функції без явного дозволу.
10. Не заявляти, що функціональність працює, якщо це не підтверджено тестами або перевіркою.
11. Стандартизація: Identity Level 65, Uptie IV; E.G.O. Threadspin IV.
12. Не змінювати кількість активних і резервних персонажів без погодження.

---

# AGENTS.md — LimbusDiploma (Codex / coding agents)

**Version:** 2026-12-02, revision 2 — owner-approved clarification of source standards and mechanics completeness.  
**Applies to:** the working repository `LimbusDiploma/main/` and its subdirectories.  
**Working language:** Ukrainian for human-facing communication and project explanations; preserve Python names, game terminology, source quotations, JSON keys, URLs, and paths as-is.

> **Primary rule:** trustworthy data and documented mechanics → reproducible calculations → explainable recommendation algorithm → independently evaluated ML → API/UI → diploma and defense. Do not fill gaps with invented game values, rules, scores, or verification claims.

## 1. Product mission and immutable scope

Build a **web-oriented, ML-supported Limbus Company team/build recommendation system**. The core is **automatic, explainable team composition**, not a LimbusDeck clone, an encyclopedia alone, or a generic tag-matching scorer.

- **Team configuration:** **7 active Identity + 5 support Sinners**; recommend compatible **E.G.O**. Enforce one active Identity per Sinner, protect explicitly fixed picks, and respect supported eligibility constraints. Do not treat an arbitrary 5-/6-member legacy ML sample as a verified 7+5 sample.
- **Purpose:** recommend complementary mechanics **across the entire team**: who generates status Potency/Count, who maintains it, who consumes or benefits from it, who supplies Sin resources, what E.G.O and Combat/Support Passive conditions are plausible, and what constraints or substitutions matter.
- **Scope:** **general team synergy**, **not optimization against a specific enemy**. Enemy-, clash-, turn-, or RNG-dependent effects must remain conditional and must not be described as guaranteed.
- **Main outputs:** build/recommendation, team analysis, concrete explanation citing underlying skills/effects and uncertainty, candidate substitutes, and data-quality warnings.
- **Additional product feature:** a connected, useful Identity/E.G.O/mechanics catalog with art/icons and short understandable explanations. Collect asset metadata from existing snapshots when practical; design the UI **after** the data/mechanics foundation. Draw inspiration from LimbusDeck usability, **do not duplicate its interface, code, or visual design**.
- **Academic requirement:** ML must be real, independently tested, and compared with meaningful baselines. A weak or negative result must be reported honestly.

## 2. Authoritative project decisions and documents

Use the following documents as **complementary references** if they have actually been placed in the repository or provided in the current work context. Their being attached in a ChatGPT Project does **not** mean Codex can read them from the local filesystem.

1. `LimbusDiploma_PROJECT_MASTER_PLAN.md` — main charter: stages I–VII, acceptance checkpoints KT-1…KT-8, roadmap and constraints.
2. `LimbusDiploma_WORKFLOW_AND_DATA_STANDARD_ADDENDUM_2026-11-18.md` — target game standards, Windows/VS Code/PowerShell workflow and safety rules.
3. `LimbusDiploma_ARCHIVE_AUDIT_AND_PROJECT_STATE_2026-11-21.md` — **historical archive snapshot**, not current live repo state.
4. `LimbusDiploma_PRODUCT_VISION_CATALOG_ASSETS_AND_RECOMMENDER_2026-11-21.md` — core recommender, optional catalog, provenance of visual assets and explanations.
5. `LimbusDiploma_IDENTITY_MECHANICS_PROGRESS_AND_EFFECT_SCHEMA_2026-11-21.md` — confirmed local logs for steps 597–626 and design rationale for `MechanicEffect`; **its descriptions of steps after 626 may be outdated**.
6. `LimbusDiploma_PROJECT_CONTEXT_AND_SOURCE_PRIORITY_RULES.md` — approved source priority and project context.
7. `LimbusDiploma_WORKFLOW.md` — mandatory development workflow: bounded tasks, acceptance criteria, anti-loop rules and coordination between owner, ChatGPT and Codex.

**Priority in conflicts:** latest explicit user decision > verified current repository state and recent execution logs (for implementation facts) > master plan and approved addenda (for requirements) > historical audit snapshots > agent assumptions. Do **not** silently rewrite the plan or treat an old document's proposed next step as the current step.

If a referenced document is missing locally, state that it is missing; do not pretend to have opened it. The key mandatory rules are restated here so the agent can act conservatively without it.

**Owner decision, 2026-12-02:** §4.1 and §4.2 below supersede earlier requirements to demand an explicit upgrade label or repeat level/tier checks for every component of an established full/max-upgrade source view. The target standards, historical evidence, and all unrelated approved requirements remain unchanged. Do not treat outdated instructions in the November addendum or historical audit as a reason to reopen this resolved policy. Report actual new contradictions rather than re-debating this decision.

## 3. Stages and acceptance gates: do not declare victory early

- **I / KT-1: mechanics registry and sources.** Trace each game rule/formula to evidence, variables, preconditions, exceptions, version and tests. Extend existing `docs/mechanics_registry.md` / `docs/mechanics/` when appropriate; do not start a parallel registry for no reason.
- **II / KT-2: Identity data.** Complete and verify critical skill/base/coin/count/attack-weight/status/passive fields, lineage and game standard. Resolve conflicts explicitly; never silently merge candidate data into verified seed.
- **II / KT-3: E.G.O and Support Passive.** Collect Awakening, possible alternative skills, optional Corrosion, costs, SP, resistances, passives, effect semantics and evidence. An E.G.O index is not a full verified E.G.O dataset.
- **III / KT-4: mechanical model.** Reproducible, documented mechanics, status/resource/condition interactions and testable outputs. Unknown combat context remains unknown.
- **IV / KT-5: recommender.** Valid 7+5+E.G.O compositions; mechanically explainable selection, constraints and substitutions. Existing combinatorial search can remain a candidate generator/baseline.
- **V / KT-6: ML.** Human/independent labels, meaningful features, leakage-safe grouped validation, honest comparison and usefulness assessment.
- **VI / KT-7: web/API.** Connect the real recommendation/explanation model with the catalog and user-friendly builder.
- **VII / KT-8: evaluation, documentation, defense.** Reproducible tests, experiments, limitations, diploma and demo.

**Current strategic priority (owner decision, 2026-12-02): KT-1 first.** Finish the fundamental mechanics registry for the agreed scope, then return to comprehensive Identity/E.G.O component processing (KT-2/KT-3), mechanical synergy and later gates. Existing later-stage prototypes are preserved, but their existence does not satisfy the gates. Use the current roadmap, registry documentation and recent execution logs for live progress; this file is a working policy, not a live numerical audit. Do not close KT-1 or move past its remaining limitations without owner acceptance. Prioritize a defensible functioning diploma product; avoid optional UI polishing and full combat simulation.

## 4. Game standards, data quality and sources

**Target configurations** (requirements, NOT claims about the existing data):

- Identity: **level 65, Uptie IV**.
- Combat E.G.O: **Threadspin IV**.
- Identity Uptie and E.G.O Threadspin are different upgrade systems.

Rules:

1. Distinguish **`source_standard`** (shown or established by source evidence or an applicable documented source convention), **`target_standard`**, and **`target_standard_verified`**. Apply the owner-approved recognition policy in §4.1. Do not require an explicit level/tier label on each skill, coin or passive when its parent source view already establishes the standard. Arithmetic consistency alone is not proof of an upgrade tier.
2. Preserve **original text, original HTML/JSON when available, entity/component IDs, URL, collection date/version, snapshot hash when actually computed, extraction method, evidence, and review status**.
3. Keep evidence stages separate: `raw/snapshot` → `staging/extracted_candidate` → `reviewed/verified` → derived mechanics/recommendations. Use separate explicit flags for extraction, semantic verification, independent source check and target-standard verification. **`parsed_candidate` is not `verified`.**
4. Missing/ambiguous = `None` / `null` / explicit unknown status; never replace with `0`, averages, guessed skill values or invented links. `0` is valid only when evidenced as a true numeric zero.
5. When sources disagree, record a **conflict and review decision** with evidence. Do not choose whichever value makes a formula work.
6. **LimbusDeck**: primary technical source of structured game data and full component descriptions, including saved snapshots, embedded keys, tooltips and visual metadata. Use its established full/max-upgrade views under §4.1. An unexamined, truncated or conflicting record is not automatically verified. Use official/in-game information and targeted cross-checks (e.g. wiki.gg) for unclear rules and critical discrepancies, not repetitive checks of already-established source conventions. Do not duplicate a full wiki as a prerequisite.
7. Do not silently drop alternative/defense skills, passive requirements, E.G.O without Corrosion, unresolved Identity mappings, or components with missing text.
8. Skills mentioning `Poise`/`Bleed` etc. are **not** necessarily status suppliers; distinguish applications, Potency, Count, gain amplification, consumption, conditional damage, thresholds, recipients and triggers.

### 4.1. Data Standard Recognition — binding owner clarification (2026-12-02)

**Identity Level 65 / Uptie IV and E.G.O Threadspin IV remain the target.** The following recognition policy is mandatory; it replaces the earlier blanket requirement for a literal upgrade label on each record.

- **Identity / Uptie IV:** use the full, maximally upgraded Identity view in LimbusDeck or the highest-upgrade skill view on wiki.gg. The owner accepts complete max-upgrade descriptions with the fourth-tier numerical improvements and additional effects as Uptie IV. Where tier selection is available, select IV; where it is not, use the established full/max-upgrade view. The presence of three ordinary skills or passives alone is not sufficient to distinguish Uptie III from IV; use the actual maximum-upgrade description or its established source convention, not merely the number of components.
- **E.G.O / Threadspin IV:** use the full, maximally upgraded E.G.O view, including all applicable Awakening, Corrosion, Passive and additional effects. Where tier selection is available, select IV; otherwise apply the established maximum-upgrade source convention. Do not require Corrosion or another component that the particular E.G.O does not have.
- **Level 65:** use explicit source levels, the selected level in the source view, or directly attributable displayed statistics (e.g. Offense Level `67 (65+2)` identifies level 65 as the base in that display). If a documented level-65 view is used consistently, inherit that level for its records. Do not use a level-60 video to overwrite level-65 catalog values. Keep observed combat level separate from the target catalog level.
- **Establish once, reuse:** document the source/view, applicable version or snapshot scope, evidence or owner-approved convention, and recognition method in existing provenance/documentation. Use the convention for all matching full views and inherit the standard from a parent entity/view into its components. Reuse existing evidence; do not repeat the same wiki/client comparison for each coin, passive, Identity or E.G.O. The convention is limited to the established source format; it is not independent in-game verification of every record.
- **Exceptions only:** reopen recognition for a concrete inconsistency, explicitly different tier/level, truncated/mixed view, changed source format/version affecting the convention, or missing material component. Do not assign missing component text or numerical values merely because the parent standard is established. Report and resolve the specific exception; keep unaffected records usable. Do not relabel an entire catalog blindly or rewrite protected historical snapshots.
- **Evidence semantics:** a standard established by the approved source convention is sufficient for the corresponding source-standard recognition within its documented scope. Preserve the method and provenance in the existing representation; do not mislabel convention-based recognition as a direct observation or an independent game check. Adapt existing validation locally if it rejects this allowed method solely because no literal tier label is present. Never fabricate verification flags or invent a new evidence system merely for this purpose.

### 4.2. Mechanics completeness — independent dimensions and acceptance

Do not conflate the completeness of a general game rule with an entity's level/upgrade standard or observation of the rule in an actual battle. Track the following dimensions separately using the existing contract and readiness profile:

| Dimension | Meaning |
|---|---|
| Structural completeness | All applicable rules material to the agreed recommendation scope are represented machine-readably. |
| Source/semantic confidence | The encoded meaning agrees with the source; ambiguous or unsupported clauses are explicitly marked. |
| Programmatic support | The program can retrieve and use the rule or evaluate it with supplied inputs; a text link or recognized name alone is not implementation. |
| Source standard | The applicable Identity/E.G.O view corresponds to the required level/upgrade under §4.1; this is not a prerequisite for defining a general status rule. |
| Battle observation | Whether actual execution was observed and what it demonstrates; this is separate from the definition and does not imply universal activation. |

For each mechanic, determine its **applicable** operations, triggers, prerequisites, operands/units, recipient/owner, scope, caps, lifecycle, dependencies, consequences and material exceptions. Use formulas only when the mechanic requires them and a source supports them; a conditional or discrete operation is a valid complete rule. Preserve original text and evidence. Separate `unknown` (missing necessary knowledge), `not_applicable` (irrelevant field), and runtime inputs (known dependency, value supplied by a specific state). Unknown current HP, SP, stock, coin outcome or enemy resistance is not a missing definition when the dependency itself is specified.

A definition is fully structured **within the agreed scope** when all material applicable rules have a machine-readable representation, adequate source support and relevant programmatic handling. Do not require arbitrary fields, numerical formulas for non-numerical mechanics, a video for every unambiguous description, or confirmation of an entity's Uptie/Threadspin for a general status rule. Keep independent game verification distinct and report its limits. Do not mark a definition complete merely because one rule, icon, source key or numerical field exists. Do not require the model to simulate every game event or invent enemy states.

If a mechanic remains partial, state the **specific missing rule or implementation**, such as an unknown unit, trigger, target, cap, conversion, ordering with material consequences, unsupported operation, source conflict or missing text. Generic “Uptie IV not confirmed” or “not observed in battle” is not a valid reason for a general rule to remain structurally incomplete. If an applicable rule remains unknown, keep the limitation visible; do not downgrade a complete general rule because a separate component record is incomplete.

Ensure readiness classification actually supports transition from text/partial to complete when the applicable criteria are met. Verify with real source-backed examples and negative/unknown cases; do not simply remove criteria to inflate counts. Report the number of complete, partial and text-only definitions separately from source confidence and executable support. Do not change the agreed KT-1 acceptance scope without the owner.

### 4.3. Protected data and derived outputs

**Protected paths / assets:** never mutate, overwrite, truncate, or automatically merge without an explicit approved task and safety plan:

- `data/interim/identities_seed.csv`, `data/interim/ego_seed.csv` and existing verified/curated datasets;
- `data/external/limbusdeck/limbusdeck_ego_raw.csv` and raw HTML/JSON snapshots;
- existing versioned `data/interim/**/run_*/` staging outputs and audit logs;
- the protected Support Passive holdout and human labeling/validation data;
- `src/recommender/combinatorial_optimizer.py` and other established recommender implementation modules;
- Git history, unrelated files, `.venv` and `alternative/`.

For new derived datasets: use an **additive, reproducible staging run**, separate output path, deterministic keys wherever possible, audit counts and provenance; do not overwrite prior runs. Avoid proliferation of redundant one-off scripts and duplicate audits.

## 5. Shared mechanical model: `MechanicEffect`

Reuse the actual current code in `src/mechanics/effect_contract.py` and `src/mechanics/poise_candidate_adapter.py`; inspect it before changing anything. The contract is already implemented and has been locally tested. Independent game verification varies by rule and must not be inferred from the presence of the contract.

Separate concepts:

- `MechanicEffect`: one identified candidate/verified atomic action with `effect_id`, `source_component_key`, entity type, original `source_text`, provenance, mechanic, effect kind, recipient, selection, numbers, trigger, conditions and independent verification statuses.
- `MechanicRule`: the **source-backed game rule/formula**. Never derive it as a supposedly verified rule from a regex label.
- `SkillRelation`: conditional connection between skills, e.g. **Yield My Flesh → To Claim Their Bones**; do not invent a fourth ordinary attack skill.
- `SourceEvidence`, `VisualAsset`, `ShortExplanation`: provenance, visual resources, and human summary respectively; not substitutes for mechanics.

In particular:

- One text fragment may contain **multiple atomic actions**; one candidate fragment does not prove one final effect. Preserve a stable relation to the original clause when splitting it.
- `effect_type=unknown` and `recipient=unknown` are acceptable while unresolved; a partial role/target matcher must not silently certify a complete interpretation.
- **Poise Potency and Poise Count are different values.** `apply` vs `gain_amplification` vs self-gain-on-ally-event are different mechanics.
- `trigger` (`on_use`, `on_crit`, etc.), **activation prerequisites**, target count/selector, faction bonuses, chance, and per-period limits are distinct. A parsed resource requirement does **not** mean all passive conditions were parsed.
- `Res` and `Owned` have different activation requirements. `max N times` is an activation cap; the **reset scope is unknown** until verified. It should not be treated as if it were an activation prerequisite or a universal per-turn cap.
- An interim encoded selector such as `no_poise_or_least:count:2` is **candidate data**, not an endorsed permanent schema; prefer typed fields at the appropriate architecture step, with migration and tests.
- For any uncertain source, do not infer guarantees about recipient, activation or value from the mere presence of words. Source labels and flattened HTML may be ambiguous, especially coin indices.

**Do not begin designing an entirely new independent schema per status, Identity or E.G.O.** Extend the shared, testable representation in controlled increments and ground rules in evidence.

## 6. Historical local progress snapshot (NOT live repo truth)

The following was confirmed by user-provided logs on **2026-11-21**, and must be checked against the working tree before subsequent Codex tasks:

- 195 harvested candidate Identity JSON, 175 mapped and 20 unmatched, 22 candidate conflicts requiring review; **not** 195 verified Identity.
- 585 main skill rows, 1317 Identity components, 4553 textual clause candidates, 446 whole-word Poise candidates.
- E.G.O: 117-entry technical catalog/staging, 12 without Corrosion in harvested dataset; **Threadspin IV not independently verified**. Do not re-scrape 117 entries without a reason.
- Poise staging: `data/interim/poise_mechanics_candidates/run_20261121T134843Z_22bfeeb8/poise_candidates.jsonl`.
- Converted mechanic-effect staging: `data/interim/mechanic_effects_staging/run_20261121T135732Z_08d4cf5f/mechanic_effects.jsonl` — **446 candidate records, 446 unique IDs**; `unknown` effect type for **430**, `apply` 13, `gain_amplification` 2, `gain` 1. This is **not** 446 mechanically verified effects and has not been automatically regenerated after later code changes.
- Contract/adapter tests: `tests/test_mechanic_effect_contract.py` (**10 PASS** last run), `tests/test_poise_candidate_adapter.py` (**15 PASS** last reported direct test). A Poise Count split and target selector examples are tested. The standalone `extract_activation_limit()` smoke check returned limits 5, 2 and `None` on the examples (**step 644 PASS**).
- **Step 645** (integrating activation limits into `adapt_poise_candidate`) was **proposed but has no user-provided PASS log in this conversation**. Check actual source before deciding whether it was implemented. Do not claim implementation solely from the proposal.
- The above tests do **not** verify current game mechanics, source standard, complete passive activation semantics, full suite, or the quality of recommendations.

**Do not replay completed collection, repeatedly patch regex for individual identities, or treat this historical snapshot as a pending task list.** Use the current working tree, roadmap and latest logs for the active assignment. In particular, the historical tier-verification limitations above do not override the owner-approved recognition policy in §4.1.

## Existing Data First — Mechanics and Recommendation Development

- Завершення фундаментального реєстру механік має пріоритет над поглибленим опрацюванням окремих Identity та E.G.O. Після приймання реєстру або погодження його залишкових обмежень власником повернися до систематичного аналізу компонентів і синергій.
- Повторно використовуй загальні правила для механік зі спільною поведінкою. Зберігай власні канонічні ID, семантику конкретних статусів і запасів та джерельні винятки. Спільна родина сама по собі не встановлює сумісність запасів.
- Розширюй один чинний реєстр. Новий цикл оптимізатора або ML починай після приймання механічного фундаменту. Масовий повторний парсинг Identity та E.G.O запускай лише для застосування нових механічних знань.

- Починай із локальних HTML/JSON LimbusDeck, staging, каталогів і парсерів. Це основне джерело текстів Identity, E.G.O, Skills, Combat Passive, Support Passive та їхніх ефектів. Використовуй повні описи, структуру монет, tooltip, ключі статусів і наявні посилання на іконки. Нові джерела потрібні для відсутніх правил і конкретних суперечностей. Стандарт повного/max-upgrade представлення успадковуй відповідно до §4.1; не повторюй загальну перевірку Level/Uptie/Threadspin.
- Завершуй визначення одночасно з розширенням покриття: якщо доступних джерел достатньо, доведи правило до повної структурної готовності за §4.2. Опрацьовуй залишкові механічні родини пакетно; складний виняток не повинен блокувати решту. Не підміняй цей етап черговим аудитом тих самих кандидатів чи повторним загальним парсингом.
- Для механік Ammo, Arrow, Magic Bullet та інших ресурсів використовуй спільну семантику запасу, накопичення, поповнення, витрати, достатності та умов виконання монети, але зберігай окремі запаси й винятки. Не вважай наслідок нестачі ресурсу універсальним для всіх навичок. Аналогічно систематизуй інші родини механік через чинний реєстр.
- Після приймання КТ-1 застосовуй готовий реєстр до всіх Identity, E.G.O та пасивок. До цього допускаються лише необхідні для перевірки загальних правил зв'язки з наявними компонентами, а не повторне поглиблене дослідження одного персонажа чи новий етап оптимізації.
- Масштабуй обробку приблизно на 200 Identity й наявний каталог бойових E.G.O. Використовуй репрезентативні навички та пасивки для тестів повторюваних конструкцій. До одного вже перевіреного прикладу повертайся, коли він розв'язує конкретну системну неоднозначність. Вимірюй прогрес покриттям сутностей, новими структурованими ефектами, зменшенням невідомих або якістю механічних пояснень.
- Дотримуйся черговості повторного використання. Спочатку використовуй чинні компоненти, потім підключай ізольовані функції, далі розширюй наявну реалізацію. Новий компонент потребує обґрунтованої прогалини. Спільний контракт `MechanicEffect`, адаптери, парсери, реєстри доказів і командний аналізатор визначені в §5.
- Цільові класи охоплюють генерацію й витрату ресурсів, Potency/Count, одержувачів, тригери, пороги, масштабування, Coin/Clash/Final Power, критичні влучання й шкоду, Attack Weight, Combat/Support Passive, Awakening/Corrosion/E.G.O Passive, фракційні, складені, міжстатусні та унікальні ефекти. Кожне поле потребує джерельної підстави. Корпус тексту, кандидатна інтерпретація, підтверджене правило, стандарт апгрейду та спостережена поведінка мають власні статуси. Невідомі значення лишаються невідомими.
- Знімок `data/interim/build_examples/run_d3067f6bf86791b6/dataset.json` містить 89 опублікованих білдів і посилання на каталог із 60 унікальних відео. Використовуй його для перевірки зв'язків між опублікованими складами й ефектами, демонстрації механік у бою та перевірки пояснень. Відео є додатковим доказом для конкретного твердження. Застосовуй вибірковий перегляд із прив'язкою до наявного реєстру. Фактично видимий рівень записуй окремо від цільового Level 65. Уникай масового OCR і паралельних каталогів на основі відео.
- У рекомендаціях застосовуй обмеження §1 та вимоги §7 щодо загальної синергії, baseline і незалежної валідації ML. Опубліковану композицію використовуй як джерельний приклад, а її придатність оцінюй за явно задокументованими механіками.
- Дотримуйся захисту файлів §4 і процесу §9. Перевіряй чинну схему перед розширенням. Додавай відтворювані staging-знімки з provenance й тестами. Код редагуй у файлах робочого простору, а PowerShell використовуй для запуску і перевірок.

## 7. Recommendation and ML design rules

- Keep feasibility/constraints, mechanical interaction evidence, ranking policy and source confidence conceptually separate.
- Current `team_score`/beam/greedy is a **legacy heuristic baseline**, **not** objective in-game team power. Never invent another opaque universal score merely to fill the gap. If ranking requires tradeoffs, explain the measurable criteria and the explicit product policy (multi-criteria/Pareto where appropriate).
- A status tag co-occurrence is not demonstrated mechanical synergy. Prefer interpretable directed links from source effect → recipient/requirement → complementary effect, with conditions and uncertainty.
- Support Passive availability is at least `active / inactive / unknown`; event-dependent Resonance/Owned/passive prerequisites must not be treated as always active.
- E.G.O compatibility must take owner/slot, resource supply/costs and relevant conditional mechanics into account. No claims of exact execution rates without a specified or independently validated model.
- ML labels must be independent of the heuristic being evaluated; **never learn against synthetic `team_score` and call it human quality**. Preserve `human_score` provenance and a clear labeling rubric. Unlabeled queues are not training data.
- Avoid mixing team sizes, duplicate Sinners, label leakage or source/variant metadata shortcuts. Use grouped validation on team composition and fit transforms within training folds. Compare with a dummy and meaningful non-ML baselines; report uncertainty and negative findings.
- An ML feature, API response or catalog text must trace to documented derived data and clearly convey unknown/missing coverage.

## 8. Visual catalog, source assets and explanations

When handling already collected HTML/JSON, optionally register visual metadata **without blocking mechanics work**:

`entity_type`, `entity_key`, `asset_role`, `source_page_url`, `asset_url`, `source_site`, `collected_at`, optional `asset_version`, observed format/dimensions, actual `local_path` if downloaded, actual `sha256` if computed, attribution, license/usage notes, availability and review status.

Do not invent links, assume a remote URL was downloaded, or copy external site layouts/assets without checking usage conditions. Keep explanations two-layered: **original evidence** plus a short **authorial explanation** based on reviewed mechanics, with its own provenance and review status.

## 9. Workflow for Codex and the human collaborator

**Environment:** Windows 11, VS Code, PowerShell; active Python virtual environment `.venv`. Work from repository root `main/` using repo-relative paths. Codex may **edit repository files directly when explicitly tasked**; do not ask the user to paste hundreds of lines if direct workspace editing is available.

For **each** task:

1. **Read `AGENTS.md` first**, then the locally available `LimbusDiploma_WORKFLOW.md`, current roadmap and relevant references. Inspect `git status --short` and only the relevant modules, tests and nearby data schema; do not start a full repository audit or re-discover work already documented. After two unsuccessful targeted attempts at the same issue, change the hypothesis or defer the issue if nonblocking; do not repeat an equivalent task under a new name.
2. State the **single concrete goal**, precise paths, proposed operations (**read-only / new file / edit existing file**) and acceptance criteria. If a protected file or a substantial architecture change is required, seek explicit approval first.
3. Modify **the smallest cohesive set** of real workspace files. Keep changes scoped; preserve unrelated local edits and existing behavior. No sweeping refactors, seed writes, training runs or network scraping unless the task expressly authorizes them.
4. **Source code belongs in versioned files edited by the agent or in VS Code**. Do not construct or overwrite code/data using PowerShell here-strings, `Set-Content`, giant inline `python -c`, or opaque terminal pipelines. PowerShell is for **short launch/read-only commands** (e.g. `python -m pytest tests/test_poise_candidate_adapter.py -q`, `git diff --check`, `git status --short`). If a real reusable utility is needed, implement/test it as a proper file, not terminal-only code.
5. Run **targeted tests** for changed behavior, then broader regression tests only when appropriate. Add meaningful positive, negative, ambiguous and provenance-preservation cases; avoid endless synthetic micro-tests with no practical advance.
6. Report **what was actually changed**, exact file paths, test commands, actual observed PASS/FAIL, any data/semantic uncertainties and the next single recommended step. Never claim full verification from `py_compile` or a narrowly scoped pytest.
7. Wait for user confirmation/next assignment before beginning unrelated tasks. Do not independently advance multiple project stages, overwrite experimental history, auto-commit or push.

**When only recommending edits in chat:** provide a minimal exact code replacement for a small change, or an entire file for a new module; the human pastes it in VS Code, never into PowerShell. For larger explicitly delegated tasks, prefer Codex editing the file directly.

### Pytest Temporary Directory Management

Усі тимчасові каталоги pytest повинні розміщуватися всередині `.pytest_cache/runs/`. Заборонено створювати окремі `.pytest-*` каталоги в корені проєкту. Повторно використовувати відповідні каталоги за типом перевірки. Не використовувати спільний `basetemp` для одночасних запусків. Не зберігати важливі результати експериментів у тимчасових каталогах, оскільки pytest очищає `basetemp` під час запуску.

Вказуй `--run-kind=targeted`, `--run-kind=regression`, `--run-kind=integration`, `--run-kind=tools` або `--run-kind=smoke`. Типовий запуск використовує `smoke`. Послідовні запуски повторно використовують `current`, а одночасні отримують вільні каталоги `parallel-N` тієї самої категорії.

## 10. Before closing a task — minimal quality checklist

- [ ] Work stays within the assigned scope and the approved roadmap.
- [ ] No protected file, source snapshot or holdout changed without authorization.
- [ ] Candidate/verified/target-standard distinctions preserved; approved source conventions reused, exceptions checked; unknown is not silently zero.
- [ ] Structural completeness, source confidence, executable support and battle observation are separate; remaining gaps are specific, not generic tier/video blockers.
- [ ] Current checkpoint advances by a cohesive batch; accepted work is not reopened without a new material issue.
- [ ] Exact source/evidence and ambiguity survive the change.
- [ ] Conditions, target/trigger, numbers and limits are not conflated or overstated.
- [ ] Targeted tests were actually run; output reported literally, no invented PASS.
- [ ] No unsubstantiated score or independently unverified ML claim introduced.
- [ ] Next step materially advances a deliverable for the diploma rather than repeating audits.

**Working motto:** make each change demonstrably correct, preserve data and provenance, and move steadily toward an explainable 7+5+E.G.O recommender with honest ML evaluation.


## Mandatory project reference documents

Before planning, modifying code, analyzing results, or proposing
new implementations, read the relevant documents from:

`docs/project_reference/`

Project reference files:

- `docs/project_reference/LimbusDiploma_PROJECT_MASTER_PLAN.md`
- `docs/project_reference/LimbusDiploma_WORKFLOW_AND_DATA_STANDARD_ADDENDUM_2026-11-18.md`
- `docs/project_reference/LimbusDiploma_ARCHIVE_AUDIT_AND_PROJECT_STATE_2026-11-21.md`
- `docs/project_reference/LimbusDiploma_PRODUCT_VISION_CATALOG_ASSETS_AND_RECOMMENDER_2026-11-21.md`
- `docs/project_reference/LimbusDiploma_IDENTITY_MECHANICS_PROGRESS_AND_EFFECT_SCHEMA_2026-11-21.md`
- `docs/project_reference/LimbusDiploma_PROJECT_CONTEXT_AND_SOURCE_PRIORITY_RULES.md`
- `docs/project_reference/LimbusDiploma_WORKFLOW.md` (if locally available; if absent, report it and follow the restated workflow in this file)

Instructions:

1. Treat these files as the approved project context.
2. Follow the project master plan and user-approved requirements.
3. Before implementing functionality, inspect the existing code,
   tests, datasets, and related modules.
4. Reuse existing implementations before introducing new ones.
5. Use existing LimbusDeck snapshots as the primary source of
   structured game data.
6. Use the game client, official information, and wiki.gg for independent verification of material uncertainties and discrepancies. Apply §4.1 to established maximum-upgrade views, and do not require independent battle observation for every source-backed definition.
7. Distinguish historical project snapshots from the current
   repository state.
8. Never invent game formulas, numerical values, verification
   statuses, or test results.
9. Do not silently change approved project decisions.
10. If documents conflict, identify and report the conflict. Apply the explicitly approved 2026-12-02 clarification in §4.1–§4.2 over the superseded per-record label requirement; do not reopen this resolved policy without new material evidence. Other approved requirements remain in force.

The current repository and recent verified test results determine
implementation status. Approved requirements remain authoritative
unless the user explicitly changes them.
