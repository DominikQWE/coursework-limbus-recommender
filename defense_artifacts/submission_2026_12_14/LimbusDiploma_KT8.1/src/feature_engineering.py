from __future__ import annotations

from collections import Counter

import pandas as pd


SIN_TYPES = ["wrath", "lust", "gluttony", "sloth", "gloom", "pride", "envy"]
STATUS_TYPES = ["burn", "bleed", "rupture", "sinking", "poise", "tremor", "charge"]
ATTACK_TYPES = ["slash", "pierce", "blunt"]


def _split_tags(value) -> list[str]:
    if value is None:
        return []
    text = str(value).strip()
    if not text:
        return []
    return [part.strip().lower() for part in text.split(",") if part.strip()]


def compute_sin_generation_vector(team_df: pd.DataFrame) -> dict:
    """Рахує генерацію гріхів на базі skill_1_sin/skill_2_sin/skill_3_sin."""
    counter = Counter({sin: 0 for sin in SIN_TYPES})
    for col in ["skill_1_sin", "skill_2_sin", "skill_3_sin"]:
        if col not in team_df.columns:
            continue
        for sin_value in team_df[col].astype(str):
            sin = sin_value.strip().lower()
            if sin in counter:
                counter[sin] += 1
    return {k: float(v) for k, v in counter.items()}


def compute_attack_type_distribution(team_df: pd.DataFrame) -> dict:
    """Повертає розподіл типів атак команди."""
    counter = Counter({attack: 0 for attack in ATTACK_TYPES})
    for col in ["skill_1_attack_type", "skill_2_attack_type", "skill_3_attack_type"]:
        if col not in team_df.columns:
            continue
        for attack_value in team_df[col].astype(str):
            attack = attack_value.strip().lower()
            if attack in counter:
                counter[attack] += 1
    total = sum(counter.values())
    if total == 0:
        return {k: 0.0 for k in ATTACK_TYPES}
    return {k: float(v / total) for k, v in counter.items()}


def compute_status_distribution(team_df: pd.DataFrame) -> dict:
    """Повертає розподіл статусів.

    Пріоритет: status_tags (якщо є та заповнені).
    Fallback для demo dataset: агреговані числові поля статусів.
    """
    parsed_statuses: list[str] = []
    if "status_tags" in team_df.columns:
        for value in team_df["status_tags"]:
            parsed_statuses.extend(_split_tags(value))

    if parsed_statuses:
        counter = Counter({status: 0 for status in STATUS_TYPES})
        for status in parsed_statuses:
            if status in counter:
                counter[status] += 1
        total = sum(counter.values())
        if total == 0:
            return {k: 0.0 for k in STATUS_TYPES}
        return {k: float(v / total) for k, v in counter.items()}

    # Fallback: використовуємо вже наявні числові ознаки статусів.
    totals = {status: float(team_df[status].sum()) for status in STATUS_TYPES if status in team_df.columns}
    total_sum = sum(totals.values())
    if total_sum == 0:
        return {k: 0.0 for k in STATUS_TYPES}
    return {status: float(totals.get(status, 0.0) / total_sum) for status in STATUS_TYPES}


def compute_passive_activation_score(team_df: pd.DataFrame) -> float:
    """Евристична baseline-оцінка активації пасивок.

    Це не повна симуляція бою, а лише проста підготовча метрика.
    """
    if "passive_tags" not in team_df.columns:
        return 0.0

    sin_vec = compute_sin_generation_vector(team_df)
    status_dist = compute_status_distribution(team_df)
    dominant_status = max(status_dist, key=status_dist.get) if status_dist else "burn"

    score = 0.0
    max_score = max(1, len(team_df) * 2)

    for tags_raw in team_df["passive_tags"]:
        tags = _split_tags(tags_raw)
        if not tags:
            continue

        if f"{dominant_status}_support" in tags:
            score += 1.0
        if "resource_gain" in tags and sum(sin_vec.values()) >= 8:
            score += 0.7
        if "clash_boost" in tags:
            score += 0.4
        if "speed_boost" in tags:
            score += 0.4
        if "crit_boost" in tags:
            score += 0.3
        if "debuff" in tags:
            score += 0.2

    return float(min(1.0, score / max_score))


def compute_faction_coherence(team_df: pd.DataFrame) -> float:
    """Частка найпоширенішої faction у команді."""
    if team_df.empty:
        return 0.0
    counts = team_df["faction"].value_counts()
    return float(counts.iloc[0] / len(team_df))


