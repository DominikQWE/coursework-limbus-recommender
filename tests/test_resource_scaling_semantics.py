import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.recommendation_evidence import component_effects, ego_effects, team_evidence
from src.mechanics.scaling_effect_candidates import status_unit_evidence
from src.recommender import team_mechanical_analysis as analysis


def scale(row):
    return next(condition for condition in row.conditions if "step" in condition)


def named_units():
    dictionary = staging.read_json(staging.ROOT / staging.STATUS_RUN)
    return tuple(item["name"] for item in dictionary["records"]), status_unit_evidence(
        dictionary, staging.STATUS_RUN.as_posix(),
    )


def parse(text, *, resources=True):
    names, units = named_units()
    return [row for row in component_effects(
        "fixture", {"source_url": "https://example.test", "source_snapshot": {"sha256": "a" * 64}},
        [{"effects_text": text}], group="skills", entity_type="identity_skill", text_key="effects_text",
        named_statuses=names, include_scaling=True, resource_units=units if resources else None,
    ) if row.effect_id.startswith("scaling-status-")]


def test_refines_only_own_dimension_and_preserves_distinct_operands_and_id():
    text = "[On Use] Coin Power +1 for every 3 (Bind on target + Tremor on target) (max 2)"
    [prior] = parse(text, resources=False)
    [refined] = parse(text)
    bind, tremor = scale(refined)["operands"]
    assert (bind["unit"], tremor["unit"]) == ("count", None)
    assert bind["measurement"] == "current_stock" and bind["current_stock"] is None
    assert bind["unit_evidence"]["status_tag"] == "Binding"
    assert bind["unit_evidence"]["source_path"] == staging.STATUS_RUN.as_posix()
    assert refined.effect_id == prior.effect_id and refined.source_text == prior.source_text == text
    assert not refined.mechanics_verified and not refined.target_standard_verified


@pytest.mark.parametrize(("verb", "mode", "maximum", "amount"), [
    ("Consume up to 20", "up_to", 20, None),
    ("Spend 9", "fixed", None, 9),
    ("Consume all", "all", None, None),
])
def test_spending_action_stock_gate_and_bonus_cap_are_distinct(verb, mode, maximum, amount):
    [row] = parse(
        f"[Before Attack] If this unit has 10+ Charge Count, {verb} Charge Count; "
        "deal +3% damage for every 2 Charge Count consumed (max 60%)"
    )
    by_type = {item["condition_type"]: item for item in row.conditions}
    spend = by_type["resource_spend"]
    assert by_type["resource_stock_requirement"]["minimum"] == 10
    assert spend["mode"] == mode and spend["max_spend"] == maximum and spend["requested_amount"] == amount
    assert (scale(row)["step"], scale(row)["bonus_per_step"], scale(row)["max_bonus"]) == (2, 3, 60)
    [operand] = scale(row)["operands"]
    assert operand["measurement"] == "actual_spent" and operand["linked_spend"] == "same_clause"
    assert operand["current_stock"] is None and operand["actual_spent"] is None
    assert scale(row)["rounding"] is None and scale(row)["evaluation_timing"] is None
    assert row.trigger == "before_attack" and MechanicEffect(**row.to_dict()) == row


def test_leave_unrelated_and_planned_spends_unlinked_and_owned_sin_separate():
    assert not parse("[On Use] Consume up to 20 Poise Count and deal +3% damage for every Charge Count consumed")
    assert not parse("[On Use] Base Power +1 for every Ammo about to be spent by this Skill")
    [spent] = parse("[On Hit] Deal +4% damage for every 5 Charge Count consumed by this Skill")
    assert scale(spent)["operands"][0]["spend_scope"] == "by this skill"
    assert scale(spent)["operands"][0]["linked_spend"] is None
    assert not any(item["condition_type"] == "resource_spend" for item in spent.conditions)
    [owned] = parse("[On Hit] Deal +1% damage for every 2 Lust E.G.O. resources owned")
    [resonance] = parse("[On Hit] Deal +1% damage for every 2 Lust Resonance")
    assert scale(owned)["operands"][0]["parameter"] == "sin_resource"
    assert scale(owned)["operands"][0]["measurement"] == "current_stock"
    assert scale(resonance)["operands"][0]["parameter"] == "sin_resonance"


