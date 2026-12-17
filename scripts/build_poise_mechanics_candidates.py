"""Step 612: conservative Poise evidence tagging from existing clause staging.

This script identifies candidate text patterns, NOT verified effects, numeric outputs,
or an in-game combat model. Read-only input; new timestamped output directory.
"""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "data" / "interim" / "identity_effect_clauses_staging"
OUTPUT_ROOT = ROOT / "data" / "interim" / "poise_mechanics_candidates"

# Candidate labels are provisional, not verified mechanics. Avoid counting
# Poise Count as a generic Poise gain and ally mentions as ally transfers.
PATTERNS = {
    "count_gain_candidate": re.compile(
        r"\b(?:gain|gains|apply|inflict|give|grants?)\b.{0,65}?\bpoise\s+count\b", re.I
    ),
    "poise_gain_candidate": re.compile(
        r"\b(?:gain|gains|apply|give|grants?)\b.{0,60}?\bpoise\b(?!\s+count\b)", re.I
    ),
    "ally_transfer_candidate": re.compile(
        r"\b(?:give|gives|grant|grants|apply|applies|inflict|inflicts)\b"
        r"(?=[^.]{0,130}?\bpoise\b)(?=[^.]{0,130}?\b(?:all(?:ied|ies)|teammates?)\b)[^.]{0,130}",
        re.I,
    ),
    "threshold_condition_candidate": re.compile(
        r"\b(?:at|if|when|while|for\s+every|per)\b.{0,65}?\bpoise\b", re.I
    ),
    "conditional_damage_or_power_candidate": re.compile(
        r"\bpoise\b.{0,150}?\b(?:damage|coin\s+power|crit(?:ical)?|attack\s+weight|atk\s+weight)\b"
        r"|\b(?:damage|coin\s+power|crit(?:ical)?|attack\s+weight|atk\s+weight)\b.{0,120}?\bpoise\b", re.I
    ),
}



def classify(text: str):
    labels = [
        name
        for name, pattern in PATTERNS.items()
        if pattern.search(text)
    ]

    ally = r"(?:ally|allies)"
    count = r"poise\s+count"

    # Direct Poise application to allies.
    # Direction and target must be explicit.
    target_first = re.search(
        rf"\bto\s+\d+\s+(?:other\s+)?{ally}\b"
        rf"[^.;:]{{0,120}}?"
        rf"\bapply\s*\+?\d+\s+(poise(?:\s+count)?)\b",
        text,
        re.I,
    )

    action_first = re.search(
        rf"\b(?:give|apply|grant)\s*\+?\d+\s+"
        rf"(poise(?:\s+(?:potency|count))?)\b"
        rf"[^.;:]{{0,100}}?"
        rf"\bto\s+\d+\s+(?:other\s+)?"
        rf"(?:[\w-]+\s+){{0,4}}?{ally}\b",
        text,
        re.I,
    )

    direct = target_first or action_first

    if direct:
        applied = direct.group(1).lower()

        if "count" in applied:
            labels.append("ally_poise_count_application")
        else:
            labels.append("ally_poise_application")

        # Combined Potency and Count application.
        if action_first and re.search(
            r"\bpoise\s+potency\s+and\s*"
            r"\+?\d+\s+poise\s+count\b",
            text,
            re.I,
        ):
            labels.append("ally_poise_count_application")

    # Ally receives additional Poise from their own effects.
    amplifier = re.search(
        rf"\b(?:\d+\s+)?{ally}\b"
        rf"(?P<between>[^.;:]{{0,80}}?)"
        rf"\bgains?\s*\+?\d+\s+more\s+poise"
        rf"(?:\s+count|\s+potency)?\b",
        text,
        re.I,
    )

    if amplifier and not re.search(
        r"\b(?:this\s+unit|defeated|killed)\b",
        amplifier.group("between"),
        re.I,
    ):
        labels.append("ally_poise_gain_amplification")

    # Self gains Poise Count in response to an ally's gain.
    if re.search(
        rf"\b(?:when|whenever|if)\b"
        rf"[^.;:]{{0,65}}?\b{ally}\b"
        rf"[^.;:]{{0,80}}?\bgains?\s*{count}\b"
        rf"[^.;:]{{0,70}}?"
        rf"\bthis\s+unit\s+gains?\s*\+?\d+\s+{count}\b",
        text,
        re.I,
    ):
        labels.append("self_poise_gain_from_ally_event")


    # Ally is the recipient of Poise or Poise Count.
    # Candidate classification only; conditions remain unverified.
    ally_subject = re.compile(
        r"\b(?:(?:\d+\s+)?(?:other\s+)?(?:ally|allies)"
        r"|(?:the\s+)?said\s+ally)\b",
        re.I,
    )

    for match in ally_subject.finditer(text):
        tail = text[match.end():match.end() + 170]

        gain = re.search(r"\bgains?\b", tail, re.I)
        if not gain:
            continue

        before_gain = tail[:gain.start()]

        # Do not confuse a reference to allies with self-gain.
        if re.search(
            r"\b(?:this\s+unit|defeated|killed|dies|dead)\b",
            before_gain,
            re.I,
        ):
            continue

        effects = tail[gain.end():gain.end() + 100]

        # Stop before another subject or conditional statement.
        effects = re.split(
            r"\b(?:this\s+unit|another\s+ally|when|whenever|if)\b",
            effects,
            maxsplit=1,
            flags=re.I,
        )[0]

        if re.search(
            r"\b\+?\d+\s+poise\b(?!\s+count\b)",
            effects,
            re.I,
        ):
            labels.append("ally_poise_application")

        if re.search(
            r"\b\+?\d+\s+poise\s+count\b",
            effects,
            re.I,
        ):
            labels.append("ally_poise_count_application")


    return list(dict.fromkeys(labels))



