"""Append the_manager_of_la_manchaland_don_quixote to identities_seed.csv."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"
tpl_path = ROOT / "data" / "interim" / "identities_seed_template.csv"

cols_tpl = pd.read_csv(tpl_path, nrows=0).columns.tolist()
df = pd.read_csv(path)
assert list(df.columns) == cols_tpl
ids_before = df["id_code"].tolist()
n_before = len(df)

for col in ("skill_1_copies", "skill_2_copies", "skill_3_copies"):
    df[col] = df[col].astype(object)

id_code = "the_manager_of_la_manchaland_don_quixote"

RULE = (
    "skill_copy_vs_coin_rule: xN near a skill name means number of skill copies in the deck, not coin count. "
    "Coin count is read from coin icons and Coin I / Coin II / Coin III / Coin IV effect sections. "
    "x0 alternate skills are empowered skills activated through conditions and are not normal deck copies."
)

source_note = (
    "Season 5 | event_or_source: Oblivion | rarity: 000 | identity_name: The Manager of La Manchaland | "
    "full_name: The Manager of La Manchaland Don Quixote | faction_tags: Second Kindred, Bloodfiend, La Manchaland | "
    f"{RULE} | "
    "Resistances: slash Fatal x2; pierce Ineffective x0.5; blunt Normal x1 | "
    "combat_role_tags: bleed, bleed_count, bloodfeast, hardblood, bloodfeast_consumed, self_heal_on_hit, "
    "unbreakable_coin, clashable_counter, damage_up, bloodfiend_synergy, la_manchaland_synergy, empowered_skills, "
    "alternate_skills, shimmer_bloodfiend, ally_bleed_damage_protection | "
    "support_role_tags: least_hp_ally_support, damage_up_support, bloodfiend_support, lust_owned_requirement | "
    "Passive scope | passive_scope_notes: Regular passives are active only while this identity is in the active combat team. "
    "Support passive is active only when this identity is assigned to a support/bench slot; in that case, only the support passive "
    "is used and the identity's skills/combat passives are not active. | passive_1_scope: active_combat_only_or_stage_presence | "
    "passive_2_scope: active_combat_only | passive_3_scope: active_combat_only | passive_4_scope: active_combat_only | "
    "support_passive_scope: support_slot_only | "
    "Mechanic 1 | mechanic_1_name: Bloodfeast | mechanic_1_scope: active_combat_only_or_stage_presence | mechanic_1_effects: "
    "If this unit is on field, or is one of the units that can appear on this Stage, increase Bloodfeast value by the amount of "
    "Bleed damage collectively received by every unit. When this unit enters the field, the sleeping blood drenching the battlefield "
    "will fill the surface. When consuming Bloodfeast, if there are <La Manchaland> Kindreds of the same generation as this unit, "
    "this unit takes precedence. When using \"Variant Sancho Hardblood Arts 6 - Whip\", HP cannot drop below 1 due to Bleed damage. | "
    "Passive 1 | passive_1_name: Bloodfeast | passive_1_activation_type: built_in | passive_1_owned_requirement: none | "
    "passive_1_scope: active_combat_only_or_stage_presence | passive_1_effects: (same as mechanic_1_effects above) | "
    "Passive 2 | passive_2_name: Variant Sancho Hardblood Arts | passive_2_activation_type: built_in | passive_2_owned_requirement: none | "
    "passive_2_scope: active_combat_only | passive_2_effects: Turn Start: At 15+ Hardblood, if each following unit is either defeated "
    "or participating in the Encounter, empower this unit's leftmost Slot: The Priest of La Manchaland Gregor empowers Skill 1; "
    "The Barber of La Manchaland Outis empowers Skill 2; This Unit empowers Skill 3; The Princess of La Manchaland Rodion empowers Defense Skill. "
    "When other units among allies take Bleed damage or consume Bloodfeast, gain 2 Hardblood on self, 3 times per turn. | "
    "Passive 3 | passive_3_name: Bearer of the Blood Kin | passive_3_activation_type: built_in | passive_3_owned_requirement: none | "
    "passive_3_scope: active_combat_only | passive_3_effects: In an Encounter, if another allied <La Manchaland> unit is defeated: "
    "Gain 1 more Hardblood when gaining Hardblood from this unit's Base Attack Skills. When 3+ other allied <La Manchaland> units are defeated: "
    "gain 3 additional Hardblood. At Turn Start, gain 1 Responsibility. | "
    "Passive 4 | passive_4_name: Armadura de Sangre | passive_4_owned_requirement: 4 Lust owned | passive_4_activation_type: owned_sin_requirement | "
    "passive_4_scope: active_combat_only | passive_4_effects: Attack End: If enemy defeated, increase Bloodfeast by 10% of target max HP, "
    "100 per turn; for Focused Encounters if Part broken. Gain 1 Damage Up next turn per 15% missing HP at Turn End, max 3. "
    "If ally about to be defeated from Bleed damage, prevent defeat from Bleed for the turn, once per Encounter per Identity. | "
    "Support passive | support_passive_name: Feed your repressed hunger, my Family | support_passive_requirement: 3 Lust owned | "
    "support_passive_activation_type: owned_sin_requirement | support_passive_scope: support_slot_only | support_passive_effects: "
    "Combat Start: least-HP ally gains 1 Damage Up per 20% missing HP max 3; if ally is <Bloodfiend> instead 1 Damage Up per 15% missing HP max 3. | "
    "Skills deck metadata | skill_1_name: Enough is Enough | skill_1_copies: 3 | skill_1_coins: 2 | skill_2_name: Let All Blossom Free | "
    "skill_2_copies: 2 | skill_2_coins: 2 | skill_3_name: I Shall Impale | skill_3_copies: 1 | skill_3_coins: 3 | "
    "skill_1_alt_name: Variant Sancho Hardblood Arts 6 - Whip | skill_1_alt_copies: 0 | skill_1_alt_coins: 3 | "
    "skill_2_alt_name: Variant Sancho Hardblood Arts 8 - Split Apart | skill_2_alt_copies: 0 | skill_2_alt_coins: 3 | "
    "skill_3_alt_name: Ascendant Sancho Hardblood Arts - La Sangre | skill_3_alt_copies: 0 | skill_3_alt_coins: 4 | "
    "defense_skill_name: Laughters Shall Subside | defense_skill_type: Clashable Counter | defense_skill_copies: UNKNOWN_OR_NOT_APPLICABLE | "
    "defense_skill_coins: 2 | defense_skill_sin: Lust | defense_skill_attack_type: Slash | defense_skill_alt_name: Variant Sancho Hardblood Arts 13 - Buildup to Finale | "
    "defense_skill_alt_type: Clashable Counter | defense_skill_alt_coins: 2 | defense_icon_interpretation: shield+sword => Counter per project rules; explicit Clashable Counter | "
    "skill_1_alt_effects: On Hit heal 50% HP damage dealt max 20. On Use Coin Power +1 per 6 Bleed max 2. On Use Gain 20 Bleed. "
    "On Use Inflict +1 more Bleed On Hit per 10 Hardblood max 2. Attack End Consume 10 Hardblood. Coin I effect: UNKNOWN_FROM_SCREENSHOT. "
    "Coin II Unbreakable Coin; Coin II On Hit 2 Bleed. Coin III Unbreakable Coin; Coin III On Hit 2 Bleed; Activate Bleed once; target loses 1 Bleed Count. | "
    "skill_2_alt_effects: On Hit heal 30% HP damage dealt max 10. On Use Coin Power +1 per 6 Bleed max 2. Before Attack Gain Atk Weight +1 per 10 Hardblood max 2. "
    "Attack End Consume 10 Hardblood per Atk Weight gained. Coin I On Hit 2 Bleed. Coin II On Hit 2 Bleed. Coin III Unbreakable Coin; "
    "+2.5% damage per Bleed max 25%; +15% damage per 100 Bloodfeast Consumed shared max 75%. | "
    "skill_3_alt_effects: On Hit heal 50% HP damage dealt max 20. On Use Base Power +1 per 10 Hardblood max 3. On Use Coin Power +1 per 5 Bleed max 2. "
    "+5% damage per Bleed max 50%. On Use +20% damage per 100 Bloodfeast Consumed shared max 100%. Attack End Consume 10 Hardblood per 10 Hardblood. "
    "Attack End If target defeated Bloodfeast +100; regain half Hardblood consumed once per turn. Coins I-IV Unbreakable. Coin IV On Hit 8 Bleed +4 Bleed Count. "
    "Attack End If target defeated 5 Bleed +1 Bleed Count vs all enemies. Coin I/II/III On Hit specifics: UNKNOWN_FROM_SCREENSHOT. | "
    "defense_skill_alt_effects: Clashable Counter. Combat Start To (3 + highest Reson. / 2) least-HP allies apply (1 + Hardblood/10) Shimmering[Bloodfiend] "
    "per 40 Bloodfeast Consumed shared then consume half Hardblood once per ally rounded down. Coin I UNKNOWN_FROM_SCREENSHOT. "
    "Coin II Unbreakable Coin; Coin II On Hit +3 Bleed Count. | "
    "source_notes: Data from user screenshots. Passive Res near sin icons normalized as owned requirement not damage resistance. "
    "Resistances from Summary only. Some empowered Coin I/II/III details UNKNOWN_FROM_SCREENSHOT. "
    "Combat passives active only in active team; support passive only in support slot. | "
    "source_type: user_screenshot"
)

new_row = {
    "id_code": id_code,
    "display_name": "The Manager of La Manchaland Don Quixote",
    "sinner": "Don Quixote",
    "faction": "Second Kindred; Bloodfiend; La Manchaland",
    "archetype": "bleed",
    "hp": 193,
    "atk": pd.NA,
    "def": 60,
    "speed_min": 4,
    "speed_max": 7,
    "identity_level": 60,
    "uptie_tier": 4,
    "skill_1_name": "Enough is Enough",
    "skill_1_attack_type": "Slash",
    "skill_1_sin": "Sloth",
    "skill_1_base_power": 3,
    "skill_1_coin_power": 4,
    "skill_1_coin_count": 2,
    "skill_1_offense_level": 63,
    "skill_1_attack_weight": 1,
    "skill_1_copies": 3,
    "skill_1_unbreakable_coin_count": 0,
    "skill_1_effect_tags": "bleed;hardblood;bloodfeast;self_heal_on_hit",
    "skill_1_effect_text_short": (
        "On Hit: heal 30% of HP damage dealt max 10. On Use: Consume up to 50 Bloodfeast; gain 1 Hardblood per 5 Bloodfeast consumed; "
        "if failed to consume Bloodfeast gain 5 Bleed. On Use: Coin Power +1 per 6 Bleed on target max 2. Coin I On Hit: 2 Bleed. Coin II On Hit: 2 Bleed."
    ),
    "skill_2_name": "Let All Blossom Free",
    "skill_2_attack_type": "Slash",
    "skill_2_sin": "Wrath",
    "skill_2_base_power": 4,
    "skill_2_coin_power": 6,
    "skill_2_coin_count": 2,
    "skill_2_offense_level": 63,
    "skill_2_attack_weight": 1,
    "skill_2_copies": 2,
    "skill_2_unbreakable_coin_count": 0,
    "skill_2_effect_tags": "bleed;hardblood;bloodfeast;atk_weight_scaling;damage_bonus",
    "skill_2_effect_text_short": (
        "On Hit: heal 30% HP damage dealt max 10. On Use: Consume up to 50 Bloodfeast; 1 Hardblood per 10 Bloodfeast; if fail consume gain 5 Bleed. "
        "Coin Power +1 per 6 Bleed max 2. Before Attack: Atk Weight +1 per 10 Hardblood max 2. Coin I On Hit: 2 Bleed. "
        "Coin II: +2.5% damage per Bleed max 25%; +15% damage per 100 Bloodfeast Consumed self max 75%."
    ),
    "skill_3_name": "I Shall Impale",
    "skill_3_attack_type": "Slash",
    "skill_3_sin": "Lust",
    "skill_3_base_power": 5,
    "skill_3_coin_power": 4,
    "skill_3_coin_count": 3,
    "skill_3_offense_level": 65,
    "skill_3_attack_weight": 1,
    "skill_3_copies": 1,
    "skill_3_unbreakable_coin_count": 0,
    "skill_3_effect_tags": "bleed;hardblood;bloodfeast;clash_power;damage_bonus",
    "skill_3_effect_text_short": (
        "On Hit: heal 50% HP damage dealt max 10. On Use: Clash Power +1 per 10 Hardblood max 2; Coin Power +1 per 5 Bleed max 2; "
        "Consume up to 50 Bloodfeast for 1 Hardblood per 10; if fail gain 10 Bleed. +5% damage per Bleed max 50%; "
        "+20% damage per 100 Bloodfeast Consumed self max 100%. Attack End: If target defeated Bloodfeast +60; gain 10 Hardblood once per turn. "
        "Coin III On Hit: 3 Bleed. Coin I and Coin II On Hit specifics: UNKNOWN_FROM_SCREENSHOT."
    ),
    "defense_skill_name": "Laughters Shall Subside",
    "defense_skill_type": "Clashable Counter",
    "defense_skill_base_power": 5,
    "defense_skill_coin_power": 4,
    "defense_skill_level": 63,
    "defense_skill_attack_weight": 1,
    "defense_skill_effect_tags": "lust;bloodfeast;hardblood;shimmering_bloodfiend;bleed_count",
    "defense_skill_effect_text_short": (
        "Clashable Counter. Combat Start: Consume up to 50 Bloodfeast; 1 Hardblood per 10; if fail gain 10 Bleed. "
        "Combat Start: To least-HP ally apply 1 Shimmering[Bloodfiend] per 50 Bloodfeast Consumed shared max 15 once per turn. "
        "Coin II On Hit: +2 Bleed Count. Coin I specific effect: UNKNOWN_FROM_SCREENSHOT."
    ),
    "status_tags": (
        "bloodfeast;bleed;bleed_count;hardblood;bloodfeast_consumed;shimmering_bloodfiend;"
        "damage_up;responsibility;unbreakable_coin"
    ),
    "passive_tags": (
        "bloodfeast;variant_sancho_hardblood_arts;bearer_of_the_blood_kin;armadura_de_sangre;"
        "la_manchaland;bloodfiend;hardblood;damage_up;bleed_prevention;support_damage_up"
    ),
    "ego_focus": "sloth;wrath;lust;bleed;bloodfeast",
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
assert df2["id_code"].tolist() == ids_before + ([] if mask.any() else [id_code])
assert len(df2) == n_before + (0 if mask.any() else 1)

row = df2[df2["id_code"] == id_code].iloc[0]
unk_cols = [c for c in cols_tpl if str(row.get(c)) == "UNKNOWN_FROM_SCREENSHOT"]

print("pandas OK; rows:", len(df2), "(was", n_before, ")")
print("UNKNOWN_FROM_SCREENSHOT columns:", unk_cols)
print()
print("=== Full row ===")
for c in cols_tpl:
    print(f"{c}: {row[c]}")
print()
print("=== source_note segments ===")
for seg in str(row["source_note"]).split(" | "):
    print(seg)