def test_real_outis_ego_separates_40_charge_from_damage_cap_and_keeps_provenance():
    slug = "dimension-shredder-outis"
    source = staging.read_json(staging.ROOT / staging.EGO_RUN / "json" / f"{slug}.json")["parsed"]
    names, units = named_units()
    effects = [entry["effect"] for entry in ego_effects(
        {**source, "source_slug": slug}, {}, names, include_scaling=True, resource_units=units,
    ) if staging._uses_spend(entry["effect"].conditions)]
    assert [(row.source_group, scale(row)["bonus_per_step"], scale(row)["max_bonus"]) for row in effects] == [
        ("awakening", 1, 30), ("corrosion", 2, 60),
    ]
    for row in effects:
        action = next(item for item in row.conditions if item["condition_type"] == "resource_spend")
        assert action["max_spend"] == 40
        assert row.source_snapshot_sha256 == source["source_html_sha256"]
    assert {"condition_type": "random_target"} in effects[1].conditions


def test_two_pulsation_bonuses_share_one_spending_instruction_but_keep_separate_caps():
    [power, damage] = parse(
        "[On Use] Consume up to 20 Pulsation Count on self to apply the following effects: "
        "- Coin Power +1 for every 7 Pulsation Count consumed (max 2) "
        "- Deal +2% damage using this Skill for every Pulsation Count consumed"
    )
    assert [scale(row)["max_bonus"] for row in (power, damage)] == [2, None]
    assert all(row.conditions[0]["max_spend"] == 20 for row in (power, damage))
    assert power.effect_id != damage.effect_id and power.source_text == damage.source_text


def test_potential_stock_suppliers_do_not_stand_in_for_spender_or_activation():
    [effect] = parse("[On Use] Consume up to 20 Charge Count and deal +3% damage for every Charge Count consumed (max 60%)")
    owner = {"id_code": "owner", "name": "Owner"}
    ally = {"id_code": "ally", "name": "Ally"}
    sources = [
        (owner, "owner_gain", "[On Use] Gain 4 Charge Count"),
        (ally, "wrong_ownership", "[On Use] Gain 4 Charge Count"),
        (ally, "ally_supply", "[On Use] Apply +2 Charge Count on self and 1 other allied Identity"),
        (ally, "restricted", '[On Use] Apply +2 Charge Count on self and 1 other "Le Noir" allied Identity'),
        (owner, "unrelated_spend", "[On Use] Consume 8 Charge Count"),
    ]
    observations = [
        {"identity": identity, "effect": value, "component_name": label}
        for identity, label, text in sources
        for value in component_effects(label, {}, [{"effects_text": text}], group="skills",
                                       entity_type="identity_skill", text_key="effects_text")
    ]
    result = team_evidence(effect, owner, observations, include_quantified_status=True)
    [dependency] = result["scaling_operands"]
    assert dependency["dependency_status"] == "source_stated_spend"
    assert dependency["stock_supplier_status"] == "potential" and result["activation"] == "unknown"
    assert dependency["spend_action"]["max_spend"] == 20
    assert [(row["component_name"], row["contribution"]) for row in dependency["partners"]] == [
        ("owner_gain", "generates_own_stock"), ("ally_supply", "replenishes_ally_stock"),
    ]
    assert [row["component_name"] for row in dependency["recipient_selection_pending"]] == ["restricted"]


def test_published_builds_and_delta_preserve_previous_source_ids_and_hashes(tmp_path):
    source = staging.ROOT / staging.PREVIOUS_SCALING_RUN / "mechanic_effects.jsonl"
    digest = staging.sha(source.read_bytes())
    rows, audit = staging.build_staging(staging.ROOT, include_resource_semantics=True)
    report = audit["resource_semantics"]
    assert report["refined_operand_count"] + report["remaining_unknown_operands"] == 299
    assert report["refined_operand_count"] > 0 and report["spent_effects"] > 0
    assert len(rows) == report["updated_prior_effects"] + report["new_effects"]
    assert len(rows) == len({row["effect_id"] for row in rows})
    assert len(report["spent_operands_by_resource"]) > 3
    coverage = report["published_spend_builds"]
    assert coverage["builds_checked"] == 89 and coverage["builds_with_candidate_dependencies"] > 1
    assert all(entry["deployment_and_activation"] == "unknown" for entry in coverage["coverage"])
    run, created = staging.publish_staging(tmp_path, rows, audit)
    assert created and staging.publish_staging(tmp_path, rows, audit) == (run, False)
    assert staging.sha(source.read_bytes()) == digest


def test_real_analyzer_reports_spending_only_when_enabled():
    ego = [{"sinner": "Meursault", "source_slug": "electric-screaming-meursault"}]
    args = analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, ego
    baseline = analysis.analyze_team(*args)
    report = analysis.analyze_team(*args, include_catalog_effects=True)
    block = report.pop("catalog_status_evidence")
    assert baseline == report
    [spent] = [entry for entry in block["effects"] if staging._uses_spend(entry["effect"]["conditions"])]
    assert spent["effect"]["source_group"] == "corrosion"
    assert spent["interaction"]["activation"] == "unknown"
