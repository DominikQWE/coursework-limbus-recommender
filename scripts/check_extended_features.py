from __future__ import annotations

import json
import sys
from pathlib import Path


project_root = Path(__file__).resolve().parent.parent
if str(project_root) not in sys.path:
    sys.path.insert(0, str(project_root))

from src.data_loader import load_identities
from src.feature_engineering import build_extended_team_features


def main() -> None:
    dataset_path = project_root / "data" / "raw" / "identities_sample.csv"

    df = load_identities(str(dataset_path))
    team_df = df.head(5).copy()

    features = build_extended_team_features(team_df)
    print("=== Extended team features (MVP 0.6) ===")
    print(json.dumps(features, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

