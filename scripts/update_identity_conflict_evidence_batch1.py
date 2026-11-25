"""Step 591: append independently sourced numerical cross-checks to a NEW evidence registry.

No networking or seed changes; source pages were reviewed outside this script.
A numerical match is NOT independent certification of full Uptie IV / level 65.
Run: python scripts/update_identity_conflict_evidence_batch1.py
"""
from __future__ import annotations

import csv
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'

# Verified textual match to indexed independent game-reference listings on 2026-11-21.
# Values are cross-source consistent; source uptime/version and current in-game
# character level remain UNVERIFIED. Do not claim complete Uptie IV validation.
EVIDENCE = {
    ('heishou-pack-mao-branch-adept-faust', '1', 'coin_count'): ('2', 'https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Mao_Branch_Adept_Faust', 'Skill 1 Blinkstep; two coin icons', 'Wiki listing shows two coins for Blinkstep.'),
    ('heishou-pack-mao-branch-adept-faust', '1', 'coin_power'): ('4', 'https://limcompanybuilder.wiki/identities/heishou-faust/', 'Skill 1 Blinkstep; skill stats row', 'Independent skills table shows Coin Power +4.'),
    ('heishou-pack-mao-branch-adept-faust', '3', 'coin_count'): ('3', 'https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Mao_Branch_Adept_Faust', 'Skill 3 Traceless to Sight and Sound Alike; three coin icons', 'Wiki listing shows three coins for the base Skill 3.'),
    ('heishou-pack-wu-branch-adept-yi-sang', '1', 'coin_count'): ('2', 'https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Wu_Branch_Adept_Yi_Sang', 'Skill 1 Cut Down and Trample; coin icons', 'Wiki listing shows two coins for the Skill 1.'),
    ('heishou-pack-wu-branch-adept-yi-sang', '1', 'coin_power'): ('4', 'https://gachabuilds.com/en/limbus-company/characters/heishou-pack-wu-branch-adept-yi-sang/', 'Skill 1 stats', 'Independent character listing shows Coin Power +4.'),
    ('heishou-pack-wu-branch-adept-yi-sang', '3', 'coin_count'): ('3', 'https://limbus-archive.com/db/id/10114', 'Cavalry\'s Vanguard Charge skill stats', 'Independent base skill listing shows three coins.'),
    ('heishou-pack-wu-branch-adept-yi-sang', '3', 'coin_power'): ('4', 'https://limbus-archive.com/db/id/10114', 'Cavalry\'s Vanguard Charge skill stats', 'Independent base skill listing shows Coin Power +4.'),
}


def main() -> int:
    print('=== STEP 591: IDENTITY CONFLICT EVIDENCE BATCH 1 ===')
    print('NETWORK: none; SEED/STAGING/OLD EVIDENCE MODIFIED: no')
    sources = sorted(DIR.glob('identity_conflict_evidence_*.csv'), key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not sources:
        print('ERROR: evidence registry from step 589 missing')
        return 2
    source = sources[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f)
        fields = reader.fieldnames
        rows = list(reader)
    required = {'source_slug', 'skill_slot', 'field', 'candidate_value', 'independent_field_status', 'independent_source_url', 'evidence_location', 'evidence_summary', 'evidence_checked_date', 'target_level_65_verified', 'full_identity_uptie_iv_verified', 'manual_action'}
    if not fields or not required.issubset(fields) or len(rows) != 22:
        print('ERROR: incompatible registry schema or conflict count')
        return 2
    keys = set()
    updated = []
    errors = []
    for row in rows:
        key = (row['source_slug'], row['skill_slot'], row['field'])
        if key in keys:
            errors.append('Duplicate key: ' + repr(key))
        keys.add(key)
        if key not in EVIDENCE:
            continue
        expected, url, location, summary = EVIDENCE[key]
        if row['candidate_value'].strip() != expected:
            errors.append('Source disagrees with local candidate: ' + repr(key))
            continue
        if row['independent_field_status'] != 'pending_independent_review':
            errors.append('Non-pending entry: ' + repr(key))
            continue
        if not re.match(r'^https://', url):
            errors.append('Invalid evidence URL: ' + repr(key))
            continue
        row['independent_field_status'] = 'cross_source_numeric_consistent_standard_unverified'
        row['independent_source_url'] = url
        row['evidence_location'] = location
        row['evidence_summary'] = summary + ' Does not independently establish target Level 65 or Uptie IV.'
        row['evidence_checked_date'] = '2026-11-21'
        row['target_level_65_verified'] = 'false'
        row['full_identity_uptie_iv_verified'] = 'false'
        row['manual_action'] = 'verify_uptie_iv_and_game_version_before_seed_merge'
        updated.append(key)
    if set(EVIDENCE) != set(updated):
        errors.append('Evidence keys missing or not uniquely updated: ' + repr(set(EVIDENCE) - set(updated)))
    if errors:
        for err in errors:
            print('ERROR:', err)
        print('FINAL: VALIDATION FAILED; NO OUTPUT')
        return 2
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    output = DIR / f'identity_conflict_evidence_{stamp}.csv'
    with output.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print('SOURCE:', source)
    print('OUTPUT:', output)
    print('TOTAL CONFLICTS:', len(rows))
    print('BATCH FIELDS UPDATED:', len(updated))
    print('=== EVIDENCE STATUS COUNTS ===')
    for status, count in sorted(Counter(row['independent_field_status'] for row in rows).items()):
        print(f'{status}: {count}')
    print('TARGET LEVEL 65 VERIFIED:', sum(row['target_level_65_verified'] == 'true' for row in rows))
    print('FULL UPTIE IV IDENTITIES VERIFIED:', sum(row['full_identity_uptie_iv_verified'] == 'true' for row in rows))
    print('VALIDATION ERRORS:', len(errors))
    print('FINAL: NEW EVIDENCE REGISTRY CREATED; NO SEED MERGE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
