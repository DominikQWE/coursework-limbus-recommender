"""Read-only, narrowly scoped cross-source checks of two E.G.O candidates.

Reference data (manually reviewed, not scraped):
https://limbuscompany.wiki.gg/wiki/AEDD_Gregor
https://limbuscompany.wiki.gg/wiki/Bodysack_Heathcliff

These checks are *candidate corroboration*, not automated proof of game version,
source completeness, or Threadspin IV across the catalog.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STAGING_ROOT = ROOT / "data" / "interim" / "limbusdeck_ego_staging"
SLUGS = ("aedd-gregor", "bodysack-heathcliff")

EXPECTED = {
    "aedd-gregor": {
        "awakening": {"base_power": 22, "coin_power": 5, "coin_count": 1},
        "corrosion": {"base_power": 24, "coin_power": 7, "coin_count": 1},
        "awakening_terms": ("Gain +10 Charge Count", "Inflict 15 Spark Discharge"),
        "corrosion_terms": ("Gain +10 Charge Count", "Inflict 15 Spark Discharge"),
        "source": "https://limbuscompany.wiki.gg/wiki/AEDD_Gregor",
    },
    "bodysack-heathcliff": {
        "awakening": {"base_power": 15, "coin_power": 9, "coin_count": 1},
        "corrosion": None,
        "awakening_terms": ("[On Kill] Gain 2 Attack Power Up",),
        "corrosion_terms": (),
        "source": "https://limbuscompany.wiki.gg/wiki/Bodysack_Heathcliff",
    },
}


def latest_complete_run() -> Path:
    candidates = sorted(STAGING_ROOT.glob("run_*_n117"), reverse=True)
    for candidate in candidates:
        if all((candidate / "json" / f"{slug}.json").is_file() for slug in SLUGS):
            return candidate
    raise FileNotFoundError("No n117 staging run containing both reference E.G.O found")


def collapse(value: str) -> str:
    return " ".join((value or "").split()).casefold()


def main() -> int:
    run_dir = latest_complete_run()
    print("=== STEP 574: E.G.O CROSS-SOURCE SPOT CHECK (ABSENCE-AWARE) ===")
    print("STAGING:", run_dir)
    print("READ-ONLY: yes")
    failures = []
    checks = 0
    for slug in SLUGS:
        reference = EXPECTED[slug]
        payload = json.loads((run_dir / "json" / f"{slug}.json").read_text(encoding="utf-8-sig"))
        parsed = payload.get("parsed", {})
        print("\n===", slug, "===")
        print("SECONDARY SOURCE:", reference["source"])
        for kind in ("awakening", "corrosion"):
            expected_numeric = reference[kind]
            actual = parsed.get(kind)
            if expected_numeric is None:
                # The reusable parser represents absent sections explicitly,
                # rather than returning None. An absent source section must not
                # be confused with a skill that failed numeric extraction.
                if actual is None:
                    absent = True  # Backward compatibility with older schema.
                elif isinstance(actual, dict):
                    absent = (
                        actual.get("extraction_status") == "absent_in_source"
                        and actual.get("numeric") is None
                        and not actual.get("description_raw")
                    )
                else:
                    absent = False
                status = "PASS" if absent else "REVIEW"
                checks += 1
                print(kind.upper(), "absent in source:", status)
                if status != "PASS":
                    failures.append(f"{slug}: {kind} not marked absent_in_source")
                continue
            if not isinstance(actual, dict):
                failures.append(f"{slug}: missing {kind} block")
                print(kind.upper(), "MISSING")
                continue
            num = actual.get("numeric") or {}
            for field, value in expected_numeric.items():
                checks += 1
                actual_value = num.get(field)
                status = "PASS" if actual_value == value else "REVIEW"
                print(f"{kind}.{field}: {actual_value!r} vs {value!r}: {status}")
                if status != "PASS":
                    failures.append(f"{slug}: {kind}.{field}")
            raw = collapse(actual.get("description_raw"))
            for term in reference[kind + "_terms"]:
                checks += 1
                found = collapse(term) in raw
                print(f"{kind} contains {term!r}:", "PASS" if found else "REVIEW")
                if not found:
                    failures.append(f"{slug}: {kind} missing effect {term}")
        print("TARGET STANDARD VERIFIED IN PARSER:", (parsed.get("source_standard") or {}).get("threadspin_iv_verified"))

    print("\nCHECKS:", checks)
    print("REVIEW ITEMS:", len(failures))
    for item in failures:
        print("-", item)
    print("FINAL:", "SPOT-CHECK CONSISTENT" if not failures else "MANUAL REVIEW REQUIRED")
    print("IMPORTANT: no game verification, no metadata/status mutation, no general 117/117 Threadspin conclusion")
    return 0 if not failures else 1


if __name__ == "__main__":
    raise SystemExit(main())
