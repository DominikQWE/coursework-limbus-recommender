from __future__ import annotations


def normalize(value, min_value, max_value) -> float:
    if max_value <= min_value:
        return 0.0
    scaled = (value - min_value) / (max_value - min_value)
    return float(min(1.0, max(0.0, scaled)))


def synergy_score(features: dict) -> float:
    base = normalize(features.get("status_hhi", 0.0), 0.0, 1.0)
    dominant = features.get("dominant_status", "burn")
    dominant_total = features.get(f"total_{dominant}", 0.0)
    bonus = 0.15 if dominant_total >= 5 else 0.0
    return float(min(1.0, base + bonus))


def affinity_score(features: dict) -> float:
    return normalize(features.get("sin_balance_sum", 0.0), 0.0, 60.0)


def clash_score(features: dict) -> float:
    return normalize(features.get("clash_mean", 0.0), 8.0, 18.0)


def stability_score(features: dict) -> float:
    return normalize(features.get("hp_mean", 0.0), 120.0, 220.0)


def speed_score(features: dict) -> float:
    return normalize(features.get("speed_mean", 0.0), 1.0, 8.0)


def pseudo_score(features: dict) -> dict:
    syn = synergy_score(features)
    aff = affinity_score(features)
    clh = clash_score(features)
    sta = stability_score(features)
    spd = speed_score(features)

    final_score = 0.35 * syn + 0.25 * aff + 0.20 * clh + 0.12 * sta + 0.08 * spd

    return {
        "syn": float(syn),
        "aff": float(aff),
        "clh": float(clh),
        "sta": float(sta),
        "spd": float(spd),
        "final_score": float(final_score),
    }
