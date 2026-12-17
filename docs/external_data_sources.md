# Зовнішні джерела даних

## LimbusDeck (fan-resource)

**Сайт:** [Limbus Deck — Team Builder & Deck Comp Guide](https://limbusdeck.com/)  
**Тип:** публічний fan-resource (не офіційний API Project Moon).

### Позиція в проєкті

- LimbusDeck розглядається як **існуючий аналог** рекомендаційних збірок і **зовнішнє джерело weak supervision**.
- Recommended comps, identity/E.G.O каталоги та community signals використовуються як **зовнішній proxy / expert prior**.
- Це **не** офіційний ground truth і **не** підтвердження бойової ефективності в грі.
- Дані **нормалізуються** у власну схему проєкту (`source_based_*` CSV).
- Остаточні мітки для ML — через **ручний review** (`expert_rating_1_5`).

### Що не робимо

- Не змінюємо `identities_seed.csv` напряму через імпорт LimbusDeck.
- Не копіюємо дизайн, повні тексти сторінок або зображення сайту.
- Не приховуємо джерело в документації та lineage-файлах.

### Імпорт

```bash
python scripts/import_limbusdeck_sources.py
```

Параметри збору: публічні HTML-сторінки, `User-Agent` + rate limit (sleep між запитами), без обходу авторизації та без агресивного scraping.

### Артефакти

| Шар | Файли |
|-----|--------|
| Raw / external | `data/external/limbusdeck/limbusdeck_*_raw.csv`, `limbusdeck_sources.csv` |
| Нормалізовані таблиці | `data/interim/source_based_recommended_teams.csv` (без URL) |
| Source lineage | `data/interim/source_based_team_sources.csv`, `limbusdeck_sources.csv` |
| Довідники | `source_based_identity_external_reference.csv`, `source_based_ego_external_reference.csv` |

### Ручна розмітка

Основна таблиця для студента: **`data/interim/source_based_recommended_teams.csv`**.

URL зберігаються окремо: **`data/interim/source_based_team_sources.csv`**.

Після розмітки:

```bash
python scripts/train_expert_labeled_ranker.py
```

### Інші джерела (основний seed)

- **limbuscompany.wiki.gg** — первинний MediaWiki-імпорт у `identities_seed_auto.csv` / ручний freeze.
- **Fandom** — fallback discovery.
- **Ручні скріншоти / review** — verified rows у `identities_seed.csv`.
