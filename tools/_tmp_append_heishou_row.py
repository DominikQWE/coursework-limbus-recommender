"""One-off: append Heishou Pack Wu Branch Adept Yi Sang to identities_seed.csv."""
import pandas as pd
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
path = ROOT / "data" / "interim" / "identities_seed.csv"
template_path = ROOT / "data" / "interim" / "identities_seed_template.csv"

df_before = pd.read_csv(path)
n_before = len(df_before)
cols_before = list(df_before.columns)

tcols = pd.read_csv(template_path, nrows=0).columns.tolist()
assert cols_before == list(tcols), "Seed columns must match template order/names"

source_note = """Season 6 | Event/source: Zang Hua Xin L'Event | rarity: 000 | role_tags: rupture, tremor, tremor_burst, bind, haste, linebreaker, strider_wu, commanding_cry, shield, unbreakable_coin, concussion, defense_level_up, offense_level_up, attack_power_up | Resistances: slash Ineffective x0.5; pierce Fatal x2; blunt Normal x1 | Passive 1 The Steed's Houndlike Loyalty (狗馬之心): passive_1_owned_requirement UNKNOWN_FROM_SCREENSHOT | [effects per screenshot] When activating Exalted Command, The Lord of Hongyuan Hong Lu gains Heishou Bolus Contamination: On Hit with Base Skill's Final Coin trigger Tremor Burst once per turn. If Family Hierarch Candidate Ishmael active: when Ishmael inflicts Rupture/Rupture Count via Skill effects that unit gains 3 Poise Potency 2x/turn excluding E.G.O; Turn Start: 1 Attack Power Up to Ishmael (+1 more if Ishmael has 10+ Poise Potency); After Obsidian Stormrider's Crescent Decapitator Ishmael uses Crimson Spring Assist Attack once/turn. Passive 2 Adept Vanguard (built-in / none owned): When applying Commanding Cry gain 3 Offense Level Up this turn and next; if already gained from this passive only next turn. Passive 3 Obsidian Stormrider (黑風馬脚): 5 Gluttony owned | Gain Linebreaker per listed conditions (max 3/turn); cannot gain via Obsidian Stormrider's Crescent Decapitator; with Shield gain floor(Shield HP/10) Defense Level max 5. Support Obsidian exoskeleton shall rend and protect my flesh: 4 Gluttony owned | Highest-max-HP ally: Combat Start Speed delta vs last turn x2 Defense Level max 5 (min Speed if not active last turn); Combat Start if ally <50% HP and Speed delta >=3 heal 50 HP once/Encounter. Skill 2 alt display: Crescent Blade Strike [月刀擊]. Skill 3 ALT Obsidian Stormrider's Crescent Decapitator [黑風馬脚月斬]: Wrath Slash base_power 5 coin_power +3 coins 4 offense_level 64 attack_weight 3 | If Speed faster Final Power +1. On Use: 1 Commanding Cry all other allies next turn once; Gain 3 Strider[Wu]; Coin Power +1 per 5 Rupture+Tremor max 2. Clash Win: if Speed faster +50% damage; 1 Concussion main target. Coins I-IV Unbreakable; Coin I On Hit 3 Rupture 4 Tremor; Coin II +2 Rupture Count +2 Tremor Count; Coin III 1 Concussion; Coin IV Tremor Burst reduce Tremor Count (listed twice per screenshot). defense_skill_sin Wrath (no dedicated column). source_type: user_screenshot. Data from user screenshots; passive 1 ownership requirement not fully visible."""

