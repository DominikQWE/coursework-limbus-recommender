
from typing import Any


def evaluate_support_activation(
    requirements: list[dict[str, Any]],
    activation_type: str,
    logical_operator: str,
    owned_resources: dict[str, int] | None = None,
) -> dict[str, Any]:
    """
    Evaluate Support Passive activation conditions.

    Returns:
        status: active, inactive, or unknown
        reason: explanation of the result
    """

    if not isinstance(requirements, list) or not requirements:
        return {
            "status": "unknown",
            "reason": "Missing or invalid requirements",
        }

    if activation_type not in {"owned", "res"}:
        return {
            "status": "unknown",
            "reason": "Unsupported activation type",
        }

    if logical_operator not in {"single", "and"}:
        return {
            "status": "unknown",
            "reason": "Unknown logical operator",
        }

    valid_sins = {
        "Wrath",
        "Lust",
        "Sloth",
        "Gluttony",
        "Gloom",
        "Pride",
        "Envy",
    }

    for requirement in requirements:
        if not isinstance(requirement, dict):
            return {
                "status": "unknown",
                "reason": "Invalid requirement structure",
            }

        sin = requirement.get("sin")
        amount = requirement.get("amount")

        if sin not in valid_sins:
            return {
                "status": "unknown",
                "reason": "Unknown Sin affinity",
            }

        if isinstance(amount, bool) or not isinstance(
            amount, int
        ) or amount <= 0:
            return {
                "status": "unknown",
                "reason": "Invalid required amount",
            }

    if logical_operator == "single" and len(requirements) != 1:
        return {
            "status": "unknown",
            "reason": "Single operator requires one condition",
        }

    if activation_type == "res":
        return {
            "status": "unknown",
            "reason": (
                "Resonance requires selected skills "
                "for the current turn"
            ),
        }

    if owned_resources is None:
        return {
            "status": "unknown",
            "reason": "Owned resources not provided",
        }

    for requirement in requirements:
        sin = requirement["sin"]
        required = requirement["amount"]

        available = owned_resources.get(sin, 0)

        if isinstance(available, bool) or not isinstance(
            available, int
        ) or available < 0:
            return {
                "status": "unknown",
                "reason": f"Invalid resource value for {sin}",
            }

        if available < required:
            return {
                "status": "inactive",
                "reason": (
                    f"Not enough {sin}: "
                    f"{available}/{required}"
                ),
            }

    return {
        "status": "active",
        "reason": "All activation requirements satisfied",
    }
