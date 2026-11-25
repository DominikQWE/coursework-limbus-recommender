"""Step 595: record seven narrowly scoped cross-source coin-count observations.

Reads the newest identity conflict-evidence registry, validates field values and
pending statuses, then writes a NEW version. No network or seed modification.
Numbers are observed in the wiki skill blocks; multiple tier/variant blocks may
exist, so these observations do NOT establish the 65/Uptie IV target standard.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'
# (source_slug, skill_slot, field): (candidate value, independently inspected URL, evidence note)
EVIDENCE = {
    ('family-hierarch-candidate-ishmael', '3', 'coin_count'): (
        '1', 'https://limbuscompany.wiki.gg/wiki/Family_Hierarch_Candidate_Ishmael',
        'Skills > Crimson Spring: one Unbreakable Coin icon in the skill block.'),
    ('n-corp-ego-fell-bullet-yi-sang', '2', 'coin_count'): (
        '2', 'https://limbuscompany.wiki.gg/wiki/N_Corp._E.G.O%3A%3AFell_Bullet_Yi_Sang',
        'Skills > Punch Through: one normal Coin and one Unbreakable Coin; skill has multiple shown versions.'),
    ('n-corp-ego-fell-bullet-yi-sang', '3', 'coin_count'): (
        '2', 'https://limbuscompany.wiki.gg/wiki/N_Corp._E.G.O%3A%3AFell_Bullet_Yi_Sang',
        'Skills > Target Readjustment Fire: two Unbreakable Coins in a displayed skill block; other variants are present.'),
    ('lce-ego-ardor-blossom-star-faust', '2', 'coin_count'): (
        '3', 'https://limbuscompany.wiki.gg/wiki/LCE_E.G.O%3A%3AArdor_Blossom_Star_Faust',
        'Skills > E.G.O - A.B.S. Activation: two normal Coins plus one Unbreakable Coin; multiple skill tiers shown.'),
    ('lobotomy-ego-hornet-alteration-meursault', '3', 'coin_count'): (
        '4', 'https://limbuscompany.wiki.gg/wiki/Lobotomy_E.G.O%3A%3AHornet%E3%80%90Alteration%E3%80%91Meursault',
        'Skills > Field Test - Dust Spark: three normal Coins plus one Unbreakable Coin.'),
    ('n-corp-ego-contempt-awe-ryoshu', '2', 'coin_count'): (
        '2', 'https://limbuscompany.wiki.gg/wiki/N_Corp._E.G.O%3A%3AContempt%2C_Awe_Ry%C5%8Dsh%C5%AB',
        'Skills > Be Awed: one normal Coin and one Unbreakable Coin; skill variants/tier must still be reconciled.'),
    ('n-corp-ego-contempt-awe-ryoshu', '3', 'coin_count'): (
        '3', 'https://limbuscompany.wiki.gg/wiki/N_Corp._E.G.O%3A%3AContempt%2C_Awe_Ry%C5%8Dsh%C5%AB',
        'Skills > Awe, Contempt: two normal Coins plus one Unbreakable Coin; skill variants/tier must still be reconciled.'),
}
REQUIRED = {'source_slug', 'skill_slot', 'field', 'candidate_value', 'seed_value',
            'independent_field_status', 'independent_source_url', 'evidence_location',
            'evidence_summary', 'evidence_checked_date', 'target_level_65_verified',
            'full_identity_uptie_iv_verified', 'manual_action'}


def main() -> int:
    print('=== STEP 595: IDENTITY CONFLICT EVIDENCE BATCH 2 ===')
    print('NETWORK: none; INPUT/SEED/PRIOR REGISTRIES MODIFIED: no')
    files = sorted(DIR.glob('identity_conflict_evidence_*.csv'),
                   key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not files:
        print('ERROR: evidence registry missing')
        return 2
    source = files[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        fields = reader.fieldnames or []
        rows = list(reader)
    errors = []
    if len(rows) != 22 or not REQUIRED.issubset(fields):
        errors.append('Expected 22 rows and the full evidence schema')
    found = set()
    all_keys = set()
    for row in rows:
        key = (row.get('source_slug', ''), str(row.get('skill_slot', '')), row.get('field', ''))
        if key in all_keys:
            errors.append(f'Duplicate registry key: {key}')
        all_keys.add(key)
        if key not in EVIDENCE:
            continue
        expected, url, location = EVIDENCE[key]
        if row['candidate_value'] != expected:
            errors.append(f'Candidate value mismatch {key}: {row["candidate_value"]} vs {expected}')
            continue
        if row['independent_field_status'] != 'pending_independent_review':
            errors.append(f'Refusing to overwrite existing review {key}')
            continue
        found.add(key)
        row['independent_field_status'] = 'cross_source_numeric_consistent_standard_unverified'
        row['independent_source_url'] = url
        row['evidence_location'] = location
        row['evidence_summary'] = ('Wiki.gg visible coin icons are consistent with the LimbusDeck numeric candidate. '
                                   'This is a field-level observation, not an automated live scrape or '
                                   'verified Uptie IV / Level 65 or in-game certification.')
        row['evidence_checked_date'] = '2026-11-21'
        row['target_level_65_verified'] = 'false'
        row['full_identity_uptie_iv_verified'] = 'false'
        row['manual_action'] = 'review_exact_uptie_iv_and_skill_variants_before_seed_merge'
    if found != set(EVIDENCE):
        errors.append(f'Missing/unupdated target keys: {set(EVIDENCE) - found}')
    if errors:
        print('VALIDATION ERRORS:', len(errors))
        for error in errors[:20]:
            print('ERROR:', error)
        print('FINAL: VALIDATION FAILED; NOTHING WRITTEN')
        return 2
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    target = DIR / f'identity_conflict_evidence_{stamp}.csv'
    with target.open('x', encoding='utf-8-sig', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    print('SOURCE:', source)
    print('OUTPUT:', target)
    print('TOTAL CONFLICTS:', len(rows))
    print('FIELD EVIDENCE OBSERVATIONS ADDED:', len(found))
    print('=== STATUS COUNTS ===')
    for status, count in sorted(Counter(row['independent_field_status'] for row in rows).items()):
        print(f'{status}: {count}')
    print('LEVEL 65 VERIFIED:', sum(r['target_level_65_verified'] == 'true' for r in rows))
    print('FULL UPTIE IV VERIFIED:', sum(r['full_identity_uptie_iv_verified'] == 'true' for r in rows))
    print('VALIDATION ERRORS:', 0)
    print('FINAL: NEW EVIDENCE REGISTRY CREATED; TARGET STANDARD STILL UNVERIFIED; NO SEED MERGE')
    return 0


if __name__ == '__main__':
    sys.exit(main())
