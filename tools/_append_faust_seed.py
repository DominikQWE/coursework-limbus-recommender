"""Append or update heishou_pack_mao_branch_adept_faust in identities_seed.csv."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"
tpl_path = ROOT / "data" / "interim" / "identities_seed_template.csv"

cols_tpl = pd.read_csv(tpl_path, nrows=0).columns.tolist()
df = pd.read_csv(path)
assert list(df.columns) == cols_tpl
n_before = len(df)

id_code = "heishou_pack_mao_branch_adept_faust"

source_note = (
    "Season 6 | event_or_source: Zang Hua Xin | rarity: 000 | identity_name: Heishou Pack - Mao Branch Adept | "
    "full_name: Heishou Pack - Mao Branch Adept Faust | faction_tags: Heishou Pack, H Corp, Heishou Pack - Mao Branch | "
    "Resistances: slash Ineffective x0.5; pierce Normal x1; blunt Fatal x2 | "
    "combat_role_tags: rupture, rupture_count, deathrite_haste, deathrite_fissure, speed_scaling_damage, haste, "
    "assist_defense, strider_mao, tianjiu_stars_blade, poise, protection, clashable_counter, clashable_guard, unbreakable_coin | "
    "support_role_tags: fastest_ally_support, rupture_damage_support, offense_level_up_support, gluttony_resonance_requirement | "
    "Passive scope | passive_scope_notes: Regular passives are active only while this identity is in the active combat team. "
    "Support passive is active only when this identity is assigned to a support/bench slot; in that case, only the support passive "
    "is used and the identity's skills/combat passives are not active. | passive_1_scope: active_combat_only | "
    "passive_2_scope: active_combat_only | support_passive_scope: support_slot_only | "
    "Passive 1 | passive_1_name: Tianjiu Star | passive_1_activation_type: built_in | passive_1_owned_requirement: none | "
    "passive_1_scope: active_combat_only | passive_1_effects: When Deathrite [Fissure] Stack drops to 0 and expires, gain Mark of Decay. | "
    "Passive 2 | passive_2_name: Heishou Mutation[Mao] / Mao Branch Adept | passive_2_owned_requirement: 5 Gluttony owned | "
    "passive_2_activation_type: owned_sin_requirement | passive_2_scope: active_combat_only | passive_2_effects: "
    "If this unit's Speed is faster than the target's, deal +2% more damage for every 1 Speed difference, max 10%. "
    "Gain 1 Tianjiu Star's Blade every time an ally triggers a Deathrite effect, 5 times per turn. "
    "If this unit triggered a Deathrite effect, gain 1 additional Tianjiu Star's Blade. "
    "When activating the Assist Defense effect, gain 5 Tianjiu Star's Blade. | "
    "Support passive | support_passive_name: Blinkblade | support_passive_requirement: 4 Gluttony Resonance | "
    "support_passive_activation_type: resonance_requirement | support_passive_scope: support_slot_only | "
    "support_passive_effects: When 1 ally with the fastest Speed inflicts Rupture damage, gain 1 Offense Level Up next turn, "
    "3 times per turn. | "
    "skill_3_alt_name: Ascendant Heishou - Mao Technique: Cloudsplitting Manifestation | skill_3_alt_sin: Gluttony | "
    "skill_3_alt_attack_type: Slash | skill_3_alt_base_power: 5 | skill_3_alt_coin_power: +4 | skill_3_alt_coins: 3 | "
    "skill_3_alt_offense_level: 64 | skill_3_alt_attack_weight: 1 | skill_3_alt_effects: "
    "If this unit's Speed is faster than the target's, deal +(Speed difference x Rupture Potency on target)% damage, max 50%. "
    "If this unit's Speed is faster than the target's, gain Coin Power based on Speed difference: Coin Power +1 for every 2 "
    "Speed difference, max 2. On Use: Coin Power +1 for every 10 Rupture on target, max 2. "
    "On Use: At 10+ Speed, gain 20 Poise. If this unit has less than 4 Poise Count, raise Poise Count up to 4. "
    "On Use: Gain 3 Strider[Mao]. Clash Win: Inflict +2 Rupture Count. Attack End: Consume 10 Tianjiu Star's Blade. "
    "Coin I On Hit: Inflict +1 Rupture Count. Coin I On Hit: Inflict Deathrite [Fissure]. Coin I On Hit: Inflict Deathrite [Haste]. "
    "Coin II On Hit: Inflict 1 Rupture. Coin III: At 10+ Speed, deal +30% damage. Coin III On Hit: Inflict 3 Rupture. "
    "Coin III On Hit: At 10+ Speed, Reuse Coin once, once per Skill. Reuse - On Hit: Inflict Deathrite [Fissure]. "
    "Reuse - On Hit: Inflict Deathrite [Haste]. | "
    "defense_skill_primary_metadata | defense_skill_sin: Gluttony | defense_skill_attack_type: Slash | defense_skill_coins: 2 | "
    "defense_skill_offense_level: 62 | "
    "defense_skill_alt_name: Swiftfeet Protection | defense_skill_alt_type: Clashable Guard | defense_skill_alt_sin: Wrath | "
    "defense_skill_alt_base_power: 4 | defense_skill_alt_coin_power: +10 | defense_skill_alt_coins: 1 | "
    "defense_skill_alt_defense_level: 62 | defense_skill_alt_attack_weight: 1 | defense_skill_alt_effects: "
    "Exclusive Skill for Assist Defense. Before Use: At 10+ Tianjiu Star's Blade, activate "
    "\"Ascendant Heishou - Mao Technique: Cloudsplitting Manifestation\" instead. "
    "On Use: This Skill gains +1 Defense Level for every 10% HP this unit has cumulatively lost in this Encounter, max 6, "
    "based on max HP at the time of activation. On Use: Cannot be Staggered by damage until this Skill ends. "
    "On Use: Gain 2 Protection, once per turn. Coin I: Unbreakable Coin. | "
    "source_notes: Data extracted from user-provided in-game screenshots. "
    "The schema currently does not have dedicated columns for passive scopes, combat role tags, support role tags, "
    "or detailed passive/skill mechanics. Store unsupported fields in source_note using key-value segments. "
    "Regular combat passives are active only while this identity is in the active combat team. "
    "Support passive is active only while this identity is in the support/bench slot. | "
    "source_type: user_screenshot"
)

new_row = {
    "id_code": id_code,
    "display_name": "Heishou Pack - Mao Branch Adept Faust",
    "sinner": "Faust",
    "faction": "Heishou Pack; H Corp; Heishou Pack - Mao Branch",
    "archetype": "rupture",
    "hp": 267,
    "atk": pd.NA,
    "def": 63,
    "speed_min": 4,
    "speed_max": 7,
    "identity_level": 60,
    "uptie_tier": 4,
    "skill_1_name": "Blinkstep",
    "skill_1_attack_type": "Slash",
    "skill_1_sin": "Sloth",
    "skill_1_base_power": 3,
    "skill_1_coin_power": 1,
    "skill_1_coin_count": 3,
    "skill_1_offense_level": 61,
    "skill_1_attack_weight": 1,
    "skill_1_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_1_unbreakable_coin_count": 0,
    "skill_1_effect_tags": "rupture;rupture_count;speed_conditional;coin_reuse",
    "skill_1_effect_text_short": (
        "If Speed faster than target by 3+: Coin Power +1. On Use: if target has 4+ Rupture: Coin Power +1. "
        "Clash Win: +1 Rupture Count. Coin I On Hit: 1 Rupture. Coin II On Hit: +1 Rupture Count; "
        "at 10+ Speed Reuse Coin once, once per Skill."
    ),
    "skill_2_name": "Clearing the Path, My Lord...",
    "skill_2_attack_type": "Slash",
    "skill_2_sin": "Pride",
    "skill_2_base_power": 4,
    "skill_2_coin_power": 6,
    "skill_2_coin_count": 2,
    "skill_2_offense_level": 62,
    "skill_2_attack_weight": 1,
    "skill_2_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_2_unbreakable_coin_count": 0,
    "skill_2_effect_tags": "rupture;rupture_count;haste;deathrite_haste;deathrite_fissure;speed_scaling_damage;tianjiu_stars_blade",
    "skill_2_effect_text_short": (
        "If Speed faster than target: +(Speed difference x Tianjiu Star's Blade on self)% damage max 50%. "
        "If Speed faster by 3+: Coin Power +1. On Use: if 4+ Rupture on target: Coin Power +1. "
        "On Use: Gain 2 Haste next turn once per turn. Clash Win: +1 Rupture Count. Coin I On Hit: +1 Rupture Count. "
        "Coin II On Hit: 1 Rupture; if Deathrite [Haste] or Deathrite [Fissure]: +50% damage."
    ),
    "skill_3_name": "Traceless to Sight and Sound Alike.",
    "skill_3_attack_type": "Slash",
    "skill_3_sin": "Gluttony",
    "skill_3_base_power": 5,
    "skill_3_coin_power": 4,
    "skill_3_coin_count": 1,
    "skill_3_offense_level": 63,
    "skill_3_attack_weight": 1,
    "skill_3_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_3_unbreakable_coin_count": 0,
    "skill_3_effect_tags": (
        "rupture;rupture_count;deathrite_haste;deathrite_fissure;assist_defense;strider_mao;"
        "speed_scaling_damage;coin_reuse;tianjiu_stars_blade"
    ),
    "skill_3_effect_text_short": (
        "If Speed faster than target: +(Speed difference x Rupture Potency on target)% damage max 50%; "
        "Coin Power +1 per 2 Speed difference max 2. Combat Start: Gain 1 Assist Defense once per turn. "
        "Before Use: at 10+ Tianjiu Star's Blade activate Ascendant Heishou - Mao Technique: Cloudsplitting Manifestation instead. "
        "On Use: if 15+ Rupture on target: Coin Power +1. On Use: Gain 3 Strider[Mao]. Clash Win: +2 Rupture Count. "
        "Coin I On Hit: +1 Rupture Count; Deathrite [Haste]. Coin II On Hit: 1 Rupture. "
        "Coin III: at 10+ Speed +30% damage. Coin III On Hit: 3 Rupture; at 10+ Speed Reuse Coin once per Skill. "
        "Reuse On Hit: Deathrite [Haste]."
    ),
    "defense_skill_name": "It Shall be Done.",
    "defense_skill_type": "Clashable Counter",
    "defense_skill_base_power": 5,
    "defense_skill_coin_power": 4,
    "defense_skill_level": 62,
    "defense_skill_attack_weight": 1,
    "defense_skill_effect_tags": "gluttony;assist_defense;strider_mao;rupture;hp_loss_scaling_offense;speed_conditional",
    "defense_skill_effect_text_short": (
        "Combat Start: Gain 1 Assist Defense once per turn. "
        "On Use: +1 Offense Level per 10% cumulative HP lost this Encounter max 6 (based on max HP at activation). "
        "On Use: Gain 3 Strider[Mao]. On Use: if Speed faster than target by 2+: Base Power +1 per 2 Speed difference max 2. "
        "Coin I On Hit: 1 Rupture. Coin II On Hit: 1 Rupture."
    ),
    "status_tags": (
        "rupture;rupture_count;deathrite_haste;deathrite_fissure;mark_of_decay;haste;assist_defense;"
        "strider_mao;tianjiu_stars_blade;poise;poise_count;protection;offense_level_up"
    ),
    "passive_tags": (
        "tianjiu_star;heishou_mutation_mao;mao_branch_adept;blinkblade;assist_defense;"
        "strider_mao;speed_difference;deathrite"
    ),
    "ego_focus": "rupture;gluttony;pride;sloth;wrath",
    "source_url": "UNKNOWN_FROM_SCREENSHOT",
    "source_note": source_note,
    "is_verified": True,
}

assert set(new_row.keys()) == set(cols_tpl)

mask = df["id_code"] == id_code
if mask.any():
    i = df.index[mask][0]
    for k, v in new_row.items():
        df.at[i, k] = v
else:
    df = pd.concat([df, pd.DataFrame([new_row])], ignore_index=True)

df.to_csv(path, index=False)

df2 = pd.read_csv(path)
assert list(df2.columns) == cols_tpl
assert len(df2) == n_before + (0 if mask.any() else 1)
assert df2.iloc[0]["id_code"] == "the_ring_pointillist_student_yi_sang"
assert df2.iloc[1]["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"
row = df2[df2["id_code"] == id_code].iloc[0]

unknown_cols = [c for c in cols_tpl if str(row[c]) == "UNKNOWN_FROM_SCREENSHOT"]

print("pandas OK")
print("rows before:", n_before, "after:", len(df2), "(appended)" if not mask.any() else "(updated)")
print("UNKNOWN_FROM_SCREENSHOT columns:", unknown_cols)
print()
print("=== Full row ===")
for c in cols_tpl:
    print(f"{c}: {row[c]}")
print()
print("=== source_note key segments (split on ' | ') ===")
for seg in str(row["source_note"]).split(" | "):
    print(seg)
