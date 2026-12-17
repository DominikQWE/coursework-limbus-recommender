"""Read-only inspection of two live LimbusDeck E.G.O page layout variants.

Run from the project root:
    python scripts/inspect_ego_html_variants.py

No project files or datasets are written.
"""
from __future__ import annotations

import csv
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / 'data/interim/limbusdeck_ego_catalog_current.csv'
TARGETS = ('bodysack-heathcliff', 'aedd-gregor')


def preview(node, limit=500):
    if node is None:
        return '<ABSENT>'
    return node.get_text(' ', strip=True)[:limit]


def main():
    print('=== STEP 565: EGO HTML LAYOUT VARIANT INSPECTION ===')
    with CATALOG.open(encoding='utf-8-sig', newline='') as stream:
        catalog = {row['source_slug']: row for row in csv.DictReader(stream)}
    session = requests.Session()
    session.headers['User-Agent'] = 'Mozilla/5.0 (Diploma research; structural inspection)'

    for slug in TARGETS:
        if slug not in catalog:
            raise SystemExit(f'STOP: Missing catalog slug: {slug}')
        url = catalog[slug]['source_url']
        if urlparse(url).hostname != 'limbusdeck.com':
            raise SystemExit(f'STOP: Unexpected domain in URL for {slug}')
        response = session.get(url, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.content, 'html.parser')
        print('\n' + '=' * 64)
        print('SLUG:', slug)
        print('HTTP:', response.status_code)
        print('TITLE:', preview(soup.select_one('h1')))
        print('PAGE GRADE:', catalog[slug]['grade'])

        skills = soup.select_one('section#skills')
        print('\nSKILLS SECTION PRESENT:', skills is not None)
        if skills is not None:
            print('SKILLS H3:', [preview(h) for h in skills.select('h3')])
            tabs = skills.select('[role="tab"]')
            panels = skills.select('[role="tabpanel"]')
            print('TABS:', len(tabs), 'PANELS:', len(panels))
            print('TAB STATES:', [(preview(tab), tab.get('data-state'), tab.get('aria-selected')) for tab in tabs])
            print('PANEL STATES:', [(panel.get('data-state'), panel.has_attr('hidden'), len(preview(panel, 10000))) for panel in panels])
            print('SKILLS TEXT:', preview(skills, 900))
            print('SKILLS FIRST H3 PARENT HTML:', str(skills.select_one('h3').parent)[:1100] if skills.select_one('h3') else '<ABSENT>')

        corrosion = soup.select_one('section#corrosion')
        print('\nCORROSION SECTION PRESENT:', corrosion is not None)
        print('CORROSION H3:', [preview(h) for h in corrosion.select('h3')] if corrosion else [])
        print('CORROSION TEXT:', preview(corrosion, 400))

        hero = soup.select_one('section#hero')
        hero_text = preview(hero, 2000)
        print('\nHERO HAS SANITY LABEL:', 'Sanity' in hero_text)
        print('HERO TEXT:', hero_text[:600])

    print('\n=== FINAL STATUS ===')
    print('Read-only inspection completed; no files modified')
    print('Threadspin IV not verified')


if __name__ == '__main__':
    main()
