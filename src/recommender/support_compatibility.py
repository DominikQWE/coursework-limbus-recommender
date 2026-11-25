
from typing import Any


def estimate_support_compatibility(
    requirements: list[dict[str, Any]],
    activation_type: str,
    logical_operator: str,
    team_sin_distribution: dict[str, float],
) -> dict[str, Any]:
    """
    Estimate compatibility between an active team's
    Sin composition and Support Passive requirements.

    The result is a heuristic score, NOT the probability
    that a Support Passive activates in combat.
    """

    valid_sins = {
        "Wrath", "Lust", "Sloth",
        "Gluttony", "Gloom", "Pride", "Envy",
    }

    if not requirements:
        return {
            "score": None,
            "status": "unknown",
            "reason": "Missing requirements",
        }

    if logical_operator != "single":
        return {
            "score": None,
            "status": "unknown",
            "reason": "Complex requirement not supported yet",
        }

    if len(requirements) != 1:
        return {
            "score": None,
            "status": "unknown",
            "reason": "Expected exactly one requirement",
        }

    if activation_type not in {"owned", "res"}:
        return {
            "score": None,
            "status": "unknown",
            "reason": "Unsupported activation type",
        }

    req = requirements[0]

    if not isinstance(req, dict):
        return {
            "score": None,
            "status": "unknown",
            "reason": "Invalid requirement",
        }

    sin = req.get("sin")
    amount = req.get("amount")

    if sin not in valid_sins:
        return {
            "score": None,
            "status": "unknown",
            "reason": "Invalid Sin affinity",
        }

    if isinstance(amount, bool) or not isinstance(amount, int) or amount <= 0:
        return {
            "score": None,
            "status": "unknown",
            "reason": "Invalid required amount",
        }

    probability = team_sin_distribution.get(sin, 0.0)

    if (
        isinstance(probability, bool)
        or not isinstance(probability, (int, float))
        or not 0 <= probability <= 1
    ):
        return {
            "score": None,
            "status": "unknown",
            "reason": "Invalid Sin distribution",
        }

    expected_sin = 7 * probability

    score = round(
        min(1.0, expected_sin / amount),
        4,
    )

    return {
        "score": score,
        "status": "estimated",
        "sin": sin,
        "required_amount": amount,
        "activation_type": activation_type,
        "expected_sin_per_seven_skills": round(
            expected_sin,
            4,
        ),
        "reason": "Heuristic compatibility estimate",
    }
