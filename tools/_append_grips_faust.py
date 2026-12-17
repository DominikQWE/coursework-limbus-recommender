"""Append the_one_who_grips_faust to identities_seed.csv."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"
tpl_path = ROOT / "data" / "interim" / "identities_seed_template.csv"

cols_tpl = pd.read_csv(tpl_path, nrows=0).columns.tolist()
df = pd.read_csv(path)
assert list(df.columns) == cols_tpl
n_before = len(df)

first_ids = df["id_code"].tolist()
id_code = "the_one_who_grips_faust"

source_note = (
    "Season 1 | event_or_source: Orientation | rarity: 000 | identity_name: The One Who Grips | "
    "full_name: The One Who Grips Faust | faction_tags: N Corp, N Corp. Fanatic | "
    "Resistances: slash Fatal x2; pierce Normal x1; blunt Ineffective x0.5 | "
    "combat_role_tags: nails, bleed, paralyze, gaze, sp_heal, pierce_damage_up, blunt_damage_up, n_corp_fanatic_synergy | "
    "support_role_tags: least_sp_ally_support, sp_heal_support, fanatic_support, lust_owned_requirement | "
    "Passive scope | passive_scope_notes: Regular passives are active only while this identity is in the active combat team. "
    "Support passive is active only when this identity is assigned to a support/bench slot; in that case, only the support passive "
    "is used and the identity's skills/combat passives are not active. | passive_1_scope: active_combat_only | "
    "support_passive_scope: support_slot_only | "
    "Passive 1 | passive_1_name: Whistles | passive_1_owned_requirement: 4 Lust owned | "
    "passive_1_activation_type: owned_sin_requirement | passive_1_scope: active_combat_only | passive_1_effects: "
    "At the start of the combat phase, heal 2 allies with the least SP for 15 SP. "
    "If the ally is an N Corp. Fanatic, also apply 2 Fanatic. | "
    "Support passive | support_passive_name: Whispers | support_passive_requirement: 3 Lust owned | "
    "support_passive_activation_type: owned_sin_requirement | support_passive_scope: support_slot_only | "
    "support_passive_effects: At the start of the combat phase, heal 1 ally with the least SP for 15 SP. "
    "If the ally is an N Corp. Fanatic, also apply 2 Fanatic. | "
    "defense_skill_metadata | defense_skill_sin: Lust | defense_skill_coins: 1 | "
    "defense_icon_interpretation: circular arrow icon => Evade per project rules; explicit type Evade from game text | "
    "source_notes: Data extracted from user-provided in-game screenshots. "
    "Passive Res next to sin icons is normalized as owned sin resource requirement, not damage resistance. "
    "Damage resistances were extracted only from the Summary screen Resistances block. "
    "Defense icon clarification: shield-only means Guard; shield+sword means Counter; circular arrow means Evade; "
    "use explicit Clashable Counter/Guard text when shown. "
    "Regular combat passives are active only while this identity is in the active combat team. "
    "Support passive is active only while this identity is in the support/bench slot. | "
    "source_type: user_screenshot"
)

new_row = {
    "id_code": id_code,
    "display_name": "The One Who Grips Faust",
    "sinner": "Faust",
    "faction": "N Corp; N Corp. Fanatic",
    "archetype": "nails",
    "hp": 203,
    "atk": pd.NA,
    "def": 59,
    "speed_min": 4,
    "speed_max": 7,
    "identity_level": 60,
    "uptie_tier": 4,
    "skill_1_name": "Cackle",
    "skill_1_attack_type": "Pierce",
    "skill_1_sin": "Envy",
    "skill_1_base_power": 4,
    "skill_1_coin_power": 3,
    "skill_1_coin_count": 3,
    "skill_1_offense_level": 64,
    "skill_1_attack_weight": 1,
    "skill_1_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_1_unbreakable_coin_count": 0,
    "skill_1_effect_tags": "nails;bleed;sp_loss_on_clash_win",
    "skill_1_effect_text_short": (
        "Clash Win: Target loses 3 SP. Coin I On Hit: 1 Nails. Coin II On Hit: 2 Bleed."
    ),
    "skill_2_name": "The Gripping",
    "skill_2_attack_type": "Pierce",
    "skill_2_sin": "Lust",
    "skill_2_base_power": 4,
    "skill_2_coin_power": 7,
    "skill_2_coin_count": 2,
    "skill_2_offense_level": 64,
    "skill_2_attack_weight": 1,
    "skill_2_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_2_unbreakable_coin_count": 0,
    "skill_2_effect_tags": "nails;paralyze;gaze",
    "skill_2_effect_text_short": (
        "Coin I On Hit: 2 Nails. Coin II On Hit: 3 Nails. Coin III Heads Hit: 1 Paralyze next turn. "
        "Coin III On Hit: Gaze next turn."
    ),
    "skill_3_name": "Execution",
    "skill_3_attack_type": "Blunt",
    "skill_3_sin": "Gloom",
    "skill_3_base_power": 6,
    "skill_3_coin_power": 2,
    "skill_3_coin_count": 1,
    "skill_3_offense_level": 64,
    "skill_3_attack_weight": 1,
    "skill_3_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_3_unbreakable_coin_count": 0,
    "skill_3_effect_tags": "nails;team_sp_heal;pierce_dmg_up;blunt_dmg_up;nails_scaling_damage",
    "skill_3_effect_text_short": (
        "On Kill: Heal all allies 10 SP and apply 1 Pierce DMG Up and 1 Blunt DMG Up. "
        "Coin I On Hit: 2 Nails. Coin II Heads Hit: 2 Nails. Coin III: +70% damage to targets with 5+ Nails."
    ),
    "defense_skill_name": "Such Filth",
    "defense_skill_type": "Evade",
    "defense_skill_base_power": 4,
    "defense_skill_coin_power": 10,
    "defense_skill_level": 60,
    "defense_skill_attack_weight": 1,
    "defense_skill_effect_tags": "lust;sp_loss_on_evade",
    "defense_skill_effect_text_short": "On Evade: Target loses 3 SP.",
    "status_tags": "nails;bleed;paralyze;gaze;pierce_dmg_up;blunt_dmg_up;fanatic;sp_heal",
    "passive_tags": "whistles;whispers;n_corp_fanatic;least_sp_ally_support;fanatic_support",
    "ego_focus": "envy;lust;gloom;wrath",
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
assert df2["id_code"].tolist()[: len(first_ids)] == first_ids

row = df2[df2["id_code"] == id_code].iloc[0]
unknown_cols = [c for c in cols_tpl if str(row[c]) == "UNKNOWN_FROM_SCREENSHOT"]

print("pandas OK")
print("rows before:", n_before, "after:", len(df2))
print("UNKNOWN_FROM_SCREENSHOT columns:", unknown_cols)
print()
print("=== Full row ===")
for c in cols_tpl:
    print(f"{c}: {row[c]}")
print()
print("=== source_note segments ===")
for seg in str(row["source_note"]).split(" | "):
    print(seg)
