"""Step 609: preserve source-described effect clauses without asserting semantics.

Reads the latest Identity component staging JSONL and produces a new, isolated
candidate clause layer plus an audit. No network or seed modification.
"""

import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = ROOT / "data" / "interim" / "identity_components_staging"
OUTPUT_ROOT = ROOT / "data" / "interim" / "identity_effect_clauses_staging"
TRIGGER = re.compile(r"\[([^\[\]\r\n]{1,80})\]")


def write_json(path: Path, data: object) -> None:
    with path.open("x", encoding="utf-8") as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)


def main() -> None:
    candidates = sorted(SOURCE_ROOT.glob("run_*/identity_components.jsonl"))
    if not candidates:
        raise RuntimeError("No Identity component staging JSONL found")
    source_path = candidates[-1]
    records = []
    issues = []
    read_count = 0
    counts = Counter()
    trigger_counts = Counter()

    with source_path.open("r", encoding="utf-8") as stream:
        for line_no, line in enumerate(stream, 1):
            if not line.strip():
                continue
            try:
                component = json.loads(line)
            except json.JSONDecodeError as exc:
                issues.append({"line": line_no, "error": "invalid_json", "detail": str(exc)})
                continue
            read_count += 1
            if not isinstance(component, dict) or not isinstance(component.get("original_data"), dict):
                issues.append({"line": line_no, "error": "invalid_component_structure"})
                continue
            original = component["original_data"]
            text = original.get("effects_text") if component.get("source_group") == "skills" else original.get("text")
            if not isinstance(text, str) or not text.strip():
                counts["missing_text"] += 1
                continue
            # This separates only explicit [bracketed] markers. Unbracketed text
            # remains intact, and marker meaning is not assumed or verified.
            markers = list(TRIGGER.finditer(text))
            segments = []
            if not markers:
                segments.append((None, text))
            else:
                if text[:markers[0].start()].strip():
                    segments.append((None, text[:markers[0].start()]))
                for index, marker in enumerate(markers):
                    end = markers[index + 1].start() if index + 1 < len(markers) else len(text)
                    segments.append((marker.group(1), text[marker.end():end]))
            for index, (marker, segment_text) in enumerate(segments):
                record = {
                    "source_component_key": component.get("entity_key"),
                    "source_slug": component.get("source_slug"),
                    "source_group": component.get("source_group"),
                    "component_name": component.get("name"),
                    "clause_index": index,
                    "bracket_marker": marker,
                    "raw_clause_text": segment_text.strip(),
                    "source_url": component.get("source_url"),
                    "interpretation_status": "unparsed_candidate",
                    "mechanics_verified": False,
                    "target_standard_verified": False,
                }
                records.append(record)
                counts["clauses"] += 1
                if marker is not None:
                    trigger_counts[marker] += 1
                    counts["bracketed_clauses"] += 1
                else:
                    counts["unbracketed_clauses"] += 1
            counts["components_with_text"] += 1

    if issues:
        print("=== STEP 609: SOURCE INPUT ERROR; NO OUTPUT WRITTEN ===")
        print("ISSUES:", len(issues))
        for issue in issues[:10]:
            print(issue)
        raise RuntimeError("Input integrity check failed")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "_" + uuid4().hex[:8]
    output_dir = OUTPUT_ROOT / f"run_{run_id}"
    output_dir.mkdir(parents=True, exist_ok=False)
    output_file = output_dir / "identity_effect_clauses.jsonl"
    with output_file.open("x", encoding="utf-8") as stream:
        for record in records:
            stream.write(json.dumps(record, ensure_ascii=False) + "\n")
    audit = {
        "input_file": str(source_path.relative_to(ROOT)),
        "components_read": read_count,
        "components_with_text": counts["components_with_text"],
        "components_without_text": counts["missing_text"],
        "candidate_clauses": counts["clauses"],
        "bracketed_clauses": counts["bracketed_clauses"],
        "unbracketed_clauses": counts["unbracketed_clauses"],
        "marker_counts": dict(trigger_counts.most_common()),
        "source_modified": False,
        "mechanics_verified": False,
        "target_standard_verified": False,
        "notes": "Bracket markers are textual labels, not mechanically verified triggers. Some text may contain multiple effects per clause.",
    }
    write_json(output_dir / "audit.json", audit)
    print("=== STEP 609: IDENTITY EFFECT CLAUSE CANDIDATES ===")
    print("SOURCE:", source_path)
    print("COMPONENTS READ:", read_count)
    print("COMPONENTS WITH TEXT:", counts["components_with_text"])
    print("COMPONENTS WITHOUT TEXT:", counts["missing_text"])
    print("CANDIDATE CLAUSES:", counts["clauses"])
    print("BRACKETED:", counts["bracketed_clauses"])
    print("UNBRACKETED:", counts["unbracketed_clauses"])
    print("TOP MARKERS:", trigger_counts.most_common(12))
    print("ISSUES: 0")
    print("OUTPUT:", output_file)
    print("AUDIT:", output_dir / "audit.json")
    print("SEED/OPTIMIZER MODIFIED: no")
    print("FINAL: CLAUSE CANDIDATES CREATED; SEMANTICS UNVERIFIED")


if __name__ == "__main__":
    main()
