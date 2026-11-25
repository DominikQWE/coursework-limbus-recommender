
from collections import Counter
from unicodedata import normalize

from src.recommender.sin_resource_estimator import (
    SINS,
    estimate_identity_sin_distribution,
)


def sinner_name_key(name: str) -> str:
    key = normalize("NFC", " ".join(name.split())).casefold()
    return "ryoshu" if key == "ryōshū" else key


def validate_team_sin_roster(identities: list[dict]) -> tuple[list[str], list[str]]:
    """Validate the seven active Identity and Sinner labels."""
    if len(identities) != 7:
        raise ValueError(
            "Exactly 7 active Identities are required"
        )

    sinners = [
        identity.get("sinner")
        for identity in identities
    ]

    if any(not isinstance(sinner, str) or not sinner.strip() for sinner in sinners):
        raise ValueError("Missing Sinner information")

    sinners = [sinner.strip() for sinner in sinners]
    if len({sinner_name_key(sinner) for sinner in sinners}) != 7:
        raise ValueError(
            "Active Identities must belong to "
            "7 different Sinners"
        )

    identity_ids = [
        identity.get("id_code")
        for identity in identities
    ]

    if any(not isinstance(identity_id, str) or not identity_id.strip() for identity_id in identity_ids):
        raise ValueError("Missing Identity ID")

    identity_ids = [identity_id.strip() for identity_id in identity_ids]
    if len(set(identity_ids)) != 7:
        raise ValueError("Duplicate Identity IDs")

    return identity_ids, sinners


def estimate_team_sin_profile(
    identities: list[dict],
) -> dict:
    """
    Estimate Sin distribution for seven active Identities.

    Assumptions:
    - Exactly 7 active Identities.
    - Each belongs to a different Sinner.
    - Each Identity has 6 attack skill copies.
    - Each Identity contributes equal weight.

    This is a deck-composition model, not a
    turn-by-turn combat simulation.
    """
    identity_ids, sinners = validate_team_sin_roster(identities)

    total_counts = Counter({
        sin: 0 for sin in SINS
    })

    identity_profiles = []

    for identity in identities:
        profile = estimate_identity_sin_distribution(
            identity
        )

        identity_profiles.append(profile)

        total_counts.update(
            profile["sin_counts"]
        )

    total_copies = sum(total_counts.values())

    assert total_copies == 42

    distribution = {
        sin: round(
            total_counts[sin] / total_copies,
            6,
        )
        for sin in SINS
    }

    # Expected Sin composition of 7 attack-skill
    # selections under the simplified equal-weight
    # model.
    expected_per_seven = {
        sin: round(
            7 * distribution[sin],
            4,
        )
        for sin in SINS
    }

    return {
        "active_identity_ids": identity_ids,
        "active_sinners": sinners,
        "identity_count": 7,
        "total_skill_copies": total_copies,
        "sin_counts": dict(total_counts),
        "sin_distribution": distribution,
        "expected_sin_per_seven_skills": (
            expected_per_seven
        ),
        "identity_profiles": identity_profiles,
    }