def compute_ego_activation_score(team_df: pd.DataFrame) -> float:
    """Оцінює покриття ego_focus через наявну генерацію sin."""
    if "ego_focus" not in team_df.columns:
        return 0.0

    sin_vec = compute_sin_generation_vector(team_df)
    focus_sins: list[str] = []
    for value in team_df["ego_focus"]:
        focus_sins.extend(_split_tags(value))

    if not focus_sins:
        return 0.0

    covered = sum(1 for sin in focus_sins if sin in sin_vec and sin_vec[sin] > 0)
    return float(covered / len(focus_sins))


def compute_enemy_matchup_score(team_df: pd.DataFrame, enemy_profile=None) -> float:
    """Базова оцінка матчапу.

    Якщо enemy_profile не заданий, повертає нейтральне значення 0.5.
    """
    if enemy_profile is None:
        return 0.5

    attack_dist = compute_attack_type_distribution(team_df)
    sin_vec = compute_sin_generation_vector(team_df)

    weakness_attack_types = [x.strip().lower() for x in enemy_profile.get("weakness_attack_types", [])]
    weakness_sins = [x.strip().lower() for x in enemy_profile.get("weakness_sins", [])]

    attack_score = 0.5
    if weakness_attack_types:
        attack_score = float(
            sum(attack_dist.get(atk, 0.0) for atk in weakness_attack_types) / len(weakness_attack_types)
        )

    sin_score = 0.5
    if weakness_sins:
        matched = sum(1 for sin in weakness_sins if sin_vec.get(sin, 0.0) > 0)
        sin_score = float(matched / len(weakness_sins))

    return float(max(0.0, min(1.0, (attack_score + sin_score) / 2.0)))


def build_extended_team_features(team_df: pd.DataFrame, enemy_profile=None) -> dict:
    """Інтегруюча функція для розширених ознак синергії."""
    return {
        "sin_generation_vector": compute_sin_generation_vector(team_df),
        "attack_type_distribution": compute_attack_type_distribution(team_df),
        "status_distribution": compute_status_distribution(team_df),
        "passive_activation_score": compute_passive_activation_score(team_df),
        "faction_coherence": compute_faction_coherence(team_df),
        "ego_activation_score": compute_ego_activation_score(team_df),
        "enemy_matchup_score": compute_enemy_matchup_score(team_df, enemy_profile=enemy_profile),
    }


def team_feature_vector(team_df: pd.DataFrame) -> dict:
    if len(team_df) != 5:
        raise ValueError("team_df must contain exactly 5 identities for MVP setup.")

    status_totals = {status: float(team_df[status].sum()) for status in STATUS_TYPES}
    total_status_sum = sum(status_totals.values())

    if total_status_sum == 0:
        status_hhi = 0.0
    else:
        status_hhi = sum(v**2 for v in status_totals.values()) / (total_status_sum**2)

    dominant_status = max(status_totals, key=status_totals.get)

    faction_counts = team_df["faction"].value_counts()
    faction_coherence = float(faction_counts.iloc[0] / len(team_df))

    speed_mean = ((team_df["speed_min"] + team_df["speed_max"]) / 2.0).mean()

    sin_totals = {sin_type: float(team_df[sin_type].sum()) for sin_type in SIN_TYPES}
    sin_balance_sum = float(sum(sin_totals.values()))

    features = {
        "hp_mean": float(team_df["hp"].mean()),
        "speed_mean": float(speed_mean),
        "clash_mean": float(team_df["clash_power"].mean()),
        "tier_mean": float(team_df["tier_score"].mean()),
        "faction_coherence": faction_coherence,
        "status_hhi": float(status_hhi),
        "dominant_status": dominant_status,
        "total_burn": status_totals["burn"],
        "total_bleed": status_totals["bleed"],
        "total_rupture": status_totals["rupture"],
        "total_sinking": status_totals["sinking"],
        "total_poise": status_totals["poise"],
        "total_tremor": status_totals["tremor"],
        "total_charge": status_totals["charge"],
        "sin_balance_sum": sin_balance_sum,
        "total_wrath": sin_totals["wrath"],
        "total_lust": sin_totals["lust"],
        "total_gluttony": sin_totals["gluttony"],
        "total_sloth": sin_totals["sloth"],
        "total_gloom": sin_totals["gloom"],
        "total_pride": sin_totals["pride"],
        "total_envy": sin_totals["envy"],
    }
    return features