def load_records(path: Path):
    with path.open("r", encoding="utf-8") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSON at line {line_number}: {exc}") from exc
            if not isinstance(record, dict):
                raise ValueError(f"Expected object at line {line_number}")
            yield line_number, record



def main():
    sources = sorted(SOURCE_ROOT.glob("run_*/identity_effect_clauses.jsonl"))
    if not sources:
        raise FileNotFoundError("No staged identity effect clauses found")
    source = sources[-1]
    candidates = []
    counts = Counter()
    categories = Counter()
    for line_no, clause in load_records(source):
        counts["read"] += 1
        raw_text = clause.get("raw_clause_text")
        if not isinstance(raw_text, str):
            raise ValueError(f"Missing clause text at line {line_no}")
        if not re.search(r"\bpoise\b", raw_text, re.I):
            continue
        counts["poise_mentions"] += 1
        labels = classify(raw_text)
        for label in labels:
            categories[label] += 1
        if not labels:
            counts["unclassified"] += 1
        candidates.append({
            "source_component_key": clause.get("source_component_key"),
            "source_slug": clause.get("source_slug"),
            "source_group": clause.get("source_group"),
            "component_name": clause.get("component_name"),
            "clause_index": clause.get("clause_index"),
            "bracket_marker": clause.get("bracket_marker"),
            "raw_clause_text": raw_text,
            "source_url": clause.get("source_url"),
            "candidate_roles": labels,
            "review_status": "pending_semantic_review",
            "mechanics_verified": False,
            "target_standard_verified": False,
            "notes": "Multi-label text patterns only; no numeric interpretation or trigger validation",
        })

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8]
    output_dir = OUTPUT_ROOT / f"run_{run_id}"
    output_dir.mkdir(parents=True, exist_ok=False)
    result_path = output_dir / "poise_candidates.jsonl"
    with result_path.open("x", encoding="utf-8") as stream:
        for candidate in candidates:
            stream.write(json.dumps(candidate, ensure_ascii=False) + "\n")
    audit_path = output_dir / "audit.json"
    with audit_path.open("x", encoding="utf-8") as stream:
        json.dump({
            "input_file": str(source.relative_to(ROOT)),
            "total_clauses_read": counts["read"],
            "poise_mentions": counts["poise_mentions"],
            "without_candidate_role": counts["unclassified"],
            "candidate_role_counts": dict(categories),
            "mechanics_verified": False,
            "target_standard_verified": False,
            "warning": "Labels overlap and are not gameplay truth; review source HTML for ambiguity.",
            "source_files_modified": False,
        }, stream, ensure_ascii=False, indent=2)
    print("=== STEP 612: POISE CANDIDATE ROLE EXTRACTION ===")
    print("SOURCE:", source)
    print("CLAUSES READ:", counts["read"])
    print("POISE MENTIONS:", counts["poise_mentions"])
    print("WITH NO ROLE MATCH:", counts["unclassified"])
    print("CANDIDATE ROLE COUNTS (OVERLAP):", dict(categories))
    print("OUTPUT:", result_path)
    print("AUDIT:", audit_path)
    print("SEED/OPTIMIZER MODIFIED: no")
    print("FINAL: POISE CANDIDATES CREATED; SEMANTICS UNVERIFIED")


if __name__ == "__main__":
    main()
