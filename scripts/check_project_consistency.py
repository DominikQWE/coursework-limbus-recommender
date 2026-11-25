from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


REQUIRED_PATHS = [
    "README.md",
    "reports/coursework_limbus_report_ready_draft.docx",
    "reports/coursework_limbus_report_ready_draft.pdf",
    "docs/coursework_full_draft.md",
    "data/interim/identities_seed.csv",
    "data/interim/coursework_dataset_metrics.csv",
    "data/interim/final_demo_summary.csv",
    "data/interim/recommendation_evaluation_summary.csv",
    "src/recommender",
    "scripts/run_full_demo.py",
    "scripts/run_demo_summary.py",
    "scripts/check_project_consistency.py",
]


def main() -> int:
    missing: list[str] = []
    print("=== Project consistency check ===")
    for rel in REQUIRED_PATHS:
        p = PROJECT_ROOT / rel
        ok = p.exists()
        status = "OK" if ok else "WARN"
        print(f"[{status}] {rel}")
        if not ok:
            missing.append(rel)

    if missing:
        print("\nWarnings:")
        for rel in missing:
            print(f"- Missing: {rel}")
        print("\nRecommendation: додати/відновити відсутні файли перед захистом.")
        return 0

    print("\nAll required paths found.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
