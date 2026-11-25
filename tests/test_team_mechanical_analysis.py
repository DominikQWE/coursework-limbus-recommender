from __future__ import annotations

import csv
import json
from copy import deepcopy
from pathlib import Path

import pytest

from src.recommender import team_mechanical_analysis as analysis


MEURSAULT = "blade-lineage-mentor-meursault"
FAUST = "blade-lineage-salsu-faust"
RYOSHU = "lcb-sinner-ryoshu"
EMITTER = "representation-emitter-faust"
FLAME = "4th-match-flame-rodion"
GREGOR_EGO = "suddenly-one-day-gregor"
DIECI = "dieci-assoc-south-section-4-director-meursault"
CINQ = "cinq-assoc-west-section-3-meursault"
RABBITS = "dead-rabbits-boss-meursault"
LCB_MEURSAULT = "lcb-sinner-meursault"


@pytest.fixture(scope="module")
def report():
    return analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO)


def _analyze_with_meursault_on_support():
    heathcliff = "lcb-sinner-heathcliff"
    active = tuple(heathcliff if slug == MEURSAULT else slug for slug in analysis.PILOT_ACTIVE)
    support = tuple(MEURSAULT if slug == heathcliff else slug for slug in analysis.PILOT_SUPPORT)
    return analysis.analyze_team(active, support, analysis.PILOT_EGO)


def _passive(report, slug):
    return next(row for row in report["support_passives"] if row["source_slug"] == slug)


def test_control_roster_and_loadout_are_structurally_valid(report):
    active, support = (report["roster"][role] for role in ("active", "support"))
    assert [row["source_slug"] for row in active] == list(analysis.PILOT_ACTIVE)
    assert [row["source_slug"] for row in support] == list(analysis.PILOT_SUPPORT)
    assert len({row["sinner"] for row in [*active, *support]}) == 12
    assert report["structure"]["roster_status"] == "valid"
    assert report["structure"]["playability_status_counts"] == {"unverified": 12}
    equipment = report["ego"]["equipment"]
    assert equipment["status"] == "valid"
    assert [(row["active_identity_slug"], row["slot"]) for row in equipment["assignments"]] == [
        (FAUST, "ZAYIN"), ("lcb-sinner-rodion", "HE"), ("lcb-sinner-gregor", "ZAYIN"),
    ]
    assert equipment["player_availability"] == "unknown"


@pytest.mark.parametrize("active,support,reason", [
    (analysis.PILOT_ACTIVE[:-1], analysis.PILOT_SUPPORT, "Exactly 7 active"),
    (analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT[:-1], "Exactly 5 support"),
    (analysis.PILOT_ACTIVE, (*analysis.PILOT_SUPPORT[:-1], "lcb-sinner-meursault"), "distinct Sinners"),
    (analysis.PILOT_ACTIVE, (*analysis.PILOT_SUPPORT[:-1], MEURSAULT), "distinct Sinners"),
])
def test_rejects_wrong_roster_size_and_cross_role_duplicate_sinners(active, support, reason):
    with pytest.raises(ValueError, match=reason):
        analysis.analyze_team(active, support, analysis.PILOT_EGO)


def test_poise_links_preserve_partial_evidence_and_unknown_activation(report):
    poise = report["poise"]
    links = poise["interactions"]
    potential = [link for link in links if link["status"] == "potential"]
    assert {(link["passive_name"], link["recipient_identity"]["slug"]) for link in potential} == {
        (passive, slug) for passive in ("Nightly Stroll", "Bestow") for slug in (MEURSAULT, FAUST)
    }
    assert poise["features"]["potential_poise_potency_interactions"] == 2
    assert poise["features"]["potential_poise_count_interactions"] == 2
    assert poise["features"]["unknown_interactions"] == 31
    assert poise["features"]["verified_potential_interactions"] == 0
    assert all(link["actual_trigger"] == "unknown" for link in links)
    for link in potential:
        assert link["verification_status"] == "candidate"
        assert link["resource_activation"]["status"] == "unknown"
        provenance = link["provenance"]
        effect = provenance["support_effect"]
        snapshot = provenance["support_snapshot"]
        assert effect["source_snapshot_sha256"] == snapshot["sha256"]
        assert effect["source_url"] == snapshot["url"]
        assert effect["source_component_key"].startswith(link["support_identity"]["slug"] + ":passives:")
        assert provenance["matching_skill_effects"]
    assert any(link["recipient_identity"]["slug"] == RYOSHU and link["reason"] == "skill_gain_evidence_incomplete"
               for link in links)


