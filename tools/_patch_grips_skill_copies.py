import pandas as pd
from pathlib import Path

path = Path("data/interim/identities_seed.csv")
df = pd.read_csv(path)
for c in (
    "skill_1_coin_count",
    "skill_1_copies",
    "skill_2_coin_count",
    "skill_2_copies",
    "skill_3_coin_count",
    "skill_3_copies",
):
    df[c] = df[c].astype(object)
idx = df.index[df["id_code"] == "the_one_who_grips_faust"][0]

sn = df.at[idx, "source_note"]
insert = (
    "skill_copy_vs_coin_rule: xN near a skill name means number of skill copies in the deck, not coin count. "
    "Coin count is read from coin icons and Coin I / Coin II / Coin III effect sections. | "
    "Skills deck metadata | skill_1_name: Cackle | skill_1_copies: 3 | skill_1_coins: 2 | "
    "skill_2_name: The Gripping | skill_2_copies: 2 | skill_2_coins: 3 | "
    "skill_3_name: Execution | skill_3_copies: 1 | skill_3_coins: 3 | "
    "defense_skill_name: Such Filth | defense_skill_type: Evade | defense_skill_coins: 1 | "
)
if "skill_copy_vs_coin_rule:" not in sn:
    sn = sn.replace("rarity: 000 | identity_name:", "rarity: 000 | " + insert + "identity_name:")
else:
    # refresh Skills deck metadata block if re-run
    pass

df.at[idx, "source_note"] = sn
df.at[idx, "skill_1_coin_count"] = 2
df.at[idx, "skill_1_copies"] = 3
df.at[idx, "skill_2_coin_count"] = 3
df.at[idx, "skill_2_copies"] = 2
df.at[idx, "skill_3_coin_count"] = 3
df.at[idx, "skill_3_copies"] = 1

df.to_csv(path, index=False)

df2 = pd.read_csv(path)
row = df2[df2["id_code"] == "the_one_who_grips_faust"].iloc[0]


def _as_int(x):
    if pd.isna(x):
        return None
    return int(float(str(x).strip()))


assert _as_int(row["skill_1_copies"]) == 3
assert _as_int(row["skill_2_copies"]) == 2
assert _as_int(row["skill_3_copies"]) == 1
assert _as_int(row["skill_1_coin_count"]) == 2
assert _as_int(row["skill_2_coin_count"]) == 3
assert _as_int(row["skill_3_coin_count"]) == 3
assert str(row["skill_1_copies"]) != "UNKNOWN_FROM_SCREENSHOT"
assert str(row["skill_2_copies"]) != "UNKNOWN_FROM_SCREENSHOT"
assert str(row["skill_3_copies"]) != "UNKNOWN_FROM_SCREENSHOT"

sn2 = str(row["source_note"])
assert "skill_copy_vs_coin_rule:" in sn2
assert "skill_1_copies: 3" in sn2 and "skill_1_coins: 2" in sn2

print("pandas OK")
# Fragment: skill-related parts of source_note
start = sn2.find("skill_copy_vs_coin_rule:")
end = sn2.find("Passive scope |")
if end == -1:
    end = len(sn2)
print("=== source_note fragment (skills / defense metadata) ===")
print(sn2[start:end].strip())
