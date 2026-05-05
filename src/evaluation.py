from __future__ import annotations

from collections import Counter


def diversity_by_members(recommendations_df) -> float:
    if recommendations_df.empty:
        return 0.0

    unique_ids = set()
    total_slots = 0
    for members in recommendations_df["members"].astype(str):
        ids = [m.strip() for m in members.split(",") if m.strip()]
        unique_ids.update(ids)
        total_slots += len(ids)

    if total_slots == 0:
        return 0.0
    return float(len(unique_ids) / total_slots)


def archetype_distribution(recommendations_df) -> dict:
    if recommendations_df.empty:
        return {}

    counts = Counter(recommendations_df["dominant_status"].astype(str))
    total = sum(counts.values())
    return {k: v / total for k, v in counts.items()}