def test_support_requirements_without_evidence_and_active_role_are_explicit(report):
    for identity in report["roster"]["support"]:
        passive = _passive(report, identity["source_slug"])
        assert passive["legacy_observation"]["status"] == "candidate"
        assert passive["verified_requirement"] is None
        assert passive["resource_activation"] == {"status": "unknown", "reason": "support_requirement_unverified"}

    meursault = _passive(report, MEURSAULT)
    assert meursault["resource_activation"] == {"status": "not_applicable", "reason": "owner_in_active_roster"}
    assert meursault["legacy_observation"]["status"] == "conflict"
    assert meursault["legacy_observation"]["amount"] == "3"
    assert meursault["legacy_observation"]["activation_type"] == "res"
    assert meursault["verified_requirement"] == {"sin": "Pride", "amount": 5, "activation_type": "owned"}


def test_meursault_on_support_evaluates_only_five_pride_owned(monkeypatch):
    original = analysis.evaluate_support_activation
    calls = []

    def evaluate(requirements, activation_type, logical_operator, owned_resources):
        calls.append((requirements, activation_type, logical_operator, owned_resources))
        # Exercise the exact requirement delivered to the existing evaluator.
        assert original(requirements, activation_type, logical_operator, {"Pride": 3})["status"] == "inactive"
        return original(requirements, activation_type, logical_operator, owned_resources)

    monkeypatch.setattr(analysis, "evaluate_support_activation", evaluate)
    report = _analyze_with_meursault_on_support()
    meursault = _passive(report, MEURSAULT)
    assert calls == [([{"sin": "Pride", "amount": 5}], "owned", "single", None)]
    assert meursault["source_component_key"] == f"{MEURSAULT}:passives:2"
    assert meursault["evidence_field"] == "passives.2.effects.activation"
    assert meursault["resource_activation"]["status"] == "unknown"
    assert meursault["actual_trigger"] == "unknown"


@pytest.mark.parametrize("wrong_component", [False, True], ids=["missing-proof", "combat-proof"])
def test_meursault_requires_evidence_from_his_support_component(tmp_path, monkeypatch, wrong_component):
    evidence = json.loads((analysis.ROOT / analysis.IDENTITY_EVIDENCE).read_bytes())
    fields = evidence["records"][MEURSAULT]["fields"]
    del fields["passives.2.effects.activation"]
    if wrong_component:
        fields["passives.2.effects.activation"] = fields["passives.1.effects.activation"]
    path = tmp_path / "evidence.json"
    path.write_text(json.dumps(evidence), encoding="utf-8")
    monkeypatch.setattr(analysis, "IDENTITY_EVIDENCE", path)
    meursault = _passive(_analyze_with_meursault_on_support(), MEURSAULT)
    assert meursault["verified_requirement"] is None
    assert meursault["resource_activation"]["status"] == "unknown"
    assert meursault["legacy_observation"]["activation_type"] == "res"


def test_loadout_conflict_is_reported_by_existing_equipment_validator():
    selections = [{"source_slug": slug, "sinner": "Faust"} for slug in ("hollow-faust", "everlasting-faust")]
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections)
    assert report["structure"]["roster_status"] == "valid"
    equipment = report["ego"]["equipment"]
    assert equipment["status"] == "invalid"
    assert equipment["slot_conflicts"] == [{"sinner": "faust", "slot": "WAW", "assignment_indices": [0, 1]}]
    assert all(row["violations"] == ["slot_conflict"] for row in equipment["assignments"])


