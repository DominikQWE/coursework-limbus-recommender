
from urllib.parse import quote

from scripts.import_identities_from_web import parse_identity_page


SINNERS = [
    "Yi Sang",
    "Faust",
    "Don Quixote",
    "Ryoshu",
    "Meursault",
    "Hong Lu",
    "Heathcliff",
    "Ishmael",
    "Rodion",
    "Sinclair",
    "Outis",
    "Gregor",
]


def main():
    print("=== LCB IDENTITY PARSING AUDIT ===")

    for sinner in SINNERS:
        title = f"LCB Sinner {sinner}"
        url = (
            "https://limbuscompany.wiki.gg/wiki/"
            + quote(title.replace(" ", "_"))
        )

        result = parse_identity_page(url)
        skills = result.get("skills", [])
        defense = result.get("defense_skill", {})

        skill_names = [
            skill.get("name", "") for skill in skills
        ]

        print(f"\n{title}")
        print("HTTP:", result.get("_http_status"))
        print("Level:", result.get("identity_level"))
        print("Uptie:", result.get("uptie_tier"))
        print("Skills:", skill_names)
        print("Defense:", defense.get("name"))
        print("Status:", result.get("_import_status"))
        print("Limitations:", result.get("_limitations"))
        print("HP:", repr(result.get("hp")))
        print("Speed:", result.get("speed_min"), "-", result.get("speed_max"))

        for index, skill in enumerate(skills, start=1):
            print(
                f"  S{index}:"
                f" Base={skill.get('base_power')}"
                f" CoinPower={skill.get('coin_power')}"
                f" Coins={skill.get('coin_count')}"
                f" Offense={skill.get('offense_level')}"
                f" Weight={repr(skill.get('attack_weight'))}"
            )

        print(
            "  Defense:"
            f" Base={defense.get('base_power')}"
            f" CoinPower={defense.get('coin_power')}"
            f" Level={defense.get('level')}"
            f" Weight={repr(defense.get('attack_weight'))}"
        )


if __name__ == "__main__":
    main()
