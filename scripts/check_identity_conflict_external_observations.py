"""Step 593. Read-only comparison of selected pending conflicts with explicitly
recorded wiki.gg *observations*. These are NOT verified Uptie IV decisions.

Run: python scripts/check_identity_conflict_external_observations.py
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE_DIR = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'

# A SMALL, reviewed external observation sample, not a complete wiki import.
# The displayed wiki page can show variants and multiple versions of skills.
# Do not auto-apply these values to the dataset or claim an Uptie tier.
OBSERVATIONS = (
    ('lce-ego-lantern-yi-sang', '1', 'coin_count', '3',
     'https://limbuscompany.wiki.gg/wiki/LCE_E.G.O%3A%3ALantern_Yi_Sang',
     'Skills > Skill 1, current visible main skill table: 3 coin icons; page also displays a second skill block'),
    ('lce-ego-lantern-yi-sang', '2', 'coin_count', '2',
     'https://limbuscompany.wiki.gg/wiki/LCE_E.G.O%3A%3ALantern_Yi_Sang',
     'Skills > Skill 2, current visible main skill table: 2 coin icons; page also displays a second skill block'),
    ('the-lord-of-hongyuan-hong-lu', '3', 'coin_count', '1',
     'https://limbuscompany.wiki.gg/wiki/The_Lord_of_Hongyuan_Hong_Lu',
     'Skills > Answer Me, Heishou Packs: 1 coin icon; check base/variant pairing'),
    ('the-middle-big-brother-heathcliff', '3', 'coin_count', '1',
     'https://limbuscompany.wiki.gg/wiki/The_Middle_Big_Brother_Heathcliff',
     'Skills > MY HAIR COUPOOOOOOOOOOONS!!!!: 1 unbreakable coin icon; review skill variant'),
)


def main() -> int:
    print('=== STEP 593: SELECTED EXTERNAL COIN OBSERVATIONS ===')
    print('READ ONLY: yes; NETWORK: none; NO REGISTRY OR SEED CHANGES')
    candidates = sorted(EVIDENCE_DIR.glob('identity_conflict_evidence_*.csv'),
                        key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not candidates:
        print('ERROR: evidence registry is missing')
        return 2
    source = candidates[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as handle:
        records = list(csv.DictReader(handle))
    indexed = {}
    problems = []
    for record in records:
        key = (record.get('source_slug', ''), record.get('skill_slot', ''), record.get('field', ''))
        if key in indexed:
            problems.append(f'duplicate registry key: {key}')
        indexed[key] = record
    print('REGISTRY:', source)
    print('TOTAL REGISTRY FIELDS:', len(records))
    print('EXTERNAL OBSERVATIONS:', len(OBSERVATIONS))
    counts = Counter()
    for slug, slot, field, observed, url, location in OBSERVATIONS:
        key = (slug, slot, field)
        record = indexed.get(key)
        if record is None:
            problems.append(f'no such pending conflict: {key}')
            continue
        if record.get('independent_field_status') != 'pending_independent_review':
            problems.append(f'conflict not pending: {key}')
            continue
        candidate = record.get('candidate_value', '')
        seed = record.get('seed_value', '')
        outcome = 'MATCH' if candidate == observed else 'DISAGREEMENT_NEEDS_VERSION_REVIEW'
        counts[outcome] += 1
        print(f'\n{slug} S{slot} {field}: {outcome}')
        print(f'  old_seed={seed}; limbusdeck_snapshot={candidate}; wiki_observation={observed}')
        print(f'  source={url}')
        print(f'  context={location}')
        print('  tier_verified=no; game_verified=no; source_versions_reconciled=no')
    print('\n=== SUMMARY ===')
    for name, count in sorted(counts.items()):
        print(f'{name}: {count}')
    print('ERRORS:', len(problems))
    for issue in problems:
        print('ERROR:', issue)
    print('REGISTRY UPDATED: no; SEED MODIFIED: no')
    print('FINAL:', 'OBSERVATION COMPARISON COMPLETE; ALL VERIFICATION STATUSES UNCHANGED'
          if not problems else 'INPUT INTEGRITY REVIEW REQUIRED')
    return 0 if not problems else 2


if __name__ == '__main__':
    sys.exit(main())
