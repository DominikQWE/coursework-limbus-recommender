
from pathlib import Path
import pandas as pd

data_path = Path("data/interim/identities_seed.csv")
df = pd.read_csv(data_path, keep_default_na=False)

mask = (
    (df["sinner"] == "UNKNOWN_FROM_SOURCE")
    & df["display_name"].str.contains("Ryōshū", regex=False)
)

print(f"Знайдено записів Ryoshu: {mask.sum()}")

assert mask.sum() == 14, "Кількість записів відрізняється від очікуваної!"

df.loc[mask, "sinner"] = "Ryoshu"

assert df["id_code"].is_unique, "Знайдено дублікати id_code!"
assert not (df["sinner"] == "UNKNOWN_FROM_SOURCE").any(), \
    "Залишилися нерозпізнані грішники!"

df.to_csv(data_path, index=False, encoding="utf-8-sig")

print("Виправлення завершено.")
print(df["sinner"].value_counts().to_string())