def test_data_confidence_limits_sin_and_ego_values(report):
    evidence = report["evidence"]["identities"]
    assert {slug for slug, row in evidence.items() if row["status"] == "field_reviewed"} == {MEURSAULT, FAUST, RYOSHU}
    assert all(not row["target_standard_verified"] for row in evidence.values())
    assert all(not row["fields"] for row in evidence.values() if row["status"] == "candidate")
    assert evidence[RYOSHU]["fields"]["skills.1.effects_text"]["status"] == "conflict"
    assert evidence[MEURSAULT]["fields"]["skills.0.sin"]["target_value"] == "Pride"
    assert len(evidence[MEURSAULT]["source_snapshot"]["sha256"]) == 64

    threadspin = report["ego"]["threadspin_evidence"]
    heal = "awakening.effects.heal_lowest_sp_allies.sp_per_target"
    assert threadspin[EMITTER]["verified_iv_fields"] == {heal: 12}
    assert {entry["threadspin"] for entry in threadspin[EMITTER]["fields"][heal]["evidence"]} == {3, 4}
    burn = "corrosion.effects.on_hit.burn_potency"
    assert threadspin[FLAME]["fields"][burn]["status"] == "conflict"
    assert burn not in threadspin[FLAME]["verified_iv_fields"]
    assert threadspin[GREGOR_EGO]["verified_iv_fields"] == {}
    assert all(not row["is_verified"] for row in threadspin.values())

    assert report["sin"]["current_shared_stock"] is None
    verified = report["sin"]["verified_target_affinity_coverage"]
    assert verified["basic_skills_s1_s3"]["sin_affinity_coverage"]["envy"] == "unknown"
    for entry in report["ego"]["resource_coverage"]:
        coverage = entry["report"]
        assert coverage["ego"]["resource_cost_status"] == "candidate"
        assert coverage["required_sin_coverage"] and set(coverage["required_sin_coverage"].values()) == {"present"}
        assert coverage["team"]["source_coverage"]["defense_skills"]["generation_status"] == "unknown"
        assert coverage["team"]["source_coverage"]["other_sources"]["status"] == "unknown"
        assert coverage["resource_payment"]["status"] == coverage["actual_use"]["status"] == "unknown"
        assert coverage["resource_payment"]["current_sin_stock"] is None


def test_report_has_no_score(report, replacement_report):
    pending = [report, replacement_report]
    while pending:
        value = pending.pop()
        if isinstance(value, dict):
            assert all("score" not in key for key in value)
            pending.extend(value.values())
        elif isinstance(value, (list, tuple)):
            pending.extend(value)


@pytest.fixture(scope="module")
def replacement_report():
    return analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, DIECI)


def test_comparison_replaces_only_the_meursault_slot(replacement_report):
    replacement = replacement_report["replacement"]
    assert (replacement["before"]["source_slug"], replacement["after"]["source_slug"]) == (MEURSAULT, DIECI)
    assert replacement["before"]["sinner"] == replacement["after"]["sinner"] == "Meursault"
    roster = replacement_report["roster"]
    assert roster["before"]["support"] == roster["after"]["support"]
    assert roster["before"]["active"][1:] == roster["after"]["active"][1:]
    assert replacement_report["structure"]["before"] == replacement_report["structure"]["after"]
    assert replacement_report["ego"]["equipment_status"] == {"before": "valid", "after": "valid"}
    assert all(not row["equipment_changes"] for row in replacement_report["ego"]["assignments"])


def test_poise_comparison_marks_loss_of_evidence_and_keeps_stable_links(replacement_report):
    poise = replacement_report["poise"]
    links = poise["potential_links"]
    assert {row["recipient_slug"] for row in links["removed"]} == {MEURSAULT}
    assert {row["recipient_slug"] for row in links["retained"]} == {FAUST}
    assert {row["gain_unit"] for row in links["removed"]} == {"poise_potency", "poise_count"}
    assert links["added"] == []
    assert poise["features"]["potential_poise_potency_interactions"] == {"before": 2, "after": 1}
    assert poise["features"]["potential_poise_count_interactions"] == {"before": 2, "after": 1}
    assert poise["features"]["unknown_interactions"] == {"before": 31, "after": 33}
    assert len(poise["uncertainty"]["new"]) == 2 and poise["uncertainty"]["cleared"] == []

    evidence = replacement_report["evidence"]["identities"]
    assert evidence[MEURSAULT]["fields"]["skills.0.effects.on_use.poise_count"]["status"] == "verified_target"
    assert evidence[DIECI]["status"] == "candidate" and evidence[DIECI]["fields"] == {}
    transitions = [row for row in poise["pair_changes"] if row["status_changed"]]
    assert len(transitions) == 2
    for row in transitions:
        old, new = row["before"], row["after"]
        assert row["interpretation"] == "potential_evidence_lost"
        assert old["status"] == "potential" and new["status"] == "unknown"
        assert new["reason"] == "skill_gain_evidence_incomplete"
        assert old["actual_trigger"] == new["actual_trigger"] == "unknown"
        assert old["provenance"]["active_snapshot"] == evidence[MEURSAULT]["source_snapshot"]
        assert new["provenance"]["active_snapshot"] == evidence[DIECI]["source_snapshot"]
        assert row["pair_id"]["passive_component_key"] == old["provenance"]["support_effect"]["source_component_key"]


