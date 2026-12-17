
import re


EFFECT_PATTERNS = {
    "clash_power_bonus": [
        # Reverse order: ally gains +1 Clash Power.
        # Excludes the distinct Clash Power Up status.
        r"\b(?:gain|gains|grant|grants|receive|receives)\s+"
        r"\+?\d+\s+Clash\s+Power\b"
        r"(?!\s+Up\b)",

        r"\bClash\s+Power\s*\+\d+\b",
    ],

    "attack_power_up": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Attack\s+Power\s+Up\b",
    ],

    "defense_power_up": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Defense\s+Power\s+Up\b",

        # Enumeration after an earlier gain/apply action.
        r",\s*\+?\d+\s+Defense\s+Power\s+Up\b",
    ],

    "protection_gain": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Protection\b",

        # Alternative effect in an enumeration.
        r"\bor\s+\+?\d+\s+Protection\b",
    ],

    "sp_loss": [
        r"\b(?:lose|loses|lost)\s+"
        r"\+?\d+(?:\.\d+)?\s+(?:SP|Sanity)\b",

        r"\b(?:reduce|reduces|decrease|decreases)\s+"
        r"(?:an?\s+ally(?:'s)?\s+)?"
        r"(?:SP|Sanity)\s+by\s+\d+\b",
    ],

    "ammo_restore": [
        # Direct restoration: Restore 3 Ammo.
        r"\b(?:restore|restores|regain|regains|"
        r"recover|recovers|replenish|replenishes)\s+"
        r"\+?\d+\s+Ammo\b",

        # Formula-based restoration:
        # regain half of the maximum Ammo capacity.
        r"\b(?:restore|restores|regain|regains|"
        r"recover|recovers|replenish|replenishes)\s+"
        r"(?:half|all|a\s+portion)\s+of\s+"
        r"(?:the\s+)?(?:maximum|max|remaining)\s+"
        r"Ammo\b",

        # Alternative amount-based phrasing.
        r"\b(?:restore|restores|regain|regains|"
        r"recover|recovers|replenish|replenishes)\s+"
        r"Ammo\s+(?:by\s+)?\+?\d+\b",
    ],

    "bleed_count_application": [
        # Direct form: inflict +2 Bleed Count.
        r"\b(?:inflict|inflicts|apply|applies)\s+"
        r"\+?\d+\s+Bleed\s+Count\b",

        # Known wiki.gg Bleed tooltip.
        r"\b(?:inflict|inflicts|apply|applies)\s+"
        r"\+?\d+\s+Bleed\s+Bleed\s+"
        r"The next Y time\(s\) this unit tosses "
        r"an attack skill Coin, take X fixed damage\."
        r"\s+Count\b",
    ],

    "tremor_burst_bonus": [
        # Direct additional Tremor Burst.
        r"\b(?:trigger|triggers|triggering)\s+"
        r"an?\s+additional\s+Tremor\s+Burst\b",

        # Extra Tremor Burst with optional numeric count.
        r"\b(?:trigger|triggers)\s+"
        r"\+?\d+\s+(?:additional\s+)?"
        r"Tremor\s+Burst\b",

        # Alternate wording.
        r"\badditional\s+Tremor\s+Burst\b",
    ],

    "tremor_count_bonus": [
        # Direct form: gains +1 more Tremor Count.
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+(?:more|additional|extra)\s+"
        r"Tremor\s+Count\b",

        # Known wiki.gg Tremor tooltip.
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+(?:more|additional|extra)\s+"
        r"Tremor\s+Tremor\s+"
        r"When hit by attacks that trigger Tremor Burst, "
        r"raise the Stagger Threshold by X\. "
        r"Lasts Y turn\(s\)\.\s+Count\b",
    ],

    "fanatic_application": [
        r"\b(?:apply|applies|gain|gains|"
        r"inflict|inflicts|give|gives)\s+"
        r"\+?\d+\s+Fanatic\b",
    ],

    "k_corp_ampule_application": [
        r"\b(?:give|gives|apply|applies|"
        r"gain|gains|grant|grants)\s+"
        r"\+?\d+\s+K\s+Corp\.?\s+Ampule\b",
    ],

    "assist_application": [
        r"\b(?:apply|applies|applied|"
        r"gain|gains|give|gives|grant|grants)\s+"
        r"Assist\b",
    ],

    "stagger_recovery": [
        # Active recovery of a selected unit.
        # Avoids "Recover from Stagger" in the
        # Battlefield Retreat status definition.
        r"\b(?:recovers|recovered)\s+from\s+Stagger\b",
    ],

    "battlefield_retreat": [
        # Explicit execution of Battlefield Retreat.
        # Avoid matching the embedded status definition.
        r"\b(?:perform|performs|performed)\s+"
        r"(?:an?\s+)?Battlefield\s+Retreat\b",
    ],

    "bloodfeast_multiplier": [
        # Direct form without tooltip.
        r"\bamount\s+of\s+Bloodfeast\s+"
        r"is\s+multiplied\s+by\s+"
        r"\d+(?:\.\d+)?\b",

        # Known wiki.gg Bloodfeast tooltip:
        # identify its beginning and specific ending.
        r"\bamount\s+of\s+Bloodfeast\s+"
        r"Bloodfeast\s+-\s+Max Value:\s*999\b"
        r".{0,650}?"
        r"consumes\s+it\s+first\.\s+"
        r"is\s+multiplied\s+by\s+"
        r"\d+(?:\.\d+)?\b",
    ],

    "haste_gain": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+(?:additional\s+)?Haste\b",
    ],

    "hp_heal": [
        r"\bheal(?:s)?\s+\d+\s+HP\b",
        r"\bheal(?:s)?\s+\d+\s+additional\s+HP\b",
        r"\bheal(?:s)?\s+HP\s+equal\s+to\b",

        # Formula-based healing, allowing embedded wiki tooltips.
        r"\bheal\s*\([^)]{1,500}\)\s*HP\b",
    ],
    "sp_heal": [
        r"\bheal(?:s)?\s+\d+\s+SP\b",

        # Formula-based SP recovery.
        r"\bheal\s*\([^)]{1,500}\)\s*SP\b",
    ],
    "damage_bonus": [
        # Formula: +(types of Deathrites x 3)% damage.
        r"\bDeal\s+\+\("
        r"types\s+of\s+Deathrites\s+on\s+target"
        r"\s*[x?*]\s*\d+"
        r"\)%\s+damage\b",

        # Formula: +(Speed difference x 3)% more damage.
        r"\bdeal\s+\+\("
        r"Speed\s+difference\s*[x?*]\s*\d+"
        r"\)%\s+(?:more\s+)?damage\b",

        # Scaling: +3% for every point of Speed difference.
        r"\+\d+(?:\.\d+)?%\s+for\s+every\s+"
        r"point\s+of\s+Speed\s+difference\b",

        r"\bdeal(?:s)?\s+\+\d+(?:\.\d+)?%"
        r"\s+(?:\w+\s+){0,3}damage\b",

        # Both offensive gain and increased incoming damage.
        r"\bdeal(?:s)?\s+and\s+take(?:s)?\s+"
        r"\+\d+(?:\.\d+)?%\s+damage\b",

        # Damage scaling explicitly tied to Rupture.
        r"\bdeal(?:s)?\s+more\s+damage"
        r"[\s\S]{0,250}?\+\d+(?:\.\d+)?%"
        r"\s+per\s+Rupture\b",
    ],
    "damage_taken_increase": [
        # Ally deals more damage but also receives more.
        r"\bdeal(?:s)?\s+and\s+take(?:s)?\s+"
        r"\+\d+(?:\.\d+)?%\s+damage\b",

        # Explicitly increased incoming damage.
        r"\btake(?:s)?\s+\+\d+(?:\.\d+)?%"
        r"\s+damage\b",
    ],

    "damage_reduction": [
        r"\btake(?:s)?\s+-\d+(?:\.\d+)?%"
        r"\s+damage\b",
    ],
    "shield_gain": [
        r"\bgain(?:s)?\s+\d+\s+Shield\b",

        # Shield amount expressed as a formula.
        r"\bgain(?:s)?\s+\([^)]{1,100}\)%"
        r"\s+of\s+(?:the\s+)?max\s+HP"
        r"\s+as\s+Shield\b",
    ],
    "charge_gain": [
        r"\bgain(?:s)?\s+\+?\d+\s+Charge\b",
    ],
    "burn_application": [
        r"\binflict(?:s)?\s+\+?\d+"
        r"\s+(?:additional\s+|more\s+)?Burn\b",
    ],
    "bleed_application": [
        r"\binflict(?:s)?\s+\+?\d+"
        r"\s+(?:additional\s+|more\s+)?Bleed\b",
    ],
    "sinking_application": [
        r"\binflict(?:s)?\s+\+?\d+"
        r"\s+(?:additional\s+|more\s+)?Sinking\b",
    ],
    "rupture_application": [
        r"\binflict(?:s)?\s+\+?\d+"
        r"\s+(?:additional\s+|more\s+)?Rupture\b",
    ],
    "defense_power_bonus": [
        # Guard Skill Final Power granted to an ally.
        r"\b(?:gain|gains|grant|grants|receive|receives)\s+"
        r"\+?\d+\s+Guard\s+Skills?\s+Final\s+Power\b",

        r"\bgain(?:s)?\s+Final\s+Power\s+\+\d+"
        r"\s+for\s+(?:its\s+)?Defense\s+Skills\b",
        r"\+\d+\s+counter\s+skill\s+final\s+Power\b",
    ],
    "damage_up_buff": [
        # Status amount calculated from received damage.
        r"\b(?:gain|gains|apply|applies)\s+"
        r"(?:Blunt|Slash|Pierce)\s+DMG\s+Up\b",

        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+"
        r"(?:Blunt|Slash|Pierce|Wrath|Lust|Sloth|"
        r"Gluttony|Gloom|Pride|Envy)\s+DMG\s+Up\b",
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Damage\s+Up\b",
        r"\b(?:apply|applies|gain|gains)\s+\+?\d+\s+Haste"
        r"(?:\s+Haste\s+Speed\s+\+X\s+for\s+this\s+turn\.)?"
        r"\s+and\s+\+?\d+\s+Damage\s+Up\b",
    ],
    "defense_level_up": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"(?:an\s+additional\s+)?"
        r"\+?\d+\s+Defense\s+Level\s+Up\b",
    ],
    "defense_level_down": [
        r"\binflict(?:s)?\s+\+?\d+\s+"
        r"Defense\s+Level\s+Down\b",
    ],
    "offense_level_down": [
        r"\binflict(?:s)?\s+\+?\d+\s+"
        r"Offense\s+Level\s+Down\b",
    ],
    "poise_gain": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Poise\b",
    ],
    "clash_power_up": [
        r"\b(?:gain|gains|apply|applies)\s+"
        r"\+?\d+\s+Clash\s+Power\s+Up\b",
    ],
    "nails_application": [
        r"\binflict(?:s)?\s+\+?\d+\s+Nails\b",
    ],
    "max_charge_increase": [
        r"\bMax\s+Charge\b\s*\+?\d+\b",

        # Wiki tooltip inserted after the Charge name.
        r"\bMax\s+Charge\s+Charge\s+"
        r"Resource used by certain skills for additional effects\.\s+"
        r"Its Count can go up to 20\.\s+"
        r"Count lowers by 1 at the end of each turn\.\s+"
        r"Count\s+\+?\d+\b",
    ],
}


