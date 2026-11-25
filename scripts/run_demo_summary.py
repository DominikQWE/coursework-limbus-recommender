from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
INTERIM = PROJECT_ROOT / "data" / "interim"


def read_csv(path: Path) -> pd.DataFrame | None:
    if not path.is_file():
        return None
    return pd.read_csv(path, dtype=str).fillna("")


def metric_from_map(df: pd.DataFrame | None) -> dict[str, str]:
    out: dict[str, str] = {}
    if df is None or df.empty:
        return out
    if {"metric", "value"}.issubset(df.columns):
        for _, row in df.iterrows():
            out[str(row["metric"]).strip()] = str(row["value"]).strip()
    return out


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    final_demo = read_csv(INTERIM / "final_demo_summary.csv")
    eval_sum = read_csv(INTERIM / "recommendation_evaluation_summary.csv")
    m = metric_from_map(final_demo)

    print("=== Demo summary ===")
    print(f"demo_status: {m.get('demo_status', 'requires manual check')}")
    print(f"identity_rows: {m.get('identity_rows', 'requires manual check')}")
    print(f"verified/unverified: {m.get('verified_identity_rows', '?')}/{m.get('unverified_identity_rows', '?')}")
    print(f"best profile: {m.get('best_profile_by_proxy_score', 'requires manual check')}")
    print(f"best proxy: {m.get('best_proxy_score', 'requires manual check')}")
    print(f"weakest profile: {m.get('weakest_profile_by_proxy_score', 'requires manual check')}")
    print(f"weakest proxy: {m.get('weakest_proxy_score', 'requires manual check')}")

    if eval_sum is not None and not eval_sum.empty and "profile_id" in eval_sum.columns:
        print(f"evaluation profiles: {eval_sum['profile_id'].nunique()}")
    else:
        print("evaluation profiles: requires manual check")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
