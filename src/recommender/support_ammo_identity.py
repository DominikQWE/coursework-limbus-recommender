"""
Build an Identity-level Ammo evidence profile
from three individual skill descriptions.

The profile describes textual evidence, not
current combat state or passive activation.
"""

from src.recommender.support_ammo_classifier import (
    classify_ammo_skill,
)


def assess_identity_ammo(
    skill_texts: list[str],
) -> dict:
    """
    Classify three Identity skills and preserve
    the skill numbers associated with each result.

    Skill numbers are 1-based.

    Overall status precedence:
        confirmed_spend
        unique_ammo_reference
        unknown
        not_observed

    Individual skill evidence is not discarded
    when a higher-priority status is present.
    """

    if not isinstance(skill_texts, (list, tuple)):
        raise TypeError(
            "skill_texts must be a list or tuple"
        )

    if len(skill_texts) != 3:
        raise ValueError(
            "Exactly three skill descriptions required"
        )

    for index, text in enumerate(skill_texts, start=1):
        if not isinstance(text, str):
            raise TypeError(
                f"Skill {index} description must be a string"
            )

    confirmed_spend_skills = []
    unique_ammo_skills = []
    unknown_skills = []

    skill_statuses = []

    for skill_number, text in enumerate(
        skill_texts,
        start=1,
    ):
        assessment = classify_ammo_skill(text)

        status = assessment["status"]
        skill_statuses.append(status)

        if assessment["explicit_ammo_spend"]:
            confirmed_spend_skills.append(skill_number)

        if assessment["unique_ammo_reference"]:
            unique_ammo_skills.append(skill_number)

        if status == "unknown":
            unknown_skills.append(skill_number)

    if confirmed_spend_skills:
        overall_status = "confirmed_spend"

    elif unique_ammo_skills:
        overall_status = "unique_ammo_reference"

    elif unknown_skills:
        overall_status = "unknown"

    else:
        overall_status = "not_observed"

    return {
        "status": overall_status,
        "confirmed_spend_skills": confirmed_spend_skills,
        "unique_ammo_skills": unique_ammo_skills,
        "unknown_skills": unknown_skills,
        "has_explicit_ammo_spend": bool(
            confirmed_spend_skills
        ),
        "skill_statuses": skill_statuses,
    }