def test_candidate_and_verified_sin_comparisons_stay_separate(replacement_report):
    sin = replacement_report["sin"]
    candidate, verified = sin["catalog_candidate"], sin["verified_target"]
    assert candidate["basic_affinity_changes"] == {}
    assert candidate["defense_affinity_changes"] == {"envy": {"before": "present", "after": "unknown"}}
    assert verified["basic_affinity_changes"] == {"wrath": {"before": "present", "after": "unknown"}}
    assert set(verified["defense_affinity_changes"]) == {"envy", "pride"}
    assert candidate["other_source_changes"] == verified["other_source_changes"] == {}
    assert candidate["defense_generation_changes"] == verified["defense_generation_changes"] == {}
    assert sin["current_shared_stock"] == {"before": None, "after": None}
    sources = sin["substituted_skill_sources"]
    assert [row["sin"] for row in sources["after"]["skills"]] == ["gluttony", "sloth", "gloom"]
    assert sources["before"]["provenance"]["source_snapshot"]["sha256"] != sources["after"]["provenance"]["source_snapshot"]["sha256"]
    rodion = replacement_report["ego"]["assignments"][1]
    assert set(rodion["resource_changes"]) == {"verified_affinity_for_displayed_cost"}
    assert rodion["resources_after"]["resource_payment"]["status"] == "unknown"


def test_identical_rosters_have_no_changes():
    result = analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, (), MEURSAULT, MEURSAULT)
    assert result["replacement"] is None
    assert result["roster"]["before"] == result["roster"]["after"]
    assert result["poise"]["features"] == {} and result["poise"]["pair_changes"] == []
    assert len(result["poise"]["potential_links"]["retained"]) == 4
    assert result["poise"]["potential_links"]["removed"] == result["poise"]["potential_links"]["added"] == []
    assert result["sin"]["substituted_skill_sources"] is None
    assert result["sin"]["catalog_candidate"]["basic_affinity_changes"] == {}
    assert result["ego"]["assignments"] == []


def test_reverse_comparison_finds_new_potential_links():
    active = (DIECI, *analysis.PILOT_ACTIVE[1:])
    result = analysis.compare_identity_replacement(active, analysis.PILOT_SUPPORT, (), DIECI, MEURSAULT)
    poise = result["poise"]
    assert {row["recipient_slug"] for row in poise["potential_links"]["added"]} == {MEURSAULT}
    assert len(poise["potential_links"]["added"]) == 2
    assert poise["potential_links"]["removed"] == []
    assert len(poise["uncertainty"]["cleared"]) == 2


def test_cross_sinner_substitution_is_rejected():
    with pytest.raises(ValueError, match="7 different Sinners"):
        analysis.compare_identity_replacement(
            analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, "lcb-sinner-faust",
        )


def test_existing_ego_slot_conflict_survives_a_same_sinner_substitution():
    selections = [{"source_slug": slug, "sinner": "Meursault"} for slug in (
        "crushbound-past-meursault", "yearning-mircalla-meursault",
    )]
    result = analysis.compare_identity_replacement(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections, MEURSAULT, DIECI)
    assert result["ego"]["equipment_status"] == {"before": "invalid", "after": "invalid"}
    conflicts = result["ego"]["slot_conflicts"]
    assert conflicts["before"] == conflicts["after"] == [{"sinner": "meursault", "slot": "WAW", "assignment_indices": [0, 1]}]
    for row in result["ego"]["assignments"]:
        assert row["equipment_changes"]["active_identity_slug"] == {"before": MEURSAULT, "after": DIECI}
        assert row["equipment_after"]["violations"] == ["slot_conflict"]


def _find_replacements(**kwargs):
    return analysis.find_identity_replacements(
        analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, MEURSAULT, **kwargs,
    )


