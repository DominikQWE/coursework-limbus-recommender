"""Step 579: corrected read-only readiness report for recommender mechanics data.

Run from project root:
    python scripts/audit_mechanics_data_readiness.py

No network, no output files, no modification of project data.
This is FIELD PRESENCE, NOT game-rule or target-standard verification.
"""
from __future__ import annotations

import csv
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IDENTITY_CSV = ROOT / 'data/interim/identities_seed.csv'
EGO_STAGING = ROOT / 'data/interim/limbusdeck_ego_staging'
MECHANICS_DOC = ROOT / 'docs/mechanics_registry.md'
VISUAL_CSV = ROOT / 'data/interim/visual_assets_registry.csv'
UNKNOWN = {'', 'unknown', 'unknown_from_source', 'none', 'null', 'nan', 'n/a', 'not_available'}


def present(value: object) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip().casefold() not in UNKNOWN
    return True


def rows_from_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding='utf-8-sig', newline='') as file:
        reader = csv.DictReader(file)
        return list(reader.fieldnames or []), list(reader)


def coverage(rows: list[dict[str, str]], key: str) -> str:
    return f'{sum(present(r.get(key)) for r in rows)}/{len(rows)}'


def identity_audit() -> None:
    print('\n=== IDENTITY SEED: FIELD COVERAGE (NOT VERIFICATION) ===')
    if not IDENTITY_CSV.is_file():
        print(f'MISSING: {IDENTITY_CSV.relative_to(ROOT)}')
        return
    cols, rows = rows_from_csv(IDENTITY_CSV)
    print(f'RECORDS: {len(rows)}; COLUMNS: {len(cols)}')
    for key in ('identity_level', 'uptie_tier', 'hp', 'atk', 'def',
                'speed_min', 'speed_max'):
        print(f'{key}: {coverage(rows, key) if key in cols else "COLUMN ABSENT"}')
    for i in (1, 2, 3):
        for suffix in ('base_power', 'coin_power', 'coin_count', 'offense_level',
                       'attack_weight', 'sin', 'effect_text_short'):
            key = f'skill_{i}_{suffix}'
            print(f'{key}: {coverage(rows, key) if key in cols else "COLUMN ABSENT"}')
    levels = Counter(str(row.get('identity_level', '')).strip() or '(blank)' for row in rows)
    tiers = Counter(str(row.get('uptie_tier', '')).strip() or '(blank)' for row in rows)
    print(f'LEVEL DISTRIBUTION: {dict(levels.most_common(12))}')
    print(f'UPTIE DISTRIBUTION: {dict(tiers.most_common(12))}')
    print('IMPORTANT: populated fields may still be non-standard/unverified')


def latest_ego_run() -> Path | None:
    if not EGO_STAGING.is_dir():
        return None
    candidates = sorted((p for p in EGO_STAGING.glob('run_*_n117')
                         if p.is_dir() and (p / 'json').is_dir()), reverse=True)
    return candidates[0] if candidates else None


