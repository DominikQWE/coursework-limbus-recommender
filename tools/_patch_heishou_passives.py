"""One-off: update passive requirement metadata in source_note for heishou_pack_wu_branch_adept_yi_sang."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"

df = pd.read_csv(path)
idx = df.index[df["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"]
assert len(idx) == 1
i = idx[0]

source_note = (
    "Season 6 | Event/source: Zang Hua Xin L'Event | rarity: 000 | role_tags: rupture, tremor, "
    "tremor_burst, bind, haste, linebreaker, strider_wu, commanding_cry, shield, unbreakable_coin, "
    "concussion, defense_level_up, offense_level_up, attack_power_up | "
    "Resistances: slash Ineffective x0.5; pierce Fatal x2; blunt Normal x1 | "
    "Passive requirements were clarified from additional user-provided screenshots: "
    "The Steed's Houndlike Loyalty and Adept Vanguard are built-in passives with no owned sin cost. "
    "Obsidian Stormrider requires 5 Gluttony owned. Support passive requires 4 Gluttony owned. | "
    "Passive 1 | passive_1_name: The Steed's Houndlike Loyalty | passive_1_original_name: 狗馬之心 | "
    "passive_1_owned_requirement: none | passive_1_activation_type: built_in | passive_1_notes: "
    "This passive has no visible sin owned cost. It is an inherent/built-in passive effect. | "
    "[effects per screenshot] When activating Exalted Command, The Lord of Hongyuan Hong Lu gains "
    "Heishou Bolus Contamination: On Hit with Base Skill's Final Coin trigger Tremor Burst once per turn. "
    "If Family Hierarch Candidate Ishmael active: when Ishmael inflicts Rupture/Rupture Count via Skill effects "
    "that unit gains 3 Poise Potency 2x/turn excluding E.G.O; Turn Start: 1 Attack Power Up to Ishmael "
    "(+1 more if Ishmael has 10+ Poise Potency); After Obsidian Stormrider's Crescent Decapitator Ishmael uses "
    "Crimson Spring Assist Attack once/turn. | "
    "Passive 2 | passive_2_name: Adept Vanguard | passive_2_owned_requirement: none | "
    "passive_2_activation_type: built_in | passive_2_notes: This passive has no visible sin owned cost. "
    "It is an inherent/built-in passive effect. | "
    "[effects per screenshot] When applying Commanding Cry gain 3 Offense Level Up this turn and next; "
    "if already gained from this passive only next turn. | "
    "Passive 3 | passive_3_name: Obsidian Stormrider | passive_3_original_name: 黑風馬脚 | "
    "passive_3_owned_requirement: 5 Gluttony owned | passive_3_activation_type: owned_sin_requirement | "
    "passive_3_notes: Requires 5 Gluttony owned, shown under the passive name. | "
    "[effects per screenshot] Gain Linebreaker per listed conditions (max 3/turn); cannot gain via "
    "Obsidian Stormrider's Crescent Decapitator; with Shield gain floor(Shield HP/10) Defense Level max 5. | "
    "Support passive | support_passive_name: Obsidian exoskeleton shall rend and protect my flesh | "
    "support_passive_requirement: 4 Gluttony owned | support_passive_activation_type: owned_sin_requirement | "
    "support_passive_notes: Requires 4 Gluttony owned, shown under the support passive name. | "
    "[effects per screenshot] Highest-max-HP ally: Combat Start Speed delta vs last turn x2 Defense Level max 5 "
    "(min Speed if not active last turn); Combat Start if ally below 50% HP and Speed delta at least 3 "
    "heal 50 HP once/Encounter. | "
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
row = df2[df2["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"].iloc[0]
sn = str(row["source_note"])
assert "UNKNOWN_FROM_SCREENSHOT" not in sn
for phrase in [
    "passive_1_owned_requirement: none",
    "passive_3_owned_requirement: 5 Gluttony owned",
    "support_passive_requirement: 4 Gluttony owned",
    "passive_2_activation_type: built_in",
    "support_passive_activation_type: owned_sin_requirement",
]:
    assert phrase in sn, phrase

print("pandas OK; rows:", len(df2))
print()
fields = {
    "passive_1_name": "passive_1_name:",
    "passive_1_original_name": "passive_1_original_name:",
    "passive_1_owned_requirement": "passive_1_owned_requirement:",
    "passive_1_activation_type": "passive_1_activation_type:",
    "passive_1_notes": "passive_1_notes:",
    "passive_2_name": "passive_2_name:",
    "passive_2_owned_requirement": "passive_2_owned_requirement:",
    "passive_2_activation_type": "passive_2_activation_type:",
    "passive_2_notes": "passive_2_notes:",
    "passive_3_name": "passive_3_name:",
    "passive_3_original_name": "passive_3_original_name:",
    "passive_3_owned_requirement": "passive_3_owned_requirement:",
    "passive_3_activation_type": "passive_3_activation_type:",
    "passive_3_notes": "passive_3_notes:",
    "support_passive_name": "support_passive_name:",
    "support_passive_requirement": "support_passive_requirement:",
    "support_passive_activation_type": "support_passive_activation_type:",
    "support_passive_notes": "support_passive_notes:",
}
print("Passive-related fields (from source_note):")
for label, needle in fields.items():
    pos = sn.find(needle)
    if pos == -1:
        print(f"  {label}: <missing>")
        continue
    start = pos + len(needle)
    chunk = sn[start:].lstrip()
    sep = chunk.find(" |")
    val = chunk[:sep].strip() if sep != -1 else chunk.split("|")[0].strip()
    print(f"  {label}: {val}")

clar = (
    "Passive requirements were clarified from additional user-provided screenshots:"
)
assert clar in sn
print()
print("Source clarification preamble present:", clar[:70] + "...")
