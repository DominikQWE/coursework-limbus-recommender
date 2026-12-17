import re
from pathlib import Path

import requests

url = "https://limbusdeck.com/en/recommended-parties/ring-pointillist-focus"
h = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/122.0.0.0 Safari/537.36"}
html = requests.get(url, headers=h, timeout=35).text
out = Path("data/external/limbusdeck/_debug_party.txt")
lines: list[str] = []

for pat in ["party", "member", "bench", "lineup", "composition", "identities"]:
    if pat in html.lower():
        lines.append(f"contains {pat}")

# slug blocks near title
m = re.search(r"Ring Pointillist Comp.{0,2000}", html, re.I | re.S)
if m:
    lines.append(m.group(0)[:1500])

# find JSON-like arrays with identity slugs
for m in re.finditer(r'\{"slug":"[^"]+","name":"[^"]+"', html):
    lines.append(m.group(0)[:120])
    if len(lines) > 30:
        break

out.parent.mkdir(parents=True, exist_ok=True)
out.write_text("\n".join(lines), encoding="utf-8")
print("done", len(lines))
