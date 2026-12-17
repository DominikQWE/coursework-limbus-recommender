
import math
from typing import Any


def select_support_team(
    candidates: list[dict[str, Any]],
    active_sinners: list[str],
    all_sinners: list[str],
    effect_assessments: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Select one Support Identity for each bench Sinner.

    This is a prototype based on resource compatibility.
    It does not evaluate Support Passive effects.
    """

    if effect_assessments is not None:
        if not isinstance(effect_assessments, dict):
            raise TypeError(
                "effect_assessments must be a dictionary or None"
            )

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

        selected_item = {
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
        }

        if (
            effect_assessments is not None
            and best["id_code"] in effect_assessments
        ):
            assessment = effect_assessments[best["id_code"]]

            if not isinstance(assessment, dict):
                raise TypeError(
                    "Effect assessment must be a dictionary"
                )

            selected_item["effect_assessment"] = assessment.copy()

        selected.append(selected_item)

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


def select_mechanical_supports(options_by_sinner, fallback_by_sinner):
    """Keep Pareto alternatives and pick one deterministic representative per Sinner."""
    selected, alternatives = {}, {}
    for sinner, fallback in fallback_by_sinner.items():
        options = options_by_sinner.get(sinner, {})
        observed = {slug: row for slug, row in options.items() if any(row["criteria"].values())}
        if not observed:
            selected[sinner] = {"source_slug": fallback, "reason": "missing_comparable_evidence"}
            alternatives[sinner] = []
            continue

        def dominates(left, right):
            first, second = (observed[slug]["criteria"] for slug in (left, right))
            # The criteria contain positive observations. A missing category is
            # incomparable because its coverage is not independently complete.
            if first.keys() != second.keys():
                return False
            return all(first[key] >= second[key] for key in first) and any(first[key] > second[key] for key in first)

        frontier = [slug for slug in observed if not any(dominates(other, slug) for other in observed if other != slug)]
        # This tie-break selects a display representative; the frontier contains
        # the alternatives with a distinct or incomparable body of evidence.
        chosen = min(frontier, key=lambda slug: (not observed[slug]["verified_links"],
                                                  not observed[slug]["support_links"], slug))
        alternatives[sinner] = sorted(frontier)
        selected[sinner] = {"source_slug": chosen, "reason": "evidence_frontier_representative"}
    return {"selected": selected, "alternatives": alternatives}