def _write_rows(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _restricted_catalog(tmp_path, monkeypatch, *alternatives):
    rows = analysis._csv_rows(analysis.ROOT / analysis.IDENTITY_MAPPING)
    kept = {MEURSAULT, *alternatives}
    rows = [row for row in rows if not row["source_slug"].endswith("-meursault") or row["source_slug"] in kept]
    path = tmp_path / "mapping.csv"
    _write_rows(path, rows)
    monkeypatch.setattr(analysis, "IDENTITY_MAPPING", path)
    return path, rows


def test_search_finds_all_local_meursault_alternatives_with_the_same_diff_as_662(monkeypatch):
    compare = analysis.compare_identity_replacement
    analyze = analysis.analyze_team
    compared, analyzed = [], []

    def traced_compare(active, support, ego, outgoing, incoming, **kwargs):
        compared.append(incoming)
        return compare(active, support, ego, outgoing, incoming, **kwargs)

    def traced_analyze(active, support, ego, **kwargs):
        analyzed.append(tuple(active))
        return analyze(active, support, ego, **kwargs)

    monkeypatch.setattr(analysis, "compare_identity_replacement", traced_compare)
    monkeypatch.setattr(analysis, "analyze_team", traced_analyze)
    report = _find_replacements(fixed_identity_ids=["blade_lineage_salsu_faust"])
    alternatives = report["alternatives"]
    slugs = [row["source_slug"] for row in alternatives]
    assert report["counts"] == {"found": 14, "admissible": 14, "rejected": 0, "unresolved": 0}
    assert slugs == sorted(set(slugs)) == compared and MEURSAULT not in slugs
    assert analyzed == [analysis.PILOT_ACTIVE, *((slug, *analysis.PILOT_ACTIVE[1:]) for slug in slugs)]
    assert report["order"] == "source_slug"
    for row in alternatives:
        comparison = row["comparison"]
        assert row["status"] == "valid"
        assert comparison["roster"]["before"]["active"][1:] == comparison["roster"]["after"]["active"][1:]
        assert comparison["roster"]["before"]["support"] == comparison["roster"]["after"]["support"]
        assert comparison["structure"]["after"]["distinct_sinners"] == 12
        assert comparison["ego"]["equipment_status"] == {"before": "valid", "after": "valid"}
        assert all(not ego["equipment_changes"] for ego in comparison["ego"]["assignments"])
        assert comparison["sin"]["current_shared_stock"] == {"before": None, "after": None}
        assert not {"score", "rank", "ranking"}.intersection(row | row["summary"])

    dieci = next(row for row in alternatives if row["source_slug"] == DIECI)
    saved = analysis.ROOT / "data/interim/team_mechanical_analysis/pilot_662.json"
    assert json.loads(json.dumps(dieci["comparison"])) == json.loads(saved.read_bytes())
    assert dieci["summary"]["verified_affinities_added"] == []
    assert dieci["summary"]["candidate_observations"]["poise_count"] == {"before": 2, "after": 1}
    assert dieci["comparison"]["evidence"]["identities"][DIECI]["status"] == "candidate"


def test_search_returns_empty_for_a_sinner_with_one_available_identity(tmp_path, monkeypatch):
    _restricted_catalog(tmp_path, monkeypatch)
    result = _find_replacements()
    assert result["counts"] == {"found": 0, "admissible": 0, "rejected": 0, "unresolved": 0}
    assert result["alternatives"] == result["rejected"] == []


def test_search_reports_ambiguous_unmapped_and_event_only_candidates(tmp_path, monkeypatch):
    path, mapping = _restricted_catalog(tmp_path, monkeypatch, CINQ, RABBITS, DIECI, LCB_MEURSAULT)
    mapping.append(next(row.copy() for row in mapping if row["source_slug"] == CINQ))
    rabbits = next(row for row in mapping if row["source_slug"] == RABBITS)
    rabbits.update(mapping_status="unmatched_review", local_id_code="")
    _write_rows(path, mapping[::-1])
    audit = analysis._csv_rows(analysis.ROOT / analysis.PLAYABILITY)
    next(row for row in audit if row["id_code"] == "dieci_assoc_south_section_4_director_meursault")["playability_status"] = "event_only"
    audit_path = tmp_path / "playability.csv"
    _write_rows(audit_path, audit)
    monkeypatch.setattr(analysis, "PLAYABILITY", audit_path)
    result = _find_replacements()
    assert [row["source_slug"] for row in result["alternatives"]] == [LCB_MEURSAULT]
    assert result["rejected"] == [
        {"source_slug": CINQ, "reason": "ambiguous_source_slug"},
        {"source_slug": RABBITS, "reason": "unresolved_mapping"},
        {"source_slug": DIECI, "reason": "event_only"},
    ]


def test_search_rejects_an_unknown_sinner_in_the_selected_slot(tmp_path, monkeypatch):
    seed = analysis._csv_rows(analysis.ROOT / analysis.IDENTITY_SEED)
    next(row for row in seed if row["id_code"] == "blade_lineage_mentor_meursault")["sinner"] = "Unknown"
    path = tmp_path / "seed.csv"
    _write_rows(path, seed)
    monkeypatch.setattr(analysis, "IDENTITY_SEED", path)
    with pytest.raises(ValueError, match="unknown_sinner.*blade-lineage-mentor-meursault"):
        _find_replacements()


def test_search_keeps_a_unique_candidate_without_local_mechanics(tmp_path, monkeypatch):
    _restricted_catalog(tmp_path, monkeypatch, DIECI)
    read_bytes = Path.read_bytes

    def without_dieci(self):
        if self.name == DIECI + ".json":
            raise FileNotFoundError(self)
        return read_bytes(self)

    monkeypatch.setattr(Path, "read_bytes", without_dieci)
    [dieci] = _find_replacements()["alternatives"]
    assert dieci["status"] == "valid"
    evidence = dieci["comparison"]["evidence"]["identities"][DIECI]
    assert evidence["source_issue"] == "local_identity_snapshot_missing"
    assert evidence["source_snapshot"] is None and evidence["fields"] == {}
    assert len(dieci["comparison"]["poise"]["uncertainty"]["new"]) == 2


def test_search_does_not_replace_the_fixed_identity():
    with pytest.raises(ValueError, match="Replacement slot is fixed"):
        _find_replacements(fixed_identity_ids=["blade_lineage_mentor_meursault"])


def test_search_requires_valid_baseline_ego_assignments():
    selections = [{"source_slug": slug, "sinner": "Faust"} for slug in ("hollow-faust", "everlasting-faust")]
    with pytest.raises(ValueError, match="Baseline E.G.O.*slot_conflict"):
        analysis.find_identity_replacements(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selections, MEURSAULT)


@pytest.fixture(scope="module")
def criteria_pilot():
    return analysis._criteria_pilot()


def test_criteria_control_preserves_662_transitions_and_provenance(criteria_pilot, replacement_report):
    result = criteria_pilot["controls"]["mentor_vs_dieci"]
    criteria = result["criteria"]
    assert criteria["structure"]["status"] == "equal"
    for unit in ("poise_potency", "poise_count"):
        row = criteria[unit]
        assert row["status"] == "insufficient_evidence"
        assert [len(links) for links in row["observations"].values()] == [2, 1]
        assert {link["verification_status"] for link in row["observations"]["first"]} == {"candidate"}
        [change] = row["potential_unknown_transitions"]
        prior = next(previous for previous in replacement_report["poise"]["pair_changes"]
                     if previous["pair_id"] == change["pair_id"])
        assert (change["first"], change["second"]) == (prior["before"]["status"], prior["after"]["status"])
        link = next(link for link in row["observations"]["first"] if link["recipient_slug"] == MEURSAULT)
        assert link["active_snapshot"] == prior["before"]["provenance"]["active_snapshot"]
        assert link["support_effect_id"] and link["skill_effect_ids"]
    sin = criteria["required_sin_s1_s3"]
    assert sin["status"] == "insufficient_evidence"
    assert sin["candidate_required_coverage_relation"] == "equal"
    assert sin["verified_team_coverage_changes"] == {"wrath": {"before": "present", "after": "unknown"}}
    review = criteria["identity_target_evidence"]
    assert not review["observations"]["first"]["target_standard_verified"]
    assert review["observations"]["first"]["field_statuses"]["skills.0.effects.on_use.poise_count"] == "verified_target"
    assert review["observations"]["second"]["status"] == "candidate"
    assert review["registry"]["first"] == analysis.IDENTITY_EVIDENCE.as_posix()
    assert result["conclusion"] == "no_justified_preference"
    assert result["pareto"]["strict_dominance"] is None


def test_equal_candidate_coverage_with_different_description_gaps(criteria_pilot):
    criteria = criteria_pilot["controls"]["same_coverage_different_evidence"]["criteria"]
    sin = criteria["required_sin_s1_s3"]
    assert sin["candidate_required_coverage_relation"] == "equal"
    assert sin["candidate_team_coverage_changes"] == {}
    links = criteria["unknown_interactions"]["observations"]
    first_reasons = {link["reason"] for link in links["first"] if link["recipient_slug"] == DIECI}
    second_reasons = {link["reason"] for link in links["second"] if link["recipient_slug"] == RABBITS}
    assert "skill_gain_evidence_incomplete" in first_reasons
    assert "skill_gain_coverage_unverified" in second_reasons
    assert criteria["unknown_interactions"]["status"] == "insufficient_evidence"


def test_different_candidate_slot_affinities_can_keep_team_coverage(criteria_pilot):
    criteria = criteria_pilot["controls"]["different_candidate_affinities"]["criteria"]
    sin = criteria["required_sin_s1_s3"]
    first, second = (tuple(skill["sin"] for skill in side["candidate_slot_skills"])
                     for side in sin["observations"].values())
    assert first == ("pride", "gluttony", "gloom")
    assert second == ("envy", "gloom", "lust")
    assert sin["candidate_team_coverage_changes"] == {}
    assert sin["status"] == "insufficient_evidence"


def test_known_ego_conflict_excludes_one_side_without_rank(criteria_pilot):
    result = criteria_pilot["controls"]["ego_slot_conflict"]
    structure = result["criteria"]["structure"]
    assert structure["status"] == "first_advantage"
    assert structure["observations"]["second"]["equipment"]["slot_conflicts"] == [
        {"sinner": "faust", "slot": "WAW", "assignment_indices": [3, 4]},
    ]
    assert result["criteria"]["required_sin_s1_s3"]["reason"] == "different_ego_assignments"
    assert result["conclusion"] == "structural_exclusion"
    assert result["pareto"]["strict_dominance"] is None


def test_identical_observations_keep_evidence_limits(criteria_pilot):
    result = criteria_pilot["controls"]["identical"]
    assert result["criteria"]["structure"]["status"] == "equal"
    assert result["criteria"]["poise_count"]["status"] == "equal"
    assert result["criteria"]["required_sin_s1_s3"]["status"] == "insufficient_evidence"
    assert result["pareto"]["strict_dominance"] is None


def test_synthetic_crossed_poise_observations_do_not_establish_preference(report):
    # Synthetic logic control. Retain different subsets of the same existing links.
    first, second = deepcopy(report), deepcopy(report)
    for side, unit in ((first, "poise_potency"), (second, "poise_count")):
        side["poise"]["interactions"] = [row for row in side["poise"]["interactions"]
                                        if row["status"] != "potential" or row["rule"]["required_gain_unit"] == unit]
    result = analysis.compare_team_alternatives(first, second, deployment_index=0)
    for unit, counts in (("poise_potency", [2, 0]), ("poise_count", [0, 2])):
        criterion = result["criteria"][unit]
        assert [len(rows) for rows in criterion["observations"].values()] == counts
        assert criterion["status"] == "insufficient_evidence"
    assert result["conclusion"] == "no_justified_preference"


def test_unresolved_equipment_and_unstated_resource_needs(report):
    selection = [{"source_slug": EMITTER, "sinner": "Faust", "slot": "?"}]
    unknown = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, selection)
    result = analysis.compare_team_alternatives(unknown, report, deployment_index=0)
    assert result["criteria"]["structure"]["status"] == "insufficient_evidence"
    no_ego = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, [])
    result = analysis.compare_team_alternatives(no_ego, no_ego, deployment_index=0)
    assert result["criteria"]["structure"]["status"] == "equal"
    assert result["criteria"]["required_sin_s1_s3"]["reason"] == "required_sin_unspecified"
    assert result["conclusion"] == "no_justified_preference"


def test_criteria_rejects_comparison_across_different_rosters(report):
    with pytest.raises(ValueError, match="same remaining roster"):
        analysis.compare_team_alternatives(report, _analyze_with_meursault_on_support(), deployment_index=0)


def test_criteria_pilot_is_reproducible_without_ranking(criteria_pilot):
    assert len(criteria_pilot["alternatives"]) == 14
    assert criteria_pilot["pair_conclusions"] == {"no_justified_preference": 105}
    assert json.dumps(criteria_pilot, ensure_ascii=False) == json.dumps(analysis._criteria_pilot(), ensure_ascii=False)
