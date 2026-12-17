
import math
from typing import Any


def select_support_team(
    candidates: list[dict[str, Any]],
    active_sinners: list[str],
    all_sinners: list[str],
) -> dict[str, Any]:
    """
    Select one Support Identity for each bench Sinner.

    This is a prototype based on resource compatibility.
    It does not evaluate Support Passive effects.
    """

    active = set(active_sinners)
    all_available = set(all_sinners)

    if len(active_sinners) not in {6, 7} or len(active) != len(active_sinners):
        raise ValueError(
            "Exactly 6 or 7 unique active Sinners required"
        )

    if len(all_sinners) != 12 or len(all_available) != 12:
        raise ValueError(
            "Exactly 12 unique Sinners required"
        )

    if not active.issubset(all_available):
        raise ValueError(
            "Active Sinners not found in catalog"
        )

    bench_sinners = all_available - active

    expected_bench_count = len(all_available) - len(active)

    if len(bench_sinners) != expected_bench_count:
        raise ValueError(
            "Unexpected bench Sinner count"
        )

    grouped = {
        sinner: []
        for sinner in bench_sinners
    }

    seen_ids = set()
    excluded_unknown = 0

    for candidate in candidates:
        identity_id = str(
            candidate.get("id_code", "")
        ).strip()

        sinner = str(
            candidate.get("sinner", "")
        ).strip()

        if not identity_id:
            raise ValueError("Candidate missing id_code")

        if identity_id in seen_ids:
            raise ValueError(
                f"Duplicate Identity ID: {identity_id}"
            )

        seen_ids.add(identity_id)

        if sinner not in bench_sinners:
            continue

        if candidate.get("status") != "estimated":
            excluded_unknown += 1
            continue

        score = candidate.get("score")

        if (
            isinstance(score, bool)
            or not isinstance(score, (int, float))
            or not math.isfinite(score)
            or not 0 <= score <= 1
        ):
            raise ValueError(
                f"Invalid compatibility score: {identity_id}"
            )

        grouped[sinner].append(candidate)

    selected = []

    for sinner in sorted(bench_sinners):
        options = grouped[sinner]

        if not options:
            raise ValueError(
                f"No scored support candidates for {sinner}"
            )

        # Highest score first. Name and ID provide
        # deterministic tie-breaking.
        best = sorted(
            options,
            key=lambda item: (
                -item["score"],
                str(item.get("display_name", "")),
                item["id_code"],
            ),
        )[0]

        selected.append({
            "sinner": sinner,
            "id_code": best["id_code"],
            "display_name": best.get(
                "display_name", ""
            ),
            "requirement": best.get(
                "requirement", ""
            ),
            "activation_type": best.get(
                "activation_type", ""
            ),
            "compatibility_score": best["score"],
        })

    assert len(selected) == expected_bench_count
    assert len({
        item["sinner"] for item in selected
    }) == expected_bench_count
    assert len({
        item["id_code"] for item in selected
    }) == expected_bench_count

    total_score = sum(
        item["compatibility_score"]
        for item in selected
    )

    return {
        "selected_supports": selected,
        "support_count": len(selected),
        "total_compatibility_score": round(
            total_score, 4
        ),
        "average_compatibility_score": round(
            total_score / len(selected), 4
        ),
        "excluded_unknown": excluded_unknown,
        "selection_method": (
            "resource_compatibility_prototype"
        ),
    }
