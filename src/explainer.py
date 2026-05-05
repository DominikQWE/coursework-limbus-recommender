from __future__ import annotations


def explain_recommendation(row: dict) -> str:
    syn = float(row.get("syn", 0.0))
    aff = float(row.get("aff", 0.0))
    clh = float(row.get("clh", 0.0))
    sta = float(row.get("sta", 0.0))
    spd = float(row.get("spd", 0.0))
    dominant_status = str(row.get("dominant_status", "status"))

    parts = []
    metric_values = {"syn": syn, "aff": aff, "clh": clh, "sta": sta, "spd": spd}
    top_metric = max(metric_values, key=metric_values.get)

    if top_metric == "syn":
        parts.append(f"{dominant_status} synergy")

    if clh >= 0.6:
        parts.append("strong clash potential")
    if sta >= 0.55:
        parts.append("good stability")
    if aff >= 0.55:
        parts.append("resource coverage")
    if spd >= 0.55:
        parts.append("high speed")

    if not parts:
        return "This team has a balanced score across the core submetrics."

    if len(parts) == 1:
        return f"This team scores well mainly due to {parts[0]}."

    joined = ", ".join(parts[:-1]) + f" and {parts[-1]}"
    return f"This team scores well due to {joined}."
