"""Append passive/support scope and role tag metadata into source_note for heishou row."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"

df = pd.read_csv(path)
idx = df.index[df["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"]
assert len(idx) == 1
i = idx[0]

source_note = (
    "Season 6 | Event/source: Zang Hua Xin L'Event | rarity: 000 | "
    "combat_role_tags: rupture, tremor, tremor_burst, bind, haste, linebreaker, strider_wu, commanding_cry, shield, unbreakable_coin, concussion | "
    "support_role_tags: highest_max_hp_ally_support, defense_level_up_support, emergency_heal_support, gluttony_owned_requirement | "
    "Resistances: slash Ineffective x0.5; pierce Fatal x2; blunt Normal x1 | "
    "Passive requirements were clarified from additional user-provided screenshots: "
    "The Steed's Houndlike Loyalty and Adept Vanguard are built-in passives with no owned sin cost. "
    "Obsidian Stormrider requires 5 Gluttony owned. Support passive requires 4 Gluttony owned. | "
    "Passive scope | passive_scope_notes: Regular passives are active only while this identity is in the active combat team. "
    "Support passive is active only when this identity is assigned to a support/bench slot; in that case, only the support passive "
    "is used and the identity's skills/combat passives are not active. | passive_1_scope: active_combat_only | "
    "passive_2_scope: active_combat_only | passive_3_scope: active_combat_only | support_passive_scope: support_slot_only | "
    "Passive 1 | passive_1_name: The Steed's Houndlike Loyalty | passive_1_original_name: 狗馬之心 | "
    "passive_1_owned_requirement: none | passive_1_activation_type: built_in | passive_1_scope: active_combat_only | passive_1_notes: "
    "This passive has no visible sin owned cost. It is an inherent/built-in passive effect. | "
    "[effects per screenshot] When activating Exalted Command, The Lord of Hongyuan Hong Lu gains Heishou Bolus Contamination: "
    "On Hit with Base Skill's Final Coin trigger Tremor Burst once per turn. If Family Hierarch Candidate Ishmael active: "
    "when Ishmael inflicts Rupture/Rupture Count via Skill effects that unit gains 3 Poise Potency 2x/turn excluding E.G.O; "
    "Turn Start: 1 Attack Power Up to Ishmael (+1 more if Ishmael has 10+ Poise Potency); After Obsidian Stormrider's Crescent Decapitator "
    "Ishmael uses Crimson Spring Assist Attack once/turn. | "
    "Passive 2 | passive_2_name: Adept Vanguard | passive_2_owned_requirement: none | passive_2_activation_type: built_in | "
    "passive_2_scope: active_combat_only | passive_2_notes: This passive has no visible sin owned cost. "
    "It is an inherent/built-in passive effect. | "
    "[effects per screenshot] When applying Commanding Cry gain 3 Offense Level Up this turn and next; "
    "if already gained from this passive only next turn. | "
    "Passive 3 | passive_3_name: Obsidian Stormrider | passive_3_original_name: 黑風馬脚 | "
    "passive_3_owned_requirement: 5 Gluttony owned | passive_3_activation_type: owned_sin_requirement | passive_3_scope: active_combat_only | "
    "passive_3_notes: Requires 5 Gluttony owned, shown under the passive name. | "
    "[effects per screenshot] Gain Linebreaker per listed conditions (max 3/turn); cannot gain via "
    "Obsidian Stormrider's Crescent Decapitator; with Shield gain floor(Shield HP/10) Defense Level max 5. | "
    "Support passive | support_passive_name: Obsidian exoskeleton shall rend and protect my flesh | "
    "support_passive_requirement: 4 Gluttony owned | support_passive_activation_type: owned_sin_requirement | "
    "support_passive_scope: support_slot_only | "
    "support_passive_notes: Requires 4 Gluttony owned, shown under the support passive name. | "
    "support_passive_effects: Apply the following effect to 1 ally with the highest max HP. "
    "Combat Start: gain affected unit's Speed difference between this turn and last turn x 2 Defense Level, max 5. "
    "If the affected unit was not an active participant last turn, use its minimum base Speed value to calculate. "
    "Combat Start: if the affected unit is at less than 50% HP, and if the Speed difference between this turn and last turn is 3 or higher, "
    "heal 50 HP once per Encounter. | "
    "Skill 2 alt display: Crescent Blade Strike [月刀擊]. "
    "Skill 3 ALT Obsidian Stormrider's Crescent Decapitator [黑風馬脚月斬]: "
    "Wrath Slash base_power 5 coin_power +3 coins 4 offense_level 64 attack_weight 3 | If Speed faster Final Power +1. "
    "On Use: 1 Commanding Cry all other allies next turn once; Gain 3 Strider[Wu]; Coin Power +1 per 5 "
    "Rupture+Tremor max 2. Clash Win: if Speed faster +50% damage; 1 Concussion main target. Coins I-IV Unbreakable; "
    "Coin I On Hit 3 Rupture 4 Tremor; Coin II +2 Rupture Count +2 Tremor Count; Coin III 1 Concussion; "
    "Coin IV Tremor Burst reduce Tremor Count (listed twice per screenshot). defense_skill_sin Wrath "
    "(no dedicated column). source_type: user_screenshot."
)

df.at[i, "source_note"] = source_note
df.to_csv(path, index=False)

df2 = pd.read_csv(path)
assert len(df2) == 2
row = df2[df2["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"].iloc[0]
sn = str(row["source_note"])

checks = [
    "passive_1_scope: active_combat_only",
    "passive_2_scope: active_combat_only",
    "passive_3_scope: active_combat_only",
    "support_passive_scope: support_slot_only",
    "passive_scope_notes:",
    "combat_role_tags:",
    "support_role_tags:",
    "support_passive_effects:",
]
for c in checks:
    assert c in sn, c

print("pandas OK; rows:", len(df2))
print()
print("=== Full row (all columns) ===")
for col in df2.columns:
    print(f"{col}: {row[col]}")
print()
print("=== Passive / support passive extracted fields ===")
needles = [
    "passive_scope_notes",
    "passive_1_scope",
    "passive_2_scope",
    "passive_3_scope",
    "support_passive_scope",
    "passive_1_name",
    "passive_1_owned_requirement",
    "passive_1_activation_type",
    "passive_2_name",
    "passive_3_name",
    "support_passive_name",
    "support_passive_requirement",
    "support_passive_activation_type",
    "support_passive_effects",
    "combat_role_tags",
    "support_role_tags",
]
for key in needles:
    token = key + ":"
    pos = sn.find(token)
    if pos == -1:
        print(f"  {key}: <missing>")
        continue
    rest = sn[pos + len(token) :].lstrip()
    end = rest.find(" |")
    val = rest[:end].strip() if end != -1 else rest.split("|")[0].strip()
    preview = val if len(val) <= 220 else val[:217] + "..."
    print(f"  {key}: {preview}")

print()
print("Confirm scopes: passive 1–3 active_combat_only;", "support support_slot_only:",
      all(x in sn for x in ["passive_1_scope: active_combat_only", "support_passive_scope: support_slot_only"]))
