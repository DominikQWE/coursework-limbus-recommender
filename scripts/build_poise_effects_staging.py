
import json
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from src.mechanics.poise_candidate_adapter import (
    split_poise_candidate,
)


ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    ROOT
    / "data/interim/poise_mechanics_candidates"
    / "run_20261121T134843Z_22bfeeb8"
    / "poise_candidates.jsonl"
)

OUTPUT_ROOT = (
    ROOT / "data/interim/mechanic_effects_staging"
)


def main():
    if not INPUT_FILE.is_file():
        raise FileNotFoundError(INPUT_FILE)

    effects = []
    ids = set()
    role_counts = Counter()
    type_counts = Counter()
    recipient_counts = Counter()
    candidate_clauses_read = 0
    split_candidate_clauses = 0

    with INPUT_FILE.open(encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            row = json.loads(line)

            try:
                clause_effects = split_poise_candidate(row)
            except (KeyError, ValueError, TypeError) as exc:
                raise ValueError(
                    f"Invalid candidate at line {line_number}"
                ) from exc

            candidate_clauses_read += 1
            if len(clause_effects) > 1:
                split_candidate_clauses += 1

            for effect in clause_effects:
                if effect.effect_id in ids:
                    raise ValueError(
                        f"Duplicate effect ID: {effect.effect_id}"
                    )

                ids.add(effect.effect_id)
                effects.append(effect.to_dict())

                type_counts[effect.effect_type] += 1
                recipient_counts[effect.recipient] += 1

            for role in set(
                row.get("candidate_roles") or []
            ):
                role_counts[role] += 1

    run_id = (
        datetime.now(timezone.utc).strftime(
            "%Y%m%dT%H%M%SZ"
        )
        + "_"
        + uuid4().hex[:8]
    )

    output_dir = OUTPUT_ROOT / f"run_{run_id}"
    output_dir.mkdir(
        parents=True,
        exist_ok=False,
    )

    output_file = output_dir / "mechanic_effects.jsonl"

    with output_file.open(
        "x", encoding="utf-8"
    ) as file:
        for effect in effects:
            file.write(
                json.dumps(
                    effect,
                    ensure_ascii=False,
                ) + "\n"
            )

    audit = {
        "source_file": str(
            INPUT_FILE.relative_to(ROOT)
        ),
        "candidate_clauses_read": candidate_clauses_read,
        "split_candidate_clauses": split_candidate_clauses,
        "effects_created": len(effects),
        "unique_effect_ids": len(ids),
        "effect_types": dict(type_counts),
        "recipients": dict(recipient_counts),
        "candidate_roles": dict(role_counts),
        "all_mechanics_verified": False,
        "target_standard_verified": False,
        "source_modified": False,
        "seed_modified": False,
        "optimizer_modified": False,
    }

    audit_file = output_dir / "audit.json"

    with audit_file.open(
        "x", encoding="utf-8"
    ) as file:
        json.dump(
            audit,
            file,
            ensure_ascii=False,
            indent=2,
        )

    print(
        "=== STEP 631: POISE MECHANIC EFFECTS STAGING ==="
    )
    print("SOURCE:", INPUT_FILE)
    print("CANDIDATE CLAUSES READ:", candidate_clauses_read)
    print("SPLIT CANDIDATE CLAUSES:", split_candidate_clauses)
    print("EFFECTS CREATED:", len(effects))
    print("UNIQUE EFFECT IDS:", len(ids))
    print("EFFECT TYPES:", dict(type_counts))
    print("RECIPIENTS:", dict(recipient_counts))
    print("OUTPUT:", output_file)
    print("AUDIT:", audit_file)
    print("SEED/OPTIMIZER MODIFIED: no")

    if candidate_clauses_read != 446:
        print(
            "FINAL: STAGING CREATED; "
            "UNEXPECTED INPUT COUNT — REVIEW REQUIRED"
        )
    else:
        print(
            "FINAL: MECHANIC EFFECT CANDIDATES CREATED; "
            "SEMANTICS UNVERIFIED"
        )


if __name__ == "__main__":
    main()