new_row = {
    "id_code": "heishou_pack_wu_branch_adept_yi_sang",
    "display_name": "Heishou Pack - Wu Branch Adept Yi Sang",
    "sinner": "Yi Sang",
    "faction": "H Corp; Heishou Pack; Wu Branch; Jia Family",
    "archetype": "rupture",
    "hp": 271,
    "atk": pd.NA,
    "def": 65,
    "speed_min": 4,
    "speed_max": 7,
    "identity_level": 60,
    "uptie_tier": 4,
    "skill_1_name": "Cut Down and Trample",
    "skill_1_attack_type": "Slash",
    "skill_1_sin": "Sloth",
    "skill_1_base_power": 3,
    "skill_1_coin_power": 1,
    "skill_1_coin_count": 3,
    "skill_1_offense_level": 61,
    "skill_1_attack_weight": 1,
    "skill_1_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_1_unbreakable_coin_count": 0,
    "skill_1_effect_tags": "rupture;rupture_count;tremor;bind;haste;linebreaker_conditional",
    "skill_1_effect_text_short": (
        "If Speed faster than target: Coin Power +1. On Use: if target has 5+ total Rupture+Tremor: Coin Power +1. "
        "Clash Win: Inflict 1 Bind next turn (activates up to 2 times per turn). "
        "Coin I On Hit: 2 Rupture. Coin II On Hit: +1 Rupture Count. Coin II On Hit: 2 Tremor."
    ),
    "skill_2_name": "Crescent Blade Strike",
    "skill_2_attack_type": "Slash",
    "skill_2_sin": "Envy",
    "skill_2_base_power": 4,
    "skill_2_coin_power": 5,
    "skill_2_coin_count": 2,
    "skill_2_offense_level": 62,
    "skill_2_attack_weight": 1,
    "skill_2_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_2_unbreakable_coin_count": 0,
    "skill_2_effect_tags": "rupture_count;tremor;tremor_burst;concussion;haste;linebreaker_conditional;deathrite_conditional",
    "skill_2_effect_text_short": (
        "If Speed faster than target: Coin Power +1. If Speed faster by 2+: +(Linebreaker on self ×20)% damage max 100%. "
        "On Use: Coin Power +1 per 5 total Rupture+Tremor on target max 2. On Use: Gain 2 Haste next turn once per turn. "
        "Coin I On Hit: +2 Rupture Count; 3 Tremor. Coin II On Hit: Tremor Burst then reduce Tremor Count by 1. "
        "Coin II On Hit: if target lacks Deathrite 1 Concussion; if has Deathrite 3 Rupture."
    ),
    "skill_3_name": "Cavalry's Vanguard Charge",
    "skill_3_attack_type": "Slash",
    "skill_3_sin": "Gluttony",
    "skill_3_base_power": 5,
    "skill_3_coin_power": 7,
    "skill_3_coin_count": 1,
    "skill_3_offense_level": 63,
    "skill_3_attack_weight": 1,
    "skill_3_copies": "UNKNOWN_FROM_SCREENSHOT",
    "skill_3_unbreakable_coin_count": 0,
    "skill_3_effect_tags": "rupture;tremor;tremor_burst;bind;haste;linebreaker;strider_wu;shield;unbreakable_coin;concussion_conditional",
    "skill_3_effect_text_short": (
        "If Speed faster: Final Power +1; +(Linebreaker on self ×20)% damage max 80%. +(Shield HP on self ×2)% damage max 50%. "
        "Before Use: at 5 Linebreaker consume all to use Obsidian Stormrider's Crescent Decapitator instead. "
        "On Use: Gain 3 Strider[Wu]; Coin Power +1 per 5 Rupture+Tremor max 2; at 3+ Linebreaker convert all Coins to Unbreakable Coins. "
        "Coin I On Hit: 2 Rupture; 2 Tremor. Coin II On Hit: 1 Bind next turn; at 3+ Linebreaker +1 Bind; +1 Tremor Count. "
        "Coin III On Hit: Tremor Burst then reduce Tremor Count by 1; at 2+ Strider[Wu]: 2 Concussion."
    ),
    "defense_skill_name": "Preparation Afore the Charge",
    "defense_skill_type": "Clashable Guard",
    "defense_skill_base_power": 3,
    "defense_skill_coin_power": 10,
    "defense_skill_level": 62,
    "defense_skill_attack_weight": 1,
    "defense_skill_effect_tags": "wrath;strider_wu;unbreakable_coin;negative_effect_cleanse",
    "defense_skill_effect_text_short": (
        "Combat Start: Gain 3 Strider[Wu] next turn. Turn End: Remove 1 random removable negative effect from self once per turn. Coin I: Unbreakable Coin."
    ),
    "status_tags": "rupture;rupture_count;tremor;tremor_count;tremor_burst;bind;haste;concussion",
    "passive_tags": "commanding_cry;heishou_bolus_contamination;linebreaker;strider_wu;poise_potency;attack_power_up;offense_level_up;defense_level_up",
    "ego_focus": "rupture;tremor;tremor_burst;sloth;envy;gluttony;wrath",
    "source_url": "UNKNOWN_FROM_SCREENSHOT",
    "source_note": source_note,
    "is_verified": True,
}

assert set(new_row.keys()) == set(cols_before), (set(new_row.keys()) ^ set(cols_before))

if (df_before["id_code"] == new_row["id_code"]).any():
    idx = df_before.index[df_before["id_code"] == new_row["id_code"]][0]
    for k, v in new_row.items():
        df_before.at[idx, k] = v
    df_before.to_csv(path, index=False)
    df_after = df_before
else:
    df_after = pd.concat([df_before, pd.DataFrame([new_row])], ignore_index=True)
    df_after.to_csv(path, index=False)

assert len(df_after) == n_before + 1
df_reload = pd.read_csv(path)
assert len(df_reload) == len(df_after)
assert list(df_reload.columns) == cols_before
first_id = df_reload.iloc[0]["id_code"]
assert first_id == "the_ring_pointillist_student_yi_sang"

row = df_reload[df_reload["id_code"] == "heishou_pack_wu_branch_adept_yi_sang"].iloc[0]
unknown_cols = [c for c in cols_before if str(row[c]) == "UNKNOWN_FROM_SCREENSHOT"]

print("OK pandas load; rows:", len(df_reload), "(was", n_before, ", appended)" if n_before + 1 == len(df_reload) else "")
print("UNKNOWN_FROM_SCREENSHOT columns:", unknown_cols)
print()
print("--- Row heishou_pack_wu_branch_adept_yi_sang ---")
for c in cols_before:
    print(f"{c}: {row[c]}")