def ego_audit() -> None:
    print('\n=== E.G.O STAGING: MECHANICS-RELATED COVERAGE ===')
    run = latest_ego_run()
    if run is None:
        print('MISSING: full 117-entry staging directory')
        return
    print(f'RUN: {run.relative_to(ROOT)}')
    files = sorted((run / 'json').glob('*.json'))
    cnt = Counter()
    problems = []
    wrapper_count = 0
    for p in files:
        try:
            data = json.loads(p.read_text(encoding='utf-8-sig'))
            if not isinstance(data, dict):
                raise ValueError('JSON root is not an object')
        except (OSError, ValueError) as exc:
            problems.append(f'{p.name}: {type(exc).__name__}: {exc}')
            continue
        # Staging JSON has metadata at root and extracted game fields in 'parsed'.
        # Step 578 incorrectly inspected the wrapper as if it were the parsed record.
        if not isinstance(data.get('parsed'), dict):
            problems.append(f'{p.name}: missing or invalid parsed object')
            continue
        wrapper_count += 1
        data = data['parsed']
        if present((data.get('awakening') or {}).get('description_raw')):
            cnt['awakening_description'] += 1
        if (data.get('awakening') or {}).get('numeric'):
            cnt['awakening_numeric'] += 1
        corrosion = data.get('corrosion') or {}
        if corrosion.get('extraction_status') == 'absent_in_source':
            cnt['corrosion_absent_in_source'] += 1
        else:
            if present(corrosion.get('description_raw')):
                cnt['corrosion_description'] += 1
            if corrosion.get('numeric'):
                cnt['corrosion_numeric'] += 1
        if present((data.get('passive') or {}).get('description_raw')):
            cnt['passive_description'] += 1
        if data.get('resource_cost'):
            cnt['resource_cost'] += 1
        if data.get('sanity_display'):
            cnt['sanity_display'] += 1
        if len(data.get('resistance_display') or {}) == 7:
            cnt['seven_resistances'] += 1
        alts = data.get('alternative_skills') or []
        if alts:
            cnt['ego_with_alternatives'] += 1
            cnt['alternative_total'] += len(alts)
            cnt['alternative_pending_review'] += sum(
                x.get('extraction_status') == 'pending_review' for x in alts if isinstance(x, dict))
        standard = data.get('source_standard') or {}
        if standard.get('threadspin_iv_verified') is True:
            cnt['threadspin_iv_marked_verified'] += 1
        if data.get('mechanics_verified') is True:
            cnt['mechanics_marked_verified'] += 1
    print(f'JSON FILES: {len(files)}; PARSED WRAPPERS: {wrapper_count}; READ/SCHEMA ERRORS: {len(problems)}')
    for key in ('awakening_description','awakening_numeric','corrosion_description',
                'corrosion_numeric','corrosion_absent_in_source','passive_description',
                'resource_cost','sanity_display','seven_resistances',
                'ego_with_alternatives','alternative_total','alternative_pending_review',
                'threadspin_iv_marked_verified','mechanics_marked_verified'):
        print(f'{key}: {cnt[key]}')
    for issue in problems[:5]:
        print(f'ERROR: {issue}')
    print('IMPORTANT: matching arithmetic and extracted text are NOT proof of Threadspin IV')
    if files and cnt['awakening_numeric'] == 0:
        print('ERROR: no Awakening numeric data detected; inspect staging schema')


def mechanics_audit() -> None:
    print('\n=== MECHANICS REGISTRY: DOCUMENT COVERAGE ===')
    if not MECHANICS_DOC.is_file():
        print(f'MISSING: {MECHANICS_DOC.relative_to(ROOT)}')
        return
    content = MECHANICS_DOC.read_text(encoding='utf-8-sig', errors='replace')
    ids = sorted(set(re.findall(r'\bM(?:0[1-9]|1[0-9])\b', content)))
    print(f'REGISTRY IDENTIFIERS FOUND: {len(ids)}; IDS: {", ".join(ids)}')
    print(f'LITERAL QUESTION MARKS: {content.count("?")} (diagnostic only; can include legitimate punctuation)')
    print('PER-MECHANIC FORMULA/SOURCE/TEST COMPLETENESS: NOT ESTABLISHED')
    print('WARNING: existing document may contain text corrupted to literal question marks')


def assets_audit() -> None:
    print('\n=== VISUAL ASSET REGISTRY (SEPARATE FROM MECHANICS) ===')
    if not VISUAL_CSV.is_file():
        print(f'MISSING: {VISUAL_CSV.relative_to(ROOT)}')
        return
    _, rows = rows_from_csv(VISUAL_CSV)
    counts = Counter(row.get('entity_type', '') for row in rows)
    print(f'URL RECORDS: {len(rows)}; BY TYPE: {dict(counts)}')
    print('IMAGE ACCESS, RIGHTS, AND ROLE VERIFICATION: NOT ESTABLISHED')


def main() -> int:
    print('=== STEP 579: MECHANICS DATA READINESS (WRAPPER-AWARE; READ ONLY) ===')
    print(f'PROJECT ROOT: {ROOT}')
    print('NETWORK: none; FILES CREATED OR MODIFIED: none')
    identity_audit()
    ego_audit()
    mechanics_audit()
    assets_audit()
    print('\nFINAL: COVERAGE AUDIT ONLY; NO GAME MECHANIC OR TARGET STANDARD CERTIFICATION')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
