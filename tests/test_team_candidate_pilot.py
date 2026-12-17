from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from src.recommender import team_candidate_pilot as pilot
from src.recommender import team_mechanical_analysis as analysis


MENTOR, DIECI = analysis.PILOT_REPLACEMENT
HONG_LU = "dieci-assoc-south-section-4-hong-lu"


@pytest.fixture(scope="module")
def report():
    return pilot.build_pilot()


@pytest.fixture(scope="module")
def catalog():
    return analysis._load_identity_catalog(analysis.ROOT)


def _ids(catalog, slugs):
    return [catalog.resolve(slug)[1]["id_code"] for slug in slugs]


def _legacy_team(catalog, slugs, score):
    return SimpleNamespace(team_score=score, member_details=[
        SimpleNamespace(id_code=identity_id) for identity_id in _ids(catalog, slugs)
    ])


def _generate(**options):
    return pilot.generate_candidate_teams(
        "poise", reference_active_slugs=analysis.PILOT_ACTIVE, support_slugs=analysis.PILOT_SUPPORT,
        **{"ego_selections": analysis.PILOT_EGO, **options},
    )


def test_resource_guard_detects_a_deeper_shortfall_for_the_same_affinity():
    def requirements(lust):
        return {"equipped_ego_requirements": {"option": {"cost": {"lust": lust}, "affinity_coverage": {"lust": "present"}}}}

    stock = {"Lust": 1}
    baseline = pilot._affinity_gaps(requirements(2), stock)
    candidate = pilot._affinity_gaps(requirements(3), stock)
    assert pilot._worse_gaps(candidate, baseline) == {("lust", "single_ego_stock_shortfall")}
    assert not pilot._worse_gaps(baseline, candidate)
    assert not pilot._affinity_gaps(requirements(3), {})


def test_supplied_context_keeps_known_projections_separate_from_potential_links():
    baseline = {"event_projections": {"use": {"status": "projected"}},
                "ego_budget": {"sin_status": "insufficient", "deficits": {"lust": 1}}}
    candidate = {"event_projections": {"use": {"status": "unknown"}},
                 "ego_budget": {"sin_status": "insufficient", "deficits": {"lust": 2}}}
    assert pilot._context_losses(baseline, candidate) == (["use"], True)
    assert pilot._context_losses(baseline, baseline) == ([], False)


def test_legacy_search_builds_valid_fixed_7_plus_5_with_local_provenance(report, catalog):
    assert report["generation"]["method"] == "legacy_baseline"
    counts = report["counts"]
    assert counts["admissible"] == len(report["candidates"]) > 0
    assert counts["rejected"] == len(report["rejected"]) > 0
    assert counts["generated"] == counts["admissible"] + counts["rejected"] + counts["duplicate_rosters"]
    assert report["configuration"]["support_and_ego_mode"] == "fixed_control_configuration"
    fixed = set(report["configuration"]["fixed_identity_ids"])
    assert fixed == set(_ids(catalog, analysis.PILOT_ACTIVE[1:]))
    assert all(row["reason"] == "active_sinners_overlap_fixed_support" for row in report["rejected"])
    assert all(row["conflicting_support"] for row in report["rejected"])
    assert [row["active_slugs"] for row in report["candidates"]] == sorted(row["active_slugs"] for row in report["candidates"])
    for candidate in report["candidates"]:
        mechanics = candidate["analysis"]
        active, support = (mechanics["roster"][role] for role in ("active", "support"))
        assert len(active) == 7 and len(support) == 5
        assert len({analysis.sinner_name_key(row["sinner"]) for row in [*active, *support]}) == 12
        assert tuple(row["source_slug"] for row in support) == analysis.PILOT_SUPPORT
        assert fixed.issubset(row["id_code"] for row in active)
        assert [row["id_code"] for row in active] == _ids(catalog, candidate["active_slugs"])
        assert {row["source_url"] for row in active}
        assert mechanics["structure"]["roster_status"] == mechanics["structure"]["ego_equipment_status"] == "valid"
        assert [row["ego_id"] for row in mechanics["ego"]["equipment"]["assignments"]] == [
            ego["source_slug"] for ego in analysis.PILOT_EGO
        ]


def test_dieci_replays_pilot_662_with_unknown_battle_context(report):
    before = json.loads((analysis.ROOT / pilot.REPORT_DIRECTORY / "pilot_662.json").read_bytes())
    dieci = next(row["analysis"] for row in report["candidates"] if row["active_slugs"][0] == DIECI)
    assert dieci["roster"] == before["roster"]["after"]
    for feature, values in before["poise"]["features"].items():
        assert dieci["poise"]["features"][feature] == values["after"]
    assert dieci["evidence"]["identities"][DIECI] == before["evidence"]["identities"][DIECI]
    assert dieci["sin"]["current_shared_stock"] is None
    for row in dieci["ego"]["resource_coverage"]:
        assert row["report"]["resource_payment"]["status"] == "unknown"
        assert row["report"]["actual_use"]["status"] == "unknown"
    pair = next(row for row in report["comparisons"] if row["first"][0] == MENTOR and row["second"][0] == DIECI)
    assert pair["status"] == "compared" and pair["changed_slots"] == [0]
    for unit in ("poise_potency", "poise_count"):
        [change] = pair["criteria"][unit]["potential_unknown_transitions"]
        assert (change["first"], change["second"]) == ("potential", "unknown")
    assert pair["pareto"]["strict_dominance"] is None
    assert {row["conclusion"] for row in report["comparisons"]} == {"no_justified_preference"}


