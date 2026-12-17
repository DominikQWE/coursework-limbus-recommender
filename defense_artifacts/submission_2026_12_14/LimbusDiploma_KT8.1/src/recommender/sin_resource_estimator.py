
from collections import Counter

SINS = (
    "Wrath",
    "Lust",
    "Sloth",
    "Gluttony",
    "Gloom",
    "Pride",
    "Envy",
)


def estimate_identity_sin_distribution(identity: dict) -> dict:
    """
    Calculate Sin distribution from an Identity's
    attack skill copies.

    This describes skill composition, not guaranteed
    resource generation in combat.
    """

    counts = Counter({sin: 0 for sin in SINS})

    for number in (1, 2, 3):
        sin = str(
            identity.get(f"skill_{number}_sin", "")
        ).strip().capitalize()

        raw_copies = identity.get(
            f"skill_{number}_copies"
        )

        if sin not in SINS:
            raise ValueError(
                f"Invalid Sin for skill {number}: {sin}"
            )

        if isinstance(raw_copies, bool):
            raise ValueError("Invalid skill copies")

        try:
            copies = int(raw_copies)
        except (TypeError, ValueError):
            raise ValueError(
                f"Invalid copies for skill {number}"
            ) from None

        if copies <= 0:
            raise ValueError(
                f"Skill {number} must have copies > 0"
            )

        counts[sin] += copies

    total = sum(counts.values())

    if total != 6:
        raise ValueError(
            f"Expected 6 attack skills, got {total}"
        )

    distribution = {
        sin: round(counts[sin] / total, 6)
        for sin in SINS
    }

    return {
        "id_code": identity.get("id_code", ""),
        "total_skill_copies": total,
        "sin_counts": dict(counts),
        "sin_distribution": distribution,
    }
