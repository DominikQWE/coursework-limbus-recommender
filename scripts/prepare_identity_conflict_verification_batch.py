"""Step 590: read-only evidence packet for the first independent Identity review batch.

Run from LimbusDiploma/main:
    python scripts/prepare_identity_conflict_verification_batch.py

Reads the latest evidence register. Does not fetch web pages, modify data, or
promote any verification status. Wiki links are navigation aids, not evidence.
"""
from __future__ import annotations

import csv
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY_DIR = ROOT / 'data' / 'interim' / 'identity_conflict_evidence'

BATCH = [
    ('heishou-pack-mao-branch-adept-faust',
     'https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Mao_Branch_Adept_Faust'),
    ('heishou-pack-wu-branch-adept-yi-sang',
     'https://limbuscompany.wiki.gg/wiki/Heishou_Pack_-_Wu_Branch_Adept_Yi_Sang'),
]


def main() -> int:
    print('=== STEP 590: IDENTITY INDEPENDENT-REVIEW BATCH 1 ===')
    print('MODE: READ ONLY; NO NETWORK; NO FILES CREATED OR MODIFIED')
    candidates = sorted(
        REGISTRY_DIR.glob('identity_conflict_evidence_*.csv'),
        key=lambda p: (p.stat().st_mtime_ns, p.name),
    )
    if not candidates:
        print('ERROR: No evidence registry found; complete step 589 first')
        return 2
    source = candidates[-1]
    with source.open('r', encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if len(rows) != 22:
        print(f'ERROR: Expected 22 conflicts; found {len(rows)}')
        return 2
    keys = [(r['source_slug'], r['skill_slot'], r['field']) for r in rows]
    if len(set(keys)) != len(keys):
        print('ERROR: Duplicate source/skill/field conflicts')
        return 2
    print('REGISTRY:', source)
    print('TOTAL CONFLICTS:', len(rows))
    print('STATUSES:', dict(sorted(Counter(r['independent_field_status'] for r in rows).items())))
    reviewed = 0
    for slug, wiki_url in BATCH:
        selected = sorted(
            [r for r in rows if r['source_slug'] == slug],
            key=lambda r: (int(r['skill_slot']), r['field']),
        )
        if not selected:
            print('ERROR: Missing batch Identity:', slug)
            return 2
        print('\n===', slug, '===')
        print('LIMBUSDECK:', selected[0].get('source_url') or 'UNKNOWN')
        print('WIKI.GG REVIEW CANDIDATE:', wiki_url)
        for r in selected:
            print(
                f"S{r['skill_slot']} {r['field']}: "
                f"seed={r['seed_value']} | candidate={r['candidate_value']} "
                f"| status={r['independent_field_status']} "
                f"| skill={r['source_skill_name']}"
            )
        reviewed += len(selected)
    print('\n=== REVIEW INSTRUCTIONS ===')
    print('Verify each field against the correct S1/S2/S3 at UPTIE IV.')
    print('Watch for skill variants, conditional power, and different historical versions.')
    print('Verify level 65 separately; skill base/coin values alone do not establish level.')
    print('Do NOT treat a suggested wiki link as verified evidence.')
    print('Do NOT modify seed or change registry statuses automatically.')
    print('BATCH CONFLICT FIELDS:', reviewed)
    print('FINAL: REVIEW PACKET READY; INDEPENDENT EVIDENCE STILL REQUIRED')
    return 0


if __name__ == '__main__':
    sys.exit(main())
