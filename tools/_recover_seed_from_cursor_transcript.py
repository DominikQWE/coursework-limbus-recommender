"""
Recover identities_seed.csv by replaying Write(tool) scripts captured in a Cursor agent transcript.

Source: agent transcript JSONL (tools/*.py writes that touch identities_seed.csv).
Does not invent gameplay data — only re-executes stored automation.

Usage (from project root):
    python tools/_recover_seed_from_cursor_transcript.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
TRANSCRIPT = Path(
    r"C:\Users\feost\.cursor\projects\c-Users-feost-OneDrive-CNU-Education-coursework-limbus-recommender"
    r"\agent-transcripts\bf69e16f-8e84-4c71-bdc4-2cf0cd0cf2d1\bf69e16f-8e84-4c71-bdc4-2cf0cd0cf2d1.jsonl"
)


def main() -> int:
    if not TRANSCRIPT.is_file():
        print("Transcript not found:", TRANSCRIPT, file=sys.stderr)
        return 2

    events: list[tuple[int, Path, str]] = []
    for lineno, line in enumerate(TRANSCRIPT.open(encoding="utf-8"), 1):
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("role") != "assistant":
            continue
        msg = obj.get("message") or {}
        for block in msg.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") != "tool_use" or block.get("name") != "Write":
                continue
            inp = block.get("input") or {}
            path_str = inp.get("path") or ""
            contents = inp.get("contents")
            if contents is None or not path_str.lower().endswith(".py"):
                continue
            if "tools" not in path_str.replace("/", "\\").lower():
                continue
            if "identities_seed" not in contents and "identities_seed.csv" not in contents:
                continue
            rel = Path(path_str).name
            if rel.startswith("_verify"):
                continue
            events.append((lineno, Path(path_str), contents))

    events.sort(key=lambda t: t[0])
    print(f"Collected {len(events)} tool Write events touching identities_seed")

    first_line: dict[str, int] = {}
    latest_body: dict[str, str] = {}
    for lineno, abs_path, contents in events:
        name = abs_path.name
        if name not in first_line:
            first_line[name] = lineno
        latest_body[name] = contents

    run_order = sorted(first_line.items(), key=lambda kv: kv[1])

    tools_dir = PROJECT_ROOT / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)

    for name, first_lineno in run_order:
        contents = latest_body[name]
        out_path = tools_dir / name
        out_path.write_text(contents, encoding="utf-8")
        print(f"--- first@{first_lineno}: write+run {name} ({len(contents)} chars)")
        proc = subprocess.run(
            [sys.executable, str(out_path)],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.stdout.strip():
            print(proc.stdout[-1200:])
        if proc.stderr.strip():
            print("STDERR:", proc.stderr[-800:], file=sys.stderr)
        if proc.returncode != 0:
            print(f"FAILED {name} exit={proc.returncode}", file=sys.stderr)
            return proc.returncode

    seed = PROJECT_ROOT / "data" / "interim" / "identities_seed.csv"
    print("Final seed exists:", seed.is_file())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
