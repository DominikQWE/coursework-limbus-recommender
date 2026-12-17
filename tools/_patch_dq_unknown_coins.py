"""Replace inappropriate UNKNOWN_FROM_SCREENSHOT coin labels for La Manchaland Don Quixote seed row."""
import pandas as pd
from pathlib import Path

path = Path("data/interim/identities_seed.csv")
df = pd.read_csv(path)
mask = df["id_code"] == "the_manager_of_la_manchaland_don_quixote"
idx = df.index[mask][0]

sn = df.at[idx, "source_note"]

sn = sn.replace(
    "Coin I effect: UNKNOWN_FROM_SCREENSHOT.",
    "Coin I: no additional listed effect.",
)

old_skill3_alt_tail = (
    "Coins I-IV Unbreakable. Coin IV On Hit 8 Bleed +4 Bleed Count. Attack End If target defeated 5 Bleed +1 Bleed Count vs all enemies. "
    "Coin I/II/III On Hit specifics: UNKNOWN_FROM_SCREENSHOT."
)
new_skill3_alt_tail = (
    "Coin I: Unbreakable Coin; no additional listed effect. Coin II: Unbreakable Coin; no additional listed effect. "
    "Coin III: Unbreakable Coin; no additional listed effect. Coin IV: Unbreakable Coin. "
    "Coin IV On Hit: Inflict 8 Bleed and +4 Bleed Count. "
    "Attack End: If target is defeated, inflict 5 Bleed and +1 Bleed Count against all enemies."
)
assert old_skill3_alt_tail in sn
sn = sn.replace(old_skill3_alt_tail, new_skill3_alt_tail, 1)

sn = sn.replace(
    "Coin I UNKNOWN_FROM_SCREENSHOT.",
    "Coin I: no additional listed effect.",
)

old_notes = (
    "source_notes: Data from user screenshots. Passive Res near sin icons normalized as owned requirement not damage resistance. "
    "Resistances from Summary only. Some empowered Coin I/II/III details UNKNOWN_FROM_SCREENSHOT. "
    "Combat passives active only in active team; support passive only in support slot."
)
new_notes = (
    "source_notes: Data from user screenshots. Passive Res near sin icons normalized as owned requirement not damage resistance. "
    "Resistances from Summary only. "
    "Coins may exist without individual listed effects. If a visible coin has no listed effect text, "
    'it is recorded as "no additional listed effect", not UNKNOWN_FROM_SCREENSHOT (unless cropped/unreadable). '
    "Combat passives active only in active team; support passive only in support slot."
)
assert old_notes in sn
sn = sn.replace(old_notes, new_notes, 1)

df.at[idx, "source_note"] = sn

df.at[idx, "skill_3_effect_text_short"] = (
    "On Hit: heal 50% HP damage dealt max 10. On Use: Clash Power +1 per 10 Hardblood max 2; Coin Power +1 per 5 Bleed max 2; "
    "Consume up to 50 Bloodfeast for 1 Hardblood per 10; if fail gain 10 Bleed. +5% damage per Bleed max 50%; "
    "+20% damage per 100 Bloodfeast Consumed self max 100%. Attack End: If target defeated Bloodfeast +60; gain 10 Hardblood once per turn. "
    "Coin I: no additional listed effect. Coin II: no additional listed effect. Coin III On Hit: Inflict 3 Bleed."
)

df.at[idx, "defense_skill_effect_text_short"] = (
    "Clashable Counter. Combat Start: Consume up to 50 Bloodfeast; 1 Hardblood per 10; if fail gain 10 Bleed. "
    "Combat Start: To least-HP ally apply 1 Shimmering[Bloodfiend] per 50 Bloodfeast Consumed shared max 15 once per turn. "
    "Coin I: no additional listed effect. Coin II On Hit: Inflict +2 Bleed Count."
)

df.to_csv(path, index=False)

df2 = pd.read_csv(path)
row = df2[df2["id_code"] == "the_manager_of_la_manchaland_don_quixote"].iloc[0]
sn2 = str(row["source_note"])

unk_cells = []
for c in df2.columns:
    v = row[c]
    if pd.isna(v):
        continue
    if "UNKNOWN_FROM_SCREENSHOT" in str(v):
        unk_cells.append(c)

print("pandas OK")
print("Cells still containing substring UNKNOWN_FROM_SCREENSHOT:", unk_cells)

print("\n=== skill_3_effect_text_short ===")
print(row["skill_3_effect_text_short"])

print("\n=== source_note: skill_1_alt_effects (through next segment) ===")
a = sn2.find("skill_1_alt_effects:")
b = sn2.find("skill_2_alt_effects:", a)
print(sn2[a:b].rstrip(" |"))

print("\n=== source_note: skill_3_alt_effects (through next segment) ===")
a = sn2.find("skill_3_alt_effects:")
b = sn2.find("defense_skill_alt_effects:", a)
print(sn2[a:b].rstrip(" |"))

print("\n=== defense_skill_effect_text_short ===")
print(row["defense_skill_effect_text_short"])

print("\n=== source_note: defense_skill_alt_effects (through next segment) ===")
a = sn2.find("defense_skill_alt_effects:")
b = sn2.find("source_notes:", a)
print(sn2[a:b].rstrip(" |"))

print("\n=== source_notes segment ===")
c = sn2.find("source_notes:")
d = sn2.find("source_type:", c)
print(sn2[c:d].rstrip(" |"))