def test_duplicate_sinners_and_dropped_fixed_picks_are_rejected(monkeypatch, catalog):
    active = analysis.PILOT_ACTIVE
    duplicate = (*active[:-1], DIECI)
    missing = (DIECI, *active[1:])
    fixed = _ids(catalog, [MENTOR])
    monkeypatch.setattr(pilot, "optimize_build", lambda *args, **kwargs: [
        _legacy_team(catalog, duplicate, 0), _legacy_team(catalog, missing, 0),
    ])
    result = _generate(fixed_identity_ids=fixed)
    assert result["counts"]["admissible"] == 0
    rejected = {row["reason"]: row for row in result["rejected"]}
    assert "7 different Sinners" in rejected["invalid_active_roster"]["detail"]
    assert rejected["fixed_identities_missing"]["missing"] == fixed


@pytest.mark.parametrize(("ego_selections", "violation"), [
    ([{"sinner": "Ishmael", "source_slug": "representation-emitter-faust"}], "owner_mismatch"),
    ([{"sinner": "Faust", "source_slug": "representation-emitter-faust", "slot": "WAW"}], "grade_slot_mismatch"),
])
def test_invalid_real_ego_owner_or_slot_is_rejected(monkeypatch, catalog, ego_selections, violation):
    monkeypatch.setattr(pilot, "optimize_build", lambda *args, **kwargs: [_legacy_team(catalog, analysis.PILOT_ACTIVE, 0)])
    result = _generate(ego_selections=ego_selections)
    assert not result["candidates"] and not result["comparisons"]
    [rejected] = result["rejected"]
    assert rejected["reason"] == "ego_equipment_invalid"
    assert violation in rejected["equipment"]["assignments"][0]["violations"]


def test_unknown_ego_slot_is_reported_as_unknown(monkeypatch, catalog):
    monkeypatch.setattr(pilot, "optimize_build", lambda *args, **kwargs: [_legacy_team(catalog, analysis.PILOT_ACTIVE, 0)])
    result = _generate(ego_selections=[{"sinner": "Faust", "source_slug": "representation-emitter-faust", "slot": "?"}])
    assert not result["candidates"]
    [rejected] = result["rejected"]
    assert rejected["reason"] == "ego_equipment_unknown"
    assert rejected["equipment"]["assignments"][0]["unknown"] == ["slot_unknown"]


def test_multiple_changed_slots_are_not_sent_to_single_slot_comparator(monkeypatch, catalog):
    active = analysis.PILOT_ACTIVE
    substitute = (DIECI, *active[1:4], HONG_LU, *active[5:])
    first = _legacy_team(catalog, active, -999)
    second = _legacy_team(catalog, substitute, 999)
    monkeypatch.setattr(pilot, "optimize_build", lambda *args, **kwargs: [second, first])

    def invalid_comparison(*args, **kwargs):
        pytest.fail("Multiple changed slots must bypass the comparator")

    monkeypatch.setattr(pilot, "compare_team_alternatives", invalid_comparison)
    result = _generate()
    assert [row["active_slugs"] for row in result["candidates"]] == [active, substitute]
    [pair] = result["comparisons"]
    assert pair["changed_slots"] == [0, 4]
    assert pair["status"] == "not_comparable" and pair["conclusion"] == "no_justified_preference"
    assert "team_score" not in json.dumps(result) and "team_rank" not in json.dumps(result)


def test_existing_analyzer_called_once_per_admissible_roster(monkeypatch, catalog):
    active = analysis.PILOT_ACTIVE
    candidate = _legacy_team(catalog, active, 0)
    monkeypatch.setattr(pilot, "optimize_build", lambda *args, **kwargs: [candidate, candidate])
    analyzed = []

    def analyze(*args, **kwargs):
        result = analysis.analyze_team(*args, **kwargs)
        analyzed.append(result)
        return result

    monkeypatch.setattr(pilot, "analyze_team", analyze)
    result = _generate()
    assert result["counts"]["duplicate_rosters"] == 1
    assert len(analyzed) == 1 and result["candidates"][0]["analysis"] is analyzed[0]


def test_full_report_is_byte_identical_with_reversed_catalog_input(monkeypatch, report):
    loader = pilot.load_identity_dataset
    csv_rows = analysis._csv_rows
    monkeypatch.setattr(pilot, "load_identity_dataset", lambda path: loader(path).iloc[::-1])

    def reverse_catalog(path):
        rows = csv_rows(path)
        return rows[::-1] if path.name in {analysis.IDENTITY_MAPPING.name, analysis.IDENTITY_SEED.name} else rows

    monkeypatch.setattr(analysis, "_csv_rows", reverse_catalog)

    def encode(value):
        return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

    assert encode(report) == encode(pilot.build_pilot())
