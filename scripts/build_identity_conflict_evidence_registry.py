"""Step 589: create an isolated, provenance-aware review register for Identity conflicts.

Run from project main/: python scripts/build_identity_conflict_evidence_registry.py
Reads the latest Identity numeric staging; writes ONLY a new timestamped evidence CSV.
The single pre-reviewed cross-source exemplar is an explicit, manually sourced
reference; this script DOES NOT fetch or independently verify the webpage.
No seed edits, no automatic conflict resolutions or target-level certification.
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGING = ROOT / 'data' / 'interim' / 'limbusdeck_identity_numeric_staging'
OUTPUT = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'

# Evidence reviewed separately against the linked wiki.gg page, 2026-11-21.
# The page's Uptie Changes section says S2 Coin Power: +2 -> +4 at Tier III;
# no further Coin Power change is listed for Tier IV. This substantiates
# candidate +4 for target Uptie IV, but DOES NOT verify Level 65 or every field.
EXTERNAL_EVIDENCE = {
    ('the-one-who-grips-faust', '2', 'coin_power'): {
        'independent_source_url': 'https://limbuscompany.wiki.gg/wiki/The_One_Who_Grips_Faust',
        'evidence_location': 'Uptie Changes / The Gripping / Tier III and Tier IV',
        'evidence_summary': 'Coin Power +2 to +4 at Uptie III; no further Coin Power change listed for Uptie IV.',
        'expected_candidate_value': '4',
        'independent_field_status': 'cross_source_consistent_uptie_iv',
        'evidence_checked_date': '2026-11-21',
    }
}

FIELDS = [
    'source_slug', 'local_id_code', 'skill_slot', 'source_skill_name', 'field',
    'seed_value', 'candidate_value', 'comparison_status', 'prior_conflict_review_status',
    'independent_field_status', 'evidence_checked_date', 'independent_source_url',
    'evidence_location', 'evidence_summary', 'source_url', 'source_html_sha256',
    'target_level', 'target_uptie', 'target_level_65_verified',
    'full_identity_uptie_iv_verified', 'manual_action',
]


def main() -> int:
    print('=== STEP 589: IDENTITY CONFLICT EVIDENCE REGISTER ===')
    print('NETWORK: none; INPUT/SEED MODIFIED: no; EXTERNAL EVIDENCE IS PRE-REVIEWED, NOT FETCHED')
    files = sorted(STAGING.glob('identity_numeric_review_*.csv'),
                   key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not files:
        print('ERROR: Identity numeric staging CSV not found')
        return 2
    source = files[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as handle:
        rows = [r for r in csv.DictReader(handle) if r.get('comparison_status') == 'registered_mismatch']
    print('INPUT:', source)
    print('REGISTERED CONFLICTS:', len(rows))
    if len(rows) != 22:
        print('ERROR: Expected 22 registered conflicts. Review inputs before writing.')
        return 2
    result = []
    seen = set()
    matched_evidence = set()
    errors = []
    for row in rows:
        key = (row.get('source_slug', ''), row.get('skill_slot', ''), row.get('field', ''))
        if key in seen:
            errors.append('Duplicate conflict key: ' + repr(key))
            continue
        seen.add(key)
        if not re.fullmatch(r'[0-9a-fA-F]{64}', row.get('source_html_sha256') or ''):
            errors.append('Missing/invalid HTML SHA256: ' + repr(key))
        entry = {
            'source_slug': key[0],
            'local_id_code': row.get('local_id_code', ''),
            'skill_slot': key[1],
            'source_skill_name': row.get('source_skill_name', ''),
            'field': key[2],
            'seed_value': row.get('seed_value', ''),
            'candidate_value': row.get('candidate_value', ''),
            'comparison_status': row.get('comparison_status', ''),
            'prior_conflict_review_status': row.get('conflict_review_status', ''),
            'independent_field_status': 'pending_independent_review',
            'evidence_checked_date': '',
            'independent_source_url': '',
            'evidence_location': '',
            'evidence_summary': '',
            'source_url': row.get('source_url', ''),
            'source_html_sha256': row.get('source_html_sha256', ''),
            'target_level': row.get('target_level', '65'),
            'target_uptie': '4',
            'target_level_65_verified': 'false',
            'full_identity_uptie_iv_verified': 'false',
            'manual_action': 'review_independent_skill_stat_before_merge',
        }
        if key in EXTERNAL_EVIDENCE:
            ev = EXTERNAL_EVIDENCE[key]
            if entry['candidate_value'] != ev['expected_candidate_value']:
                errors.append('Independent source candidate mismatch: ' + repr(key))
            else:
                matched_evidence.add(key)
                for field in ('independent_field_status', 'evidence_checked_date',
                              'independent_source_url', 'evidence_location', 'evidence_summary'):
                    entry[field] = ev[field]
                entry['manual_action'] = 'keep_seed_unchanged_pending_controlled_integration'
        result.append(entry)
    for key in EXTERNAL_EVIDENCE:
        if key not in matched_evidence:
            errors.append('External evidence not matched to staging: ' + repr(key))
    if errors:
        print('ERRORS:', len(errors))
        for err in errors[:15]:
            print('ERROR:', err)
        print('FINAL: VALIDATION FAILED; NO FILE WRITTEN')
        return 2
    OUTPUT.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    dest = OUTPUT / f'identity_conflict_evidence_{timestamp}.csv'
    with dest.open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(result)
    print('\n=== SUMMARY ===')
    print('CONFLICT RECORDS:', len(result))
    for status, count in sorted(Counter(r['independent_field_status'] for r in result).items()):
        print(status + ':', count)
    print('TARGET LEVEL 65 VERIFIED:', 0)
    print('FULL IDENTITY UPTIE IV VERIFIED:', 0)
    print('VALIDATION ERRORS:', len(errors))
    print('OUTPUT:', dest)
    print('SEED MERGE: no; PREVIOUS STAGING MODIFIED: no')
    print('NOTE: one manually cited wiki.gg field; verify source again before final publication')
    print('FINAL: CONFLICT EVIDENCE REGISTER CREATED; 21 CONFLICTS PENDING')
    return 0


if __name__ == '__main__':
    sys.exit(main())
