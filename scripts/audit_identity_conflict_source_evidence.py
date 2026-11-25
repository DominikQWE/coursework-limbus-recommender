"""STEP 587: read-only source-evidence audit for registered Identity conflicts.

Run from main/: python scripts/audit_identity_conflict_source_evidence.py
Does not resolve mismatches, change datasets, or verify Level 65/Uptie IV.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / 'data' / 'interim'
BATCH = INTERIM / 'limbusdeck_batch'
STAGING = INTERIM / 'limbusdeck_identity_numeric_staging'


def newest_staging():
    files = list(STAGING.glob('identity_numeric_review_*.csv'))
    return max(files, key=lambda p: (p.stat().st_mtime_ns, p.name)) if files else None


def read_csv(path):
    with path.open('r', encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


def local_snapshot_path(obj):
    snapshot = obj.get('source_snapshot') or {}
    relative = snapshot.get('html_file') if isinstance(snapshot, dict) else None
    if not relative or not isinstance(relative, str):
        return None
    candidate = (ROOT / relative).resolve()
    if not candidate.is_relative_to(ROOT.resolve()):
        return None
    return candidate


def calculator_tuple(skill):
    link = skill.get('clash_calculator_href') or ''
    if not link:
        return None
    params = parse_qs(urlparse(link).query)
    fields = params.get('a', [])
    if len(fields) != 1:
        return None
    try:
        return tuple(int(v.strip()) for v in fields[0].split(','))
    except ValueError:
        return None


def main():
    print('=== STEP 587: IDENTITY CONFLICT SOURCE-EVIDENCE AUDIT ===')
    print('READ ONLY: yes; NETWORK: none; FILES CREATED/MODIFIED: none')
    path = newest_staging()
    if path is None:
        print('ERROR: missing Identity numeric staging CSV')
        return 2
    print('STAGING:', path)
    rows = read_csv(path)
    conflicts = [r for r in rows if r.get('comparison_status') == 'registered_mismatch']
    if not conflicts:
        print('ERROR: no registered mismatches in staging')
        return 2
    groups = defaultdict(list)
    for r in conflicts:
        groups[r['source_slug']].append(r)
    print('REGISTERED CONFLICT ROWS:', len(conflicts))
    print('IDENTITIES WITH CONFLICTS:', len(groups))
    errors = []
    warnings = []
    sha_valid = 0
    html_skill_name_present = 0
    html_skill_name_missing = 0
    calculator_matches = 0
    calculator_unavailable = 0
    alv_counts = Counter()
    alv_varies = []
    negative_coin = []
    all_json = sorted(BATCH.glob('*.json'))
    for jp in all_json:
        try:
            data = json.loads(jp.read_text(encoding='utf-8-sig'))
            skills = data.get('skills', [])
            alvs = []
            for skill in skills:
                alv = skill.get('clash_calculator_alv')
                if alv is not None:
                    alv_counts[str(alv)] += 1
                    alvs.append(str(alv))
                power = skill.get('coin_power')
                if isinstance(power, (int, float)) and power < 0:
                    negative_coin.append((jp.stem, skill.get('slot'), power))
            if len(set(alvs)) > 1:
                alv_varies.append(jp.stem)
        except (OSError, UnicodeError, ValueError, TypeError) as exc:
            errors.append(f'JSON read failure {jp.name}: {exc}')
    print('\n=== CANDIDATE METADATA (NOT IDENTITY LEVEL) ===')
    print('CANDIDATE JSON FILES:', len(all_json))
    print('CLASH CALCULATOR ALV DISTRIBUTION:', dict(sorted(alv_counts.items(), key=lambda x: int(x[0]))))
    print('CANDIDATES WITH DIFFERENT ALV ACROSS SKILLS:', len(alv_varies))
    print('NOTE: clash_calculator_alv is NOT proof of Identity level or Uptie tier')
    print('NEGATIVE COIN POWER SKILL RECORDS:', len(negative_coin))
    print('\n=== REGISTERED CONFLICT SOURCE CHECKS ===')
    for slug, items in sorted(groups.items()):
        jp = BATCH / (slug + '.json')
        if not jp.is_file():
            errors.append(f'missing candidate JSON: {slug}')
            continue
        try:
            obj = json.loads(jp.read_text(encoding='utf-8-sig'))
            skills = {str(s.get('slot')): s for s in obj['skills']}
            html_path = local_snapshot_path(obj)
            snapshot = obj.get('source_snapshot') or {}
            expected_sha = str(snapshot.get('sha256') or snapshot.get('html_sha256') or '').lower()
            html = None
            if html_path is None or not html_path.is_file():
                warnings.append(f'HTML snapshot unavailable: {slug}')
                integrity = 'HTML_NOT_FOUND'
            else:
                raw = html_path.read_bytes()
                got_sha = hashlib.sha256(raw).hexdigest()
                integrity = 'SHA_PASS' if got_sha == expected_sha else 'SHA_MISMATCH'
                if got_sha != expected_sha:
                    errors.append(f'HTML SHA256 mismatch: {slug}')
                else:
                    sha_valid += 1
                html = raw.decode('utf-8', errors='replace')
            print(f'\n{slug} | {integrity}')
            for r in sorted(items, key=lambda x: (int(x['skill_slot']), x['field'])):
                slot = r['skill_slot']
                skill = skills.get(slot)
                if skill is None:
                    errors.append(f'missing skill S{slot}: {slug}')
                    continue
                actual = str(skill.get(r['field'], ''))
                if actual != r['candidate_value']:
                    errors.append(f'candidate changed: {slug} S{slot} {r["field"]}: {actual} != {r["candidate_value"]}')
                name = str(skill.get('name') or '')
                present = html is not None and bool(name) and name in html
                if html is not None:
                    if present:
                        html_skill_name_present += 1
                    else:
                        html_skill_name_missing += 1
                calc = calculator_tuple(skill)
                expected = tuple(skill.get(field) for field in ('base_power', 'coin_power', 'coin_count'))
                if calc is None:
                    calculator_unavailable += 1
                    calc_status = 'NO_CALCULATOR_TUPLE'
                elif calc == expected:
                    calculator_matches += 1
                    calc_status = 'CALC_TUPLE_MATCH'
                else:
                    errors.append(f'calculator tuple mismatch: {slug} S{slot}: {calc} vs {expected}')
                    calc_status = 'CALC_TUPLE_MISMATCH'
                print(f'  S{slot} {r["field"]}: seed={r["seed_value"]} candidate={r["candidate_value"]}; '
                      f'name={name[:76]!r}; in_html={"YES" if present else "NO" if html is not None else "UNKNOWN"}; '
                      f'{calc_status}; alv={skill.get("clash_calculator_alv", "UNKNOWN")}; '
                      f'review={r.get("conflict_review_status", "UNKNOWN")}')
        except (OSError, UnicodeError, ValueError, TypeError, KeyError) as exc:
            errors.append(f'cannot audit {slug}: {exc}')
    print('\n=== SUMMARY ===')
    print('CONFLICT IDENTITIES WITH VALID HTML SHA256:', sha_valid, '/', len(groups))
    print('CONFLICT ROWS WITH SKILL NAME FOUND IN HTML:', html_skill_name_present)
    print('CONFLICT ROWS WITH NAME NOT FOUND:', html_skill_name_missing)
    print('CONFLICT ROWS WITH MATCHING CALCULATOR INPUT TUPLE:', calculator_matches)
    print('CONFLICT ROWS WITHOUT CALCULATOR TUPLE:', calculator_unavailable)
    print('WARNINGS:', len(warnings))
    for msg in warnings[:10]:
        print('WARNING:', msg)
    print('INTEGRITY ERRORS:', len(errors))
    for msg in errors[:15]:
        print('ERROR:', msg)
    print('TARGET LEVEL 65 / UPTIE IV VERIFIED: no')
    print('FINAL:', 'SOURCE SNAPSHOT CHECK COMPLETE; MANUAL CONFLICT REVIEW PENDING' if not errors else 'SOURCE INTEGRITY REVIEW REQUIRED')
    return 1 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())
