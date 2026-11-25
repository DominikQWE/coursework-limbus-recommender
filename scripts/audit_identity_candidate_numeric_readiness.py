"""Step 580: read-only audit of archived LimbusDeck Identity JSON candidates.

No network, file writes, merges, normalization, or target-standard assumptions.
Run from project root: python scripts/audit_identity_candidate_numeric_readiness.py
"""
from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
BATCH = ROOT / 'data' / 'interim' / 'limbusdeck_batch'
MAPPING = ROOT / 'data' / 'interim' / 'limbusdeck_identity_mapping_registry.csv'
CONFLICTS = ROOT / 'data' / 'interim' / 'limbusdeck_skill_conflicts_review.csv'
SEED = ROOT / 'data' / 'interim' / 'identities_seed.csv'
FIELDS = ('base_power', 'coin_power', 'coin_count', 'shown_max')


def read_csv(path: Path) -> list[dict]:
    with path.open('r', encoding='utf-8-sig', newline='') as handle:
        return list(csv.DictReader(handle))


def numeric(value) -> bool:
    return type(value) in (int, float) and not isinstance(value, bool)


def main() -> int:
    print('=== STEP 580: IDENTITY NUMERIC CANDIDATE AUDIT ===')
    print('MODE: READ ONLY; NO NETWORK; NO FILES CREATED OR MODIFIED')
    print(f'PROJECT ROOT: {ROOT}')
    missing = [str(p.relative_to(ROOT)) for p in (BATCH, MAPPING, SEED) if not p.exists()]
    if missing:
        print('MISSING REQUIRED INPUTS:', ', '.join(missing))
        return 2

    files = sorted(BATCH.glob('*.json'))
    mappings = read_csv(MAPPING)
    seeds = read_csv(SEED)
    status_counts = Counter(row.get('mapping_status', '').strip() or '(empty)' for row in mappings)
    mapped_by_slug = {r['source_slug'].strip(): r for r in mappings if r.get('source_slug')}
    problems = []
    coverage = Counter()
    skill_slots = Counter()
    verification = Counter()
    referenced = Counter()
    all_slugs = set()
    unverified_examples = []

    for path in files:
        slug = path.stem
        all_slugs.add(slug)
        try:
            obj = json.loads(path.read_text(encoding='utf-8-sig'))
        except (ValueError, OSError) as exc:
            problems.append(f'{slug}: JSON read error: {exc}')
            continue
        if not isinstance(obj, dict):
            problems.append(f'{slug}: root is not an object')
            continue
        skills = obj.get('skills')
        if not isinstance(skills, list):
            problems.append(f'{slug}: skills is not a list')
            continue
        skill_slots[len(skills)] += 1
        slots = [s.get('slot') for s in skills if isinstance(s, dict)]
        if sorted(slots, key=str) != [1, 2, 3]:
            problems.append(f'{slug}: unexpected skill slots {slots!r}')
        source_url = obj.get('source_url')
        if not source_url or urlparse(str(source_url)).path.rstrip('/').split('/')[-1] != slug:
            problems.append(f'{slug}: source URL does not match JSON filename')
        if slug not in mapped_by_slug:
            problems.append(f'{slug}: missing mapping registry entry')
        if obj.get('target_standard_verified_by_page') is True:
            verification['target_standard_verified_true'] += 1
        else:
            verification['target_standard_not_verified'] += 1
        if isinstance(obj.get('target_standard'), dict):
            if obj['target_standard'].get('identity_level') == 65 and obj['target_standard'].get('identity_uptie') == 4:
                verification['target_standard_declared_65_4'] += 1
        source_snapshot = obj.get('source_snapshot')
        if isinstance(source_snapshot, dict) and source_snapshot.get('sha256'):
            referenced['snapshot_sha256_present'] += 1
        for skill in skills:
            if not isinstance(skill, dict):
                problems.append(f'{slug}: non-dict skill')
                continue
            coverage['skill_records'] += 1
            for field in FIELDS:
                if numeric(skill.get(field)):
                    coverage[f'{field}_numeric'] += 1
            if isinstance(skill.get('effects_text'), str) and skill['effects_text'].strip():
                coverage['effects_text_nonempty'] += 1
            if skill.get('nominal_max_check') is True:
                coverage['stored_arithmetic_pass'] += 1
            if all(numeric(skill.get(key)) for key in FIELDS):
                base = skill['base_power']
                coin = skill['coin_power']
                count = skill['coin_count']
                expected = base + coin * count
                if expected == skill['shown_max']:
                    coverage['recomputed_arithmetic_pass'] += 1
                else:
                    problems.append(f"{slug} S{skill.get('slot')}: power check {expected} != {skill['shown_max']}")
            if skill.get('verification_status') != 'visible_html_unverified_level_uptie':
                if len(unverified_examples) < 5:
                    unverified_examples.append(f"{slug} S{skill.get('slot')}: {skill.get('verification_status')!r}")

    mapping_slugs = set(mapped_by_slug)
    missing_json = sorted(mapping_slugs - all_slugs)
    if missing_json:
        problems.extend(f'{slug}: mapping has no JSON' for slug in missing_json[:20])
    conflicts = read_csv(CONFLICTS) if CONFLICTS.exists() else None
    print('\n=== INPUT COUNTS ===')
    print('IDENTITY SEED RECORDS:', len(seeds))
    print('CANDIDATE JSON FILES:', len(files))
    print('MAPPING ROWS:', len(mappings))
    print('SKILL SLOTS PER JSON:', dict(sorted(skill_slots.items())))
    print('MAPPING STATUSES:', dict(status_counts))
    print('CONFLICT REVIEW ROWS:', len(conflicts) if conflicts is not None else 'FILE NOT FOUND')
    print('\n=== CANDIDATE FIELD COVERAGE (NOT SEED COVERAGE) ===')
    total = coverage['skill_records']
    print('SKILL RECORDS:', total)
    for name in FIELDS:
        print(f'{name}: {coverage[f"{name}_numeric"]}/{total}')
    print(f'effects_text_nonempty: {coverage["effects_text_nonempty"]}/{total}')
    print(f'RECOMPUTED NOMINAL POWER CHECK: {coverage["recomputed_arithmetic_pass"]}/{total}')
    print(f'PREVIOUSLY STORED NOMINAL POWER CHECK: {coverage["stored_arithmetic_pass"]}/{total}')
    print('\n=== PROVENANCE AND TARGET STANDARD ===')
    print('SNAPSHOT SHA256 PRESENT:', referenced['snapshot_sha256_present'], '/', len(files))
    print('TARGET 65 / UPTIE IV DECLARED (NOT VERIFIED):', verification['target_standard_declared_65_4'])
    print('TARGET STANDARD VERIFIED BY PAGE:', verification['target_standard_verified_true'])
    print('TARGET STANDARD NOT VERIFIED BY PAGE:', verification['target_standard_not_verified'])
    print('\n=== MAPPING SAMPLES PENDING REVIEW ===')
    for row in mappings:
        if row.get('mapping_status', '').strip() != 'mapped':
            print(f"- {row.get('source_slug')}: {row.get('mapping_status')} (local_id={row.get('local_id_code') or 'NONE'})")
            if sum(1 for r in mappings[:mappings.index(row)+1] if r.get('mapping_status', '').strip() != 'mapped') >= 8:
                break
    print('\n=== ISSUES (FIRST 15) ===')
    for item in problems[:15]:
        print('-', item)
    print('ISSUE COUNT:', len(problems))
    if unverified_examples:
        print('NONSTANDARD SKILL VERIFICATION LABEL EXAMPLES:', unverified_examples)
    print('SEED MODIFIED: no')
    print('FINAL: CANDIDATE AUDIT COMPLETE; NO MERGE OR LEVEL/UPTIE VERIFICATION')
    return 0 if not problems else 1


if __name__ == '__main__':
    raise SystemExit(main())
