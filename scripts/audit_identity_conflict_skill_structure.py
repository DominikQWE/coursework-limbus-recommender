"""STEP 588: read-only skill-name/slot audit for conflicted Identity snapshots.

Run from project main/: python scripts/audit_identity_conflict_skill_structure.py
No network, no file writes, no dataset changes, no Level/Uptie verification.
"""
from __future__ import annotations

import csv
import hashlib
import html
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
INTERIM = ROOT / 'data' / 'interim'
BATCH = INTERIM / 'limbusdeck_batch'
STAGING = INTERIM / 'limbusdeck_identity_numeric_staging'


def normalized(value: str) -> str:
    value = html.unescape(str(value))
    value = unicodedata.normalize('NFKC', value)
    value = value.replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    return re.sub(r'\s+', ' ', value).strip().casefold()


def short(value: str, limit: int = 105) -> str:
    return value if len(value) <= limit else value[:limit - 3] + '...'


def get_section_skill_titles(soup: BeautifulSoup) -> list[str]:
    # The source page has a heading <h2>Skills</h2> followed by <h3> skill names.
    # Stop at the next <h2> to avoid Defense Skill and Passives.
    heading = next((h for h in soup.find_all('h2') if normalized(h.get_text(' ', strip=True)) == 'skills'), None)
    if heading is None:
        return []
    names = []
    for item in heading.next_elements:
        tag_name = getattr(item, 'name', None)
        if tag_name == 'h2':
            break
        if tag_name == 'h3':
            title = item.get_text(' ', strip=True)
            if title:
                names.append(title)
    return names


def snapshot_location(data: dict) -> Path | None:
    snap = data.get('source_snapshot') or {}
    rel = snap.get('html_file')
    if not isinstance(rel, str) or not rel:
        return None
    target = (ROOT / rel).resolve()
    return target if target.is_relative_to(ROOT.resolve()) else None


def main() -> int:
    print('=== STEP 588: IDENTITY CONFLICT SKILL STRUCTURE AUDIT ===')
    print('READ ONLY: yes; NETWORK: none; FILES CREATED OR MODIFIED: none')
    staged = sorted(STAGING.glob('identity_numeric_review_*.csv'),
                    key=lambda p: (p.stat().st_mtime_ns, p.name))
    if not staged:
        print('ERROR: no identity numeric staging found')
        return 2
    path = staged[-1]
    print('STAGING:', path)
    with path.open('r', newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    by_slug = defaultdict(list)
    for row in rows:
        if row.get('comparison_status') == 'registered_mismatch':
            by_slug[row['source_slug']].append(row)
    errors = []
    exact_slots = 0
    normalized_slots = 0
    other_slots = 0
    suspicious = []
    valid_snapshots = 0
    print('CONFLICT IDENTITIES:', len(by_slug))
    print('CONFLICT FIELD ROWS:', sum(map(len, by_slug.values())))
    print('\n=== SOURCE SKILLS VS EXTRACTED CANDIDATES ===')
    for slug, conflicts in sorted(by_slug.items()):
        jp = BATCH / f'{slug}.json'
        if not jp.is_file():
            errors.append(f'missing JSON: {slug}')
            continue
        try:
            data = json.loads(jp.read_text(encoding='utf-8-sig'))
            src = snapshot_location(data)
            if src is None or not src.is_file():
                errors.append(f'missing source HTML: {slug}')
                continue
            raw = src.read_bytes()
            expected = (data.get('source_snapshot') or {}).get('sha256', '')
            if hashlib.sha256(raw).hexdigest().lower() != str(expected).lower():
                errors.append(f'SHA256 mismatch: {slug}')
                continue
            valid_snapshots += 1
            soup = BeautifulSoup(raw, 'html.parser')
            source_names = get_section_skill_titles(soup)
            candidate_skills = sorted(data.get('skills', []), key=lambda s: int(s.get('slot', 0)))
            print(f'\n{slug} | source Skill h3={len(source_names)} | JSON skills={len(candidate_skills)} | SHA_PASS')
            if len(source_names) < 3 or len(candidate_skills) != 3:
                errors.append(f'unexpected skill count: {slug} HTML={len(source_names)} JSON={len(candidate_skills)}')
                continue
            for skill in candidate_skills:
                idx = int(skill['slot']) - 1
                source_name = source_names[idx] if 0 <= idx < len(source_names) else ''
                candidate_name = str(skill.get('name') or '')
                if candidate_name == source_name:
                    flag = 'EXACT'; exact_slots += 1
                elif normalized(candidate_name) == normalized(source_name):
                    flag = 'NORMALIZED_MATCH'; normalized_slots += 1
                else:
                    flag = 'DIFF_REVIEW'; other_slots += 1
                if len(candidate_name) >= 65 or candidate_name.endswith((',', ';')):
                    suspicious.append((slug, skill['slot'], candidate_name))
                    flag += ' LONG_OR_SENTENCE_LIKE_TITLE'
                print(f'  S{skill["slot"]}: {flag}')
                if 'DIFF_REVIEW' in flag:
                    print('    HTML:', repr(short(source_name)))
                    print('    JSON:', repr(short(candidate_name)))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append(f'{slug}: {exc}')
    print('\n=== SUMMARY ===')
    print('VALID SOURCE HTML SHA256:', valid_snapshots, '/', len(by_slug))
    print('SKILL SLOT EXACT:', exact_slots)
    print('SKILL SLOT NORMALIZED MATCH:', normalized_slots)
    print('SKILL SLOT DIFFERENCES REQUIRING REVIEW:', other_slots)
    print('LONG/SENTENCE-LIKE NAMES (HEURISTIC):', len(suspicious))
    for slug, slot, name in suspicious[:15]:
        print(f'  - {slug} S{slot}: {short(name)!r}')
    print('ERROR COUNT:', len(errors))
    for err in errors[:12]:
        print('ERROR:', err)
    print('IMPORTANT: HTML+JSON agreement is internal source consistency, NOT game/Level 65/Uptie IV verification')
    print('DATASETS MODIFIED: no')
    print('FINAL:', 'SOURCE SKILL STRUCTURE AUDIT COMPLETE; SEMANTIC REVIEW PENDING' if not errors else 'SOURCE STRUCTURE REVIEW REQUIRED')
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