def classify_support_effect(
    effect_text: str,
) -> dict:
    """
    Conservative, rule-based Support Passive
    effect classifier.

    Returns evidence for each detected tag.
    Results remain provisional until reviewed.
    """

    if not isinstance(effect_text, str):
        raise TypeError(
            "effect_text must be a string"
        )

    normalized = " ".join(effect_text.split())

    if not normalized:
        return {
            "status": "empty",
            "tags": [],
            "evidence": {},
            "requires_review": True,
        }

    evidence = {}

    for tag, patterns in EFFECT_PATTERNS.items():
        matches = []

        for pattern in patterns:
            for match in re.finditer(
                pattern,
                normalized,
                flags=re.IGNORECASE,
            ):
                fragment = match.group(0)

                # A condition describing existing Max Charge
                # is not an effect that grants Max Charge.
                if tag == "max_charge_increase":
                    prefix = normalized[
                        max(0, match.start() - 160):
                        match.start()
                    ]

                    condition = re.search(
                        r"\b(?:if|when)\s+"
                        r"(?:the\s+)?"
                        r"(?:ally|unit|target|enemy)\s+"
                        r"has\s*$",
                        prefix,
                        flags=re.IGNORECASE,
                    )

                    if condition:
                        continue

                # Do not treat an enemy's existing
                # Clash Power as a granted ally bonus.
                if tag == "clash_power_bonus":
                    prefix = normalized[
                        max(0, match.start() - 120):
                        match.start()
                    ]

                    enemy_condition = re.search(
                        r"\b(?:if|when)\s+"
                        r"(?:the\s+)?"
                        r"(?:enemy|target|opponent)\s+"
                        r"has\s*$",
                        prefix,
                        flags=re.IGNORECASE,
                    )

                    if enemy_condition:
                        continue


                if tag == "clash_power_bonus":
                    prefix = normalized[:match.start()]
                    nearby = prefix[-200:]

                    # Ignore Clash Power text inside
                    # the known Assist status tooltip.
                    assist_context = (
                        "Assist [" in nearby
                        and "Max Stack: 1" in nearby
                        and "5+ negative effects" in nearby
                    )

                    if assist_context:
                        # Only suppress the first direct
                        # Clash Power fragment in tooltip.
                        context_start = nearby.rfind(
                            "5+ negative effects"
                        )

                        after_condition = nearby[
                            context_start:
                        ]

                        if (
                            "Clash Power" not in after_condition
                            and re.search(
                                r"5\+ negative effects,\s*$",
                                nearby,
                                flags=re.IGNORECASE,
                            )
                        ):
                            continue


                # Exclude damage text embedded in the
                # known Assist status explanation.
                # Do not suppress independent bonuses.
                if tag == "damage_bonus":
                    prefix = normalized[:match.start()]

                    # Match only the immediate Assist
                    # status explanation before damage.
                    # Inspect only the nearby explanation,
                    # not every earlier occurrence of Assist.
                    nearby = prefix[-200:]

                    is_assist_explanation = (
                        "Assist [" in nearby
                        and "Max Stack: 1" in nearby
                        and "5+ negative effects" in nearby
                        and "Clash Power +1" in nearby
                        and fragment.casefold()
                        == "deal +10% damage"
                    )

                    if is_assist_explanation:
                        continue

                if fragment not in matches:
                    matches.append(fragment)

        if matches:
            evidence[tag] = matches

    tags = sorted(evidence)

    return {
        "status": (
            "classified" if tags
            else "unclassified"
        ),
        "tags": tags,
        "evidence": evidence,
        "requires_review": True,
    }
