
from src.recommender.support_requirement_parser import (
    extract_support_requirement_from_html,
)

from src.recommender.multi_sin_requirement_parser import (
    extract_multi_sin_requirement,
)


def extract_unified_support_requirement(
    html: str,
    passive_name: str,
) -> dict | None:

    multi_result = extract_multi_sin_requirement(
        html,
        passive_name,
    )

    simple_result = extract_support_requirement_from_html(
        html,
        passive_name,
    )

    # Handle multiple Sin requirements.
    if multi_result is not None:
        requirements = multi_result["requirements"]

        if len(requirements) > 1:
            activation_type = multi_result["activation_type"]

            # Check whether the simple parser found
            # contradictory information.
            if simple_result is not None:
                simple_pair = (
                    simple_result["sin"],
                    simple_result["amount"],
                )

                multi_pairs = {
                    (item["sin"], item["amount"])
                    for item in requirements
                }

                simple_type = simple_result["type"]

                conflict = (
                    simple_pair not in multi_pairs
                    or (
                        activation_type is not None
                        and simple_type is not None
                        and activation_type != simple_type
                    )
                )

                if conflict:
                    return {
                        "passive_name": passive_name,
                        "requirements": requirements,
                        "activation_type": activation_type,
                        "logical_operator": "unknown",
                        "parse_status": "needs_review",
                    }

            return {
                "passive_name": passive_name,
                "requirements": requirements,
                "activation_type": activation_type,
                "logical_operator": "unknown",
                "parse_status": "complex",
            }

    # Handle a single Sin requirement.
    if simple_result is not None:
        return {
            "passive_name": passive_name,
            "requirements": [
                {
                    "sin": simple_result["sin"],
                    "amount": simple_result["amount"],
                }
            ],
            "activation_type": simple_result["type"],
            "logical_operator": "single",
            "parse_status": "simple",
        }

    return None
