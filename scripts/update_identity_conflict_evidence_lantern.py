"""Step 594: record carefully scoped independent Lantern Yi Sang evidence.

Reads latest conflict evidence CSV and writes a NEW version. No network,
no seed changes. Prydwen lists base S1 as 2 coins and S2 as 1 coin;
previous wiki.gg icon observation differs and is NOT silently discarded.
Neither the target level 65 nor full Uptie IV is certified.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'
URL = 'https://www.prydwen.gg/limbus-company/identities/lce-e-g-o-lantern-yi-sang'
TARGETS = {
    ('lce-ego-lantern-yi-sang', '1', 'coin_count'): ('2', 'Skill 1 > No. of Coins: 2; Review > Skill 1 - 2 Coin Skill', 'Earlier wiki.gg coin-icon observation suggested 3; exact source representation/version still needs reconciliation.'),
    ('lce-ego-lantern-yi-sang', '2', 'coin_count'): ('1', 'Skill 2 > No. of Coins: 1; Review > Skill 2 - 1 Coin Skill', 'Earlier wiki.gg coin-icon observation suggested 2; exact source representation/version still needs reconciliation.'),
}
REQUIRED = {'source_slug', 'skill_slot', 'field', 'candidate_value', 'seed_value',
            'independent_field_status', 'independent_source_url', 'evidence_location',
            'evidence_summary', 'evidence_checked_date', 'target_level_65_verified',
            'full_identity_uptie_iv_verified', 'manual_action'}


def main() -> int:
    print('=== STEP 594: LANTERN YI SANG CROSS-SOURCE EVIDENCE ===')
    print('NETWORK: none; SEED/STAGING/OLD REGISTRIES MODIFIED: no')
    files = sorted(DIR.glob('identity_conflict_evidence_*.csv'),
                   key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not files:
        print('ERROR: no evidence registry found; no output')
        return 2
    source = files[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames or []
        rows = list(reader)
    errors = []
    if not REQUIRED.issubset(fields) or len(rows) != 22:
        errors.append('Expected 22 rows and required evidence columns')
    seen = set()
    updated = []
    for row in rows:
        key = (row.get('source_slug', ''), row.get('skill_slot', ''), row.get('field', ''))
        if key in seen:
            errors.append('Duplicate key ' + repr(key))
        seen.add(key)
        if key not in TARGETS:
            continue
        expected, location, caveat = TARGETS[key]
        if row['candidate_value'] != expected:
            errors.append('Candidate number mismatch: ' + repr(key))
            continue
        if row['independent_field_status'] != 'pending_independent_review':
            errors.append('Target row already reviewed; refusing overwrite: ' + repr(key))
            continue
        row['independent_field_status'] = 'cross_source_numeric_consistent_version_review_pending'
        row['independent_source_url'] = URL
        row['evidence_location'] = location
        row['evidence_summary'] = ('Prydwen lists this number for the base skill, agreeing with LimbusDeck. '
                                   + caveat + ' Does NOT verify Level 65 / Uptie IV.')
        row['evidence_checked_date'] = '2026-11-21'
        row['target_level_65_verified'] = 'false'
        row['full_identity_uptie_iv_verified'] = 'false'
        row['manual_action'] = 'reconcile_wiki_icon_blocks_and_uptie_iv_before_seed_merge'
        updated.append(key)
    if set(updated) != set(TARGETS):
        errors.append('Target keys not found exactly once: ' + repr(set(TARGETS) - set(updated)))
    if errors:
        print('VALIDATION ERRORS:', len(errors))
        for issue in errors:
            print('ERROR:', issue)
        print('FINAL: VALIDATION FAILED; NO OUTPUT')
        return 2
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = DIR / f'identity_conflict_evidence_{stamp}.csv'
    with target.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print('SOURCE:', source)
    print('OUTPUT:', target)
    print('TOTAL CONFLICTS:', len(rows))
    print('LANTERN FIELDS UPDATED:', len(updated))
    print('=== STATUS COUNTS ===')
    for status, number in sorted(Counter(r['independent_field_status'] for r in rows).items()):
        print(f'{status}: {number}')
    print('TARGET LEVEL 65 VERIFIED:', sum(r['target_level_65_verified'] == 'true' for r in rows))
    print('FULL UPTIE IV IDENTITIES VERIFIED:', sum(r['full_identity_uptie_iv_verified'] == 'true' for r in rows))
    print('VALIDATION ERRORS:', len(errors))
    print('FINAL: NEW EVIDENCE REGISTRY CREATED; WIKI DISAGREEMENT NOT RESOLVED; NO SEED MERGE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
