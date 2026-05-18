"""
Build profiles for quality-aware identity recommendations (MVP 0.7.0).

Love/Hate mechanics are intentionally excluded from the charge profile.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class BuildProfile:
    profile_id: str
    display_name: str
    core_tags: tuple[str, ...]
    secondary_tags: tuple[str, ...]
    useful_attack_types: tuple[str, ...]
    useful_sins: tuple[str, ...] = ()
    passive_tags: tuple[str, ...] = ()
    unique_mechanics: tuple[str, ...] = ()
    description: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "profile_id": self.profile_id,
            "display_name": self.display_name,
            "core_tags": list(self.core_tags),
            "secondary_tags": list(self.secondary_tags),
            "useful_attack_types": list(self.useful_attack_types),
            "useful_sins": list(self.useful_sins),
            "passive_tags": list(self.passive_tags),
            "unique_mechanics": list(self.unique_mechanics),
            "description": self.description,
        }


# Tags that must never satisfy the charge profile (distinct unique resource).
LOVE_HATE_TAG_BLOCKLIST = frozenset(
    {
        "love_hate",
        "love_hate_count",
        "hysteria",
        "magical_arcana",
    }
)


BUILD_PROFILES: dict[str, BuildProfile] = {
    "bleed": BuildProfile(
        profile_id="bleed",
        display_name="Bleed",
        core_tags=("bleed", "bleed_count"),
        secondary_tags=("nails", "fanatic", "bloodfeast", "hardblood", "gaze"),
        useful_attack_types=("Pierce", "Slash"),
        useful_sins=("Envy", "Gloom", "Lust"),
        passive_tags=("fanatic", "bloodfeast", "hardblood", "damage_bonus"),
        unique_mechanics=("bloodfeast", "hardblood", "nails", "gaze"),
        description="Bleed / Bleed Count focus with N Corp. nails and bloodfeast synergies.",
    ),
    "rupture": BuildProfile(
        profile_id="rupture",
        display_name="Rupture",
        core_tags=("rupture", "rupture_count"),
        secondary_tags=(
            "tremor",
            "deathrite",
            "linebreaker",
            "strider",
            "tianjiu_stars_blade",
            "bind",
            "haste",
        ),
        useful_attack_types=("Slash", "Pierce"),
        useful_sins=("Sloth", "Envy", "Gluttony", "Wrath"),
        passive_tags=("deathrite", "linebreaker", "strider", "assist_defense"),
        unique_mechanics=("deathrite", "linebreaker", "strider_wu", "strider_mao", "tianjiu_stars_blade"),
        description="Rupture stacking with Heishou deathrite, linebreaker, and strider branches.",
    ),
    "tremor": BuildProfile(
        profile_id="tremor",
        display_name="Tremor",
        core_tags=("tremor", "tremor_count", "tremor_burst"),
        secondary_tags=("bind", "defense_level_up", "concussion", "rupture"),
        useful_attack_types=("Blunt", "Slash"),
        useful_sins=("Gluttony", "Wrath", "Sloth"),
        passive_tags=("tremor_burst", "concussion", "defense_level_up", "bind"),
        unique_mechanics=("concussion",),
        description="Tremor and Tremor Burst with bind and concussion support.",
    ),
    "sinking": BuildProfile(
        profile_id="sinking",
        display_name="Sinking",
        core_tags=("sinking", "sinking_count"),
        secondary_tags=("gloom", "sp_loss", "sp_heal", "damage_bonus"),
        useful_attack_types=("Blunt", "Pierce"),
        useful_sins=("Gloom", "Envy", "Sloth"),
        passive_tags=("sp_loss", "damage_bonus", "sp_heal"),
        unique_mechanics=(),
        description="Sinking stacks with SP manipulation and gloom affinity.",
    ),
    "burn": BuildProfile(
        profile_id="burn",
        display_name="Burn",
        core_tags=("burn",),
        secondary_tags=("wrath", "lust", "attack_power_up", "rupture", "bleed"),
        useful_attack_types=("Slash", "Blunt"),
        useful_sins=("Wrath", "Lust", "Gluttony"),
        passive_tags=("burn", "attack_power_up", "damage_bonus"),
        unique_mechanics=(),
        description="Burn potency with wrath/lust sin lines and attack power buffs.",
    ),
    "poise": BuildProfile(
        profile_id="poise",
        display_name="Poise",
        core_tags=("poise", "poise_count"),
        secondary_tags=("damage_bonus", "damage_up", "protection", "defense_level_up"),
        useful_attack_types=("Slash", "Pierce", "Blunt"),
        useful_sins=("Pride", "Sloth", "Envy"),
        passive_tags=("poise", "poise_count", "damage_bonus", "poise_potency"),
        unique_mechanics=(),
        description="Poise and Poise Count sustain with damage amplification.",
    ),
    "charge": BuildProfile(
        profile_id="charge",
        display_name="Charge",
        core_tags=("charge", "charge_count"),
        secondary_tags=("speed", "damage_bonus", "clash_power", "haste", "final_power"),
        useful_attack_types=("Pierce", "Blunt", "Slash"),
        useful_sins=("Gloom", "Pride", "Envy"),
        passive_tags=("charge", "speed", "damage_bonus", "clash_power"),
        unique_mechanics=("borrowed_time",),
        description=(
            "Generic Charge resource (not Love/Hate). Speed and clash power synergies."
        ),
    ),
}


def get_build_profile(profile_id: str) -> BuildProfile:
    key = profile_id.strip().lower()
    if key not in BUILD_PROFILES:
        allowed = ", ".join(sorted(BUILD_PROFILES))
        raise KeyError(f"Unknown profile_id '{profile_id}'. Allowed: {allowed}")
    return BUILD_PROFILES[key]


def list_profile_ids() -> list[str]:
    return sorted(BUILD_PROFILES.keys())
