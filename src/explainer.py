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
        parts.append(f"синергії навколо статусу {dominant_status}")

    if clh >= 0.6:
        parts.append("сильному clash potential")
    if sta >= 0.55:
        parts.append("хорошій стабільності")
    if aff >= 0.55:
        parts.append("хорошому покриттю ресурсів")
    if spd >= 0.55:
        parts.append("достатній швидкості")

    if not parts:
        return "Команда отримала збалансований результат за сукупністю основних субметрик."

    if len(parts) == 1:
        return f"Команда отримала хороший результат завдяки {parts[0]}."

    joined = ", ".join(parts[:-1]) + f" і {parts[-1]}"
    return f"Команда має високий бал завдяки {joined}."
