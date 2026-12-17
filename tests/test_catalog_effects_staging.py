import json

import pytest

from scripts import build_catalog_effects_staging as staging
from src.mechanics.catalog_semantic_reviews import apply_reviews
from src.mechanics.catalog_components import attach_component_rules, complete_source_fragments, load_component_staging, passive_activation
from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.recommendation_evidence import component_effects, ego_effects
from src.mechanics.resource_rules import evaluate_status_condition, project_dependent_operation, project_recipient_selection, source_ally_selection
from src.mechanics.scaling_effect_candidates import status_unit_evidence
from src.mechanics.skill_execution import project_skill_discard, project_skill_form
from src.mechanics.status_dictionary import load_status_dictionary
from src.recommender.catalog_team_comparison import compare_team_mechanics
from src.recommender import team_mechanical_analysis as analysis


def read_identity(slug):
    return staging.read_json(staging.ROOT / staging.IDENTITY_RUN / f"{slug}.json")


def added(rows):
    return [row for row in rows if row.effect_id.startswith("quantified-status-")]


def published_roster(example):
    data = staging.read_json(staging.ROOT / staging.BUILD_RUN)
    members = [row for row in data["build_members"] if row["build_id"] == f"limbusdeck:{example}"
               and row["source_role"] != "Alternative Identities"]
    active = [row["provenance"]["identity_source"]["source_slug"] for row in members]
    included = {row["sinner_id"] for row in members}
    support = [f"lcb-sinner-{name.replace(' ', '-')}" for name in sorted(analysis.SINNER_KEYS) if name.replace(" ", "_") not in included]
    return active, support, included


def _kt4(example, ego, context=None, *, replacement=None):
    active, support, _ = published_roster(example)
    if replacement:
        old, new = replacement
        active[active.index(old)] = new
    return analysis.analyze_team(active, support, ego, battle_context=context, include_team_mechanics=True,
        component_run=analysis.INTERIM / "mechanic_effects_staging/run_catalog_8398cd776ce195a1")["team_mechanics"]


def test_published_charge_projects_stock_in_event_order_and_ego_competition():
    bonus = "scaling-status-4e79a24cf3a93bf5bed7"
    gain = "fixed-effect-e63dd20a5f8a654f9940"
    owner = "lce_ego_dimension_shredder_yi_sang"
    loadout = [{"sinner": "Yi Sang", "source_slug": "dimension-shredder-yi-sang"},
               {"sinner": "Gregor", "source_slug": "lantern-gregor"}]
    context = {
        "resource_stocks": [{"resource_id": "status:Charge", "unit": "count", "owner_id": owner, "amount": 8}],
        "effect_events": [
            {"change_id": "gain", "effect_id": gain, "event": "on_hit", "coin_index": 1, "activations_in_period": 0},
            {"change_id": "spend", "effect_id": bonus, "event": "on_use"},
            {"change_id": "later", "effect_id": bonus, "event": "on_use"},
        ],
        "sin_stock": {"Gluttony": 4, "Sloth": 3},
        "ego_modes": {"dimension-shredder-yi-sang": "awakening", "lantern-gregor": "awakening"},
    }
    team = _kt4("charge-rupture-7-season", loadout, context)
    assert team["structure"]["distinct_sinners"] == 12 and team["structure"]["ego_equipment_status"] == "valid"
    events = team["event_projections"]
    assert (events["gain"]["stock"]["before"], events["gain"]["stock"]["after"]) == (8, 14)
    assert events["spend"]["stock"]["actual_spent"] == 14 and events["spend"]["stock"]["after"] == 0
    assert events["spend"]["values"] == {"coin_power": 2}
    assert events["later"]["status"] == "ineligible" and "stock" not in events["later"]
    assert team["resource_stocks"][0]["amount"] == 0
    assert team["effects"][bonus]["activation"] == "unknown"
    assert team["effects"][bonus]["source"]["source_snapshot_sha256"] and team["effects"][bonus]["partners"]
    skill = team["skills"]["lce-ego-dimension-shredder-yi-sang:skills:2"]
    assert skill["nominal_all_heads"] == skill["base_power"] + skill["coin_power"] * skill["coin_count"]
    assert skill["source_url"] and skill["target_standard_verified"]
    budget = team["ego_budget"]
    assert budget["sin_status"] == "insufficient" and budget["deficits"] == {"gluttony": 3, "sloth": 1}
    assert budget["competing_affinities"] == ["gluttony", "sloth"]
    assert all(row["actual_use"] == "unknown" for row in budget["requests"].values())

    no_stock = _kt4("charge-rupture-7-season", loadout, {"effect_events": context["effect_events"]})
    assert all(row["status"] == "unknown" for row in no_stock["event_projections"].values())
    gain_event, *following = context["effect_events"]
    uncertain = {**context, "effect_events": [{**gain_event, "activations_in_period": None}, *following]}
    uncertain_events = _kt4("charge-rupture-7-season", loadout, uncertain)["event_projections"]
    assert all(row["status"] == "unknown" for row in uncertain_events.values())
    with pytest.raises(ValueError, match="same battle context"):
        compare_team_mechanics(team, no_stock)
    with pytest.raises(ValueError, match="same schema and component run"):
        compare_team_mechanics(team, {**team, "component_manifest_sha256": "0" * 64})
    replacement = _kt4("charge-rupture-7-season", loadout, context,
                       replacement=("lce-ego-dimension-shredder-yi-sang", "lcb-sinner-yi-sang"))
    comparison = compare_team_mechanics(team, replacement)
    assert bonus in comparison["effects"]["lost"]
    assert comparison["event_projections"]["changed"]["spend"]["after"]["reason"] == "effect_not_in_roster"
    assert not any(comparison["ego_budget"].values())


@pytest.fixture(scope="module")
def compound_team():
    inputs = analysis.MechanicalSearchInputs()
    catalog = analysis._load_identity_catalog(analysis.ROOT)
    comparison = json.loads((analysis.ROOT / "defense_artifacts/tables/kt5_comparison_2026-12-14.json").read_bytes())
    runs = {run["published_control"] or run["profile"]: run["comparison"] for run in comparison["runs"]}

    def evaluate(profile, stocks, events):
        run = runs[profile]
        team = next(row for row in run["comparisons"] if row["index"] == run["mechanical_index"])
        return analysis.analyze_team(
            team["active"], team["support"], team["ego"], _catalog=catalog, _search_inputs=inputs,
            component_run=inputs.component_run, include_team_mechanics=True,
            battle_context={"resource_stocks": stocks, "effect_events": events},
        )["team_mechanics"]

    return evaluate


REPUDIATION = ("catalog-semantic-c4b9cb1de014387e3cb3", "catalog-semantic-bde2ebbe811b25d17d35")
GREGOR_COMPOUND = ("catalog-semantic-304edb4aeb7161d3afd6", "catalog-semantic-7a091da882956ec45af1",
                   "catalog-semantic-7de302a27c2c90e5d0d4", "catalog-semantic-9b5a26b9eff778e81d5a")
REINDEER_HONG_LU = "r_corp_4th_pack_reindeer_hong_lu"
ROSESPANNER_GREGOR = "rosespanner_workshop_fixer_gregor"


def _charge_stock(owner, amount):
    return [] if amount is None else [{"resource_id": "status:Charge", "unit": "count", "owner_id": owner, "amount": amount}]


def _compound_events(names, effects, **scope):
    return [{"change_id": name, "effect_id": effect, **scope} for name, effect in zip(names, effects, strict=True)]


@pytest.mark.parametrize(("initial", "spent", "remaining"), [(0, 0, 0), (4, 4, 0), (8, 8, 0),
    (10, 10, 0), (14, 10, 4), (20, 10, 10)])
def test_repudiation_scales_final_power_from_the_actual_second_coin_debit(compound_team, initial, spent, remaining):
    events = _compound_events(("debit", "bonus"), REPUDIATION, event="coin_start", coin_index=2, execution_id="cast")
    model = compound_team("charge", _charge_stock(REINDEER_HONG_LU, initial), events)
    debit, bonus = (model["event_projections"][event["change_id"]] for event in events)
    stock = debit["stock"]
    assert (stock["before"], stock["requested_amount"], stock["actual_spent"], stock["after"]) == (initial, 10, spent, remaining)
    assert stock["receipt"]["owner_id"] == REINDEER_HONG_LU
    assert stock["receipt"]["execution_id"] == "cast" and stock["receipt"]["coin_index"] == 2
    assert bonus["status"] == "projected" and bonus["values"] == {"final_power": spent} and "stock" not in bonus
    assert model["resource_stocks"][0]["initial_amount"] == initial
    assert model["resource_stocks"][0]["amount"] == remaining
    assert model["effects"][REPUDIATION[1]]["activation"] == "unknown"
    assert not model["effects"][REPUDIATION[1]]["mechanics_verified"]


def test_linked_debit_rejects_unrelated_replayed_or_out_of_order_events(compound_team):
    debit, bonus = _compound_events(("debit", "bonus"), REPUDIATION, event="coin_start", coin_index=2, execution_id="cast")
    events = [
        {**bonus, "change_id": "early", "execution_id": "future"},
        {**debit, "change_id": "wrong_phase", "event": "before_attack"},
        {**debit, "change_id": "wrong_coin", "coin_index": 1},
        {**debit, "change_id": "wrong_owner", "owner_id": "w_corp_l2_cleanup_agent_faust"},
        debit,
        {**debit, "change_id": "repeat_debit"},
        {**bonus, "change_id": "other_execution", "execution_id": "other"},
        {**bonus, "change_id": "other_resolution", "resolution_id": "reuse"},
        bonus,
        {**bonus, "change_id": "repeat_bonus"},
        {**debit, "change_id": "new_debit", "execution_id": "new"},
        {**bonus, "change_id": "new_bonus", "execution_id": "new"},
        {**debit, "change_id": "ambiguous_repeat", "resolution_id": "reuse"},
    ]
    model = compound_team("charge", _charge_stock(REINDEER_HONG_LU, 14), events)
    projected = model["event_projections"]
    assert all(projected[key]["status"] == "unknown" for key in ("early", "other_execution", "other_resolution"))
    assert all(projected[key]["status"] == "ineligible" for key in ("wrong_phase", "wrong_coin", "wrong_owner"))
    assert all(projected[key]["reason"] == "duplicate_action" for key in ("repeat_debit", "repeat_bonus"))
    assert projected["ambiguous_repeat"]["reason"] == "ambiguous_action_resolution"
    assert projected["bonus"]["values"] == {"final_power": 10}
    assert projected["new_bonus"]["values"] == {"final_power": 4}
    assert model["resource_stocks"][0]["handled_change_ids"] == ["debit", "new_debit"]
    assert model["resource_stocks"][0]["amount"] is None
    with pytest.raises(ValueError, match="distinct change IDs"):
        compound_team("charge", _charge_stock(REINDEER_HONG_LU, 14), [debit, debit])


def test_linked_debit_requires_known_stock_and_execution_identity(compound_team):
    debit, bonus = _compound_events(("debit", "bonus"), REPUDIATION, event="coin_start", coin_index=2, execution_id="cast")
    for stocks, events, reason in [
        ([], [debit, bonus], "stock_unavailable"),
        (_charge_stock("w_corp_l2_cleanup_agent_faust", 8), [debit, bonus], "stock_unavailable"),
        (_charge_stock(REINDEER_HONG_LU, 8), [{**debit, "execution_id": None}, {**bonus, "execution_id": None}],
         "linked_action_scope_unresolved"),
    ]:
        result = compound_team("charge", stocks, events)["event_projections"]
        assert result["debit"]["status"] == "unknown" and result["debit"]["reason"] == reason
        assert result["bonus"]["status"] == "unknown"
    single = compound_team("charge", _charge_stock(REINDEER_HONG_LU, 8), [{**debit, "execution_id": None}])
    assert single["event_projections"]["debit"]["reason"] == "linked_action_scope_unresolved"


@pytest.mark.parametrize(("initial", "spent", "remaining"), [(0, 0, 0), (2, 2, 0), (4, 4, 0), (8, 4, 4), (None, None, None)])
def test_gregor_bursts_and_converts_actual_charge_debit_into_rupture_count(compound_team, initial, spent, remaining):
    facts = {"statuses_by_recipient": {"target": {"status:Vibration": {"potency": 12, "count": 3}}}}
    events = _compound_events(("burst", "decay", "charge", "rupture"), GREGOR_COMPOUND,
                              event="on_hit", coin_index=1, target_id="enemy-a", execution_id="skill", facts=facts)
    result = compound_team("rupture", _charge_stock(ROSESPANNER_GREGOR, initial), events)["event_projections"]
    assert result["burst"]["values"] == {"stagger_threshold_raise": 12}
    assert result["decay"]["values"] == {"count": -2}
    assert result["decay"]["status_change"] == {"mechanic_id": "status:Vibration", "unit": "count",
                                               "before": 3, "requested_delta": -2, "after": 1}
    if spent is None:
        assert result["charge"]["status"] == result["rupture"]["status"] == "unknown"
    else:
        stock = result["charge"]["stock"]
        assert (stock["requested_amount"], stock["actual_spent"], stock["after"]) == (4, spent, remaining)
        if spent:
            assert result["rupture"]["status"] == "projected"
            assert result["rupture"]["recipient_id"] == "enemy-a" and result["rupture"]["values"] == {"count": spent}
        else:
            assert result["rupture"]["status"] == "ineligible" and "values" not in result["rupture"]


def test_gregor_checks_hit_target_and_previous_burst(compound_team):
    facts = {"statuses_by_recipient": {"target": {"status:Vibration": {"potency": 12, "count": 1}}}}
    burst, decay, debit, apply = _compound_events(("burst", "decay", "debit", "apply"), GREGOR_COMPOUND,
        event="on_hit", coin_index=1, target_id="enemy-a", execution_id="skill", facts=facts)
    events = [{**decay, "change_id": "before_burst", "execution_id": "out-of-order"},
              {**burst, "change_id": "unknown_burst", "execution_id": "early", "facts": {}},
              {**decay, "change_id": "after_unknown_burst", "execution_id": "early"},
              {**debit, "change_id": "no_hit", "event": "on_use"},
              {**apply, "change_id": "no_debit", "execution_id": "no-hit"},
              burst, decay, debit, {**apply, "change_id": "other_target", "target_id": "enemy-b"}, apply]
    result = compound_team("rupture", _charge_stock(ROSESPANNER_GREGOR, 4), events)["event_projections"]
    assert result["no_hit"]["status"] == "ineligible"
    assert all(result[case]["status"] == "unknown" for case in
               ("before_burst", "unknown_burst", "after_unknown_burst", "no_debit", "other_target"))
    assert result["decay"]["values"] == {"count": -1}
    assert result["apply"]["values"] == {"count": 4}


@pytest.mark.parametrize(("initial", "percent"), [(4, 20), (14, 50)])
def test_meursault_uses_the_debit_from_its_tremor_burst_and_caps_the_bonus(compound_team, initial, percent):
    effects = ("catalog-semantic-14f87d952630f956f051", "catalog-semantic-ffbda09b3c60aa29dd9d")
    events = _compound_events(("debit", "bonus"), effects, event="tremor_burst", coin_index=4,
                              execution_id="burst-skill", target_id="enemy-a")
    result = compound_team("alteration-shop-rodion-charge-tremor",
                           _charge_stock("rosespanner_workshop_fixer_meursault", initial), events)["event_projections"]
    assert result["debit"]["stock"]["actual_spent"] == initial and result["debit"]["stock"]["after"] == 0
    assert result["bonus"]["values"] == {"percent_stagger_threshold_increase": percent}


def test_repudiation_keeps_before_attack_debit_distinct_from_the_second_coin(compound_team):
    before = {"change_id": "barrier_funding", "effect_id": "catalog-semantic-717633b47d337fb8751f",
              "event": "before_attack", "execution_id": "cast"}
    coin = _compound_events(("coin_debit", "coin_bonus"), REPUDIATION, event="coin_start", coin_index=2,
                            execution_id="cast")
    model = compound_team("charge", _charge_stock(REINDEER_HONG_LU, 14), [before, *coin])
    projected = model["event_projections"]
    assert projected["barrier_funding"]["stock"]["actual_spent"] == 10
    assert projected["coin_debit"]["stock"]["actual_spent"] == 4
    assert projected["coin_bonus"]["values"] == {"final_power": 4}


@pytest.mark.parametrize(("build", "slug", "mechanic", "proven", "unit", "amount"), [
    ("alteration-shop-rodion-charge-tremor", "effervescent-corrosion-rodion", "status:Vibration",
     "scaling-status-c2c0d6c5fdd18ba9ee1e", "potency", 12),
    ("classic-sinking-no-key", "rime-shank-rodion", "status:Sinking",
     "scaling-status-7b47761df9a4349256e8", "count", 6),
])
def test_published_status_chains_require_same_target_and_known_axis(build, slug, mechanic, proven, unit, amount):
    def event(name, *, effect=proven, trigger="on_use", stock=None, coin=None):
        return {"change_id": name, "effect_id": effect, "event": trigger, "target_id": "test-target", "coin_index": coin,
                "facts": {"statuses_by_recipient": {"target": {mechanic: stock}}} if stock is not None else {}}

    wrong_axis = "potency" if unit == "count" else "count"
    commands = [event("enough", stock={unit: amount}), event("missing"), event("wrong_event", trigger="on_hit", stock={unit: amount}),
                event("wrong_axis", stock={wrong_axis: amount}), event("inexact", stock={unit: amount - 1}),
                event("zero", stock={unit: 0})]
    if mechanic == "status:Vibration":
        threshold = "catalog-direct-936d368a3d1047ad9917"
        commands += [event("threshold", effect=threshold, trigger="coin_power_resolution", stock={"count": 5}),
                     event("below", effect=threshold, trigger="coin_power_resolution", stock={"count": 4})]
        status_event, state = "tremor_burst_from_skill", {"potency": 12}
    else:
        commands += [event("ego_application", effect="catalog-direct-5494921822cd3735a82e", trigger="on_hit", coin=1)]
        status_event, state = "hit_by_attack", {"potency": 9, "count": 6, "has_sp": True}
    checks = [{"mechanic_id": mechanic, "event": status_event, "state": state, "recipient_id": "test-target"}]
    if mechanic == "status:Vibration":
        checks.append({"mechanic_id": "status:TimeSuspend", "event": "combat_end", "recipient_id": "test-target",
                       "state": {"count": 1, "stack": 2, "stored_damage": 101}})
    team = _kt4(build, [{"sinner": "Rodion", "source_slug": slug}], {
        "effect_events": commands,
        "status_checks": checks,
    })
    effects = team["effects"][proven]
    assert effects["requires_same_target"] and effects["scaling_operands"][0]["operand"]["unit"] == unit
    assert effects["partners"] and all(row["source_url"] for row in effects["partners"])
    events = team["event_projections"]
    assert events["enough"]["values"] == {"coin_power": 2} and events["zero"]["values"] == {"coin_power": 0}
    assert all(events[key]["status"] == "unknown" for key in ("missing", "wrong_axis", "inexact"))
    assert events["wrong_event"]["status"] == "ineligible"
    if mechanic == "status:Vibration":
        assert events["threshold"]["values"] == {"coin_power": 1} and events["below"]["status"] == "ineligible"
        roundtrip = json.loads(json.dumps(team))
        [damage, _] = roundtrip["status_checks"][1]["projections"][0]["result"]["operations"]
        assert damage["amount"] == {"numerator": 1313, "denominator": 10}
    else:
        assert events["ego_application"]["values"] == {"count": 8}
    [projected] = [row for row in team["status_checks"][0]["projections"] if row["result"]["status"] == "applicable"]
    assert projected["result"]["amount"] == (12 if mechanic == "status:Vibration" else 9)
    assert projected["source"] and projected["source_text"]


@pytest.mark.parametrize(("build", "mechanic", "event"), [
    ("liu-assoc-burn-7", "status:Combustion", "turn_end"),
    ("kurokumo-lust-bleed", "status:Laceration", "attack_coin_toss"),
])
def test_team_mechanics_reuses_status_lifecycle_for_other_archtypes(build, mechanic, event):
    team = _kt4(build, [], {"status_checks": [
        {"mechanic_id": mechanic, "event": event, "state": {"potency": 5, "count": 3}, "recipient_id": "test-target"},
    ]})
    assert any(row["mechanic_id"] == mechanic for row in team["effects"].values())
    [projected] = team["status_checks"][0]["projections"]
    assert projected["result"]["amount"] == 5 and projected["result"]["remaining_count"] == 2


@pytest.fixture(scope="module")
def semantic_component_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("semantic_components")
    effects, audit, catalog = staging.build_component_completion(staging.ROOT, semantic=True)
    run, created = staging.publish_staging(root, effects, audit, catalog)
    assert created
    rebuilt = staging.build_component_completion(staging.ROOT, semantic=True)
    assert staging.publish_staging(root, *rebuilt) == (run, False)
    return run, audit, catalog


def test_semantic_run_preserves_catalog_provenance_and_reports_coverage(semantic_component_run):
    run, audit, catalog = semantic_component_run
    before = load_component_staging(staging.ROOT / staging.SEMANTIC_COMPONENT_RUN)
    latest = load_component_staging(run)
    original_effects = {row["effect_id"]: row for row in before["effects"]}
    effects = {row["effect_id"]: row for row in latest["effects"]}
    assert len(effects) == len(latest["effects"]) and original_effects.keys() < effects.keys()
    assert all(effects[key] == row for key, row in original_effects.items() if row["mechanics_verified"])
    for old, new in zip(before["catalog"]["components"], catalog["components"], strict=True):
        for key in ("source_component_key", "source_text", "source_snapshot_sha256", "numbers", "coins", "passive"):
            assert old.get(key) == new.get(key)
        assert not old["sufficiently_structured"] or new["sufficiently_structured"]
        for old_part, new_part in zip(old["fragments"], new["fragments"], strict=True):
            assert (old_part["fragment_id"], old_part["source_text"]) == (new_part["fragment_id"], new_part["source_text"])
            assert set(old_part.get("effect_ids", ())) <= set(new_part.get("effect_ids", ()))
            if review := new_part.get("semantic_review"):
                if review["remaining"]:
                    assert not new["sufficiently_structured"]
                if review.get("template_fragment_id"):
                    assert all(effects[key]["semantic_review_status"] == "exact_source_reuse" for key in new_part["effect_ids"])
    semantic = audit["component_completion"]["semantic_reviews"]
    assert semantic["new_addressed_effects"] >= 100 and semantic["new_automatic_effects"] > 0
    assert semantic["context_bindings"] > 0 and semantic["refined_effects"] > 0
    assert audit["component_completion"]["critical_groups"]["status_resource_interactions"]["blocked"] < 422
    new_rows = [effect for effect in effects.values() if effect["semantic_review_status"] == "source_interpreted"]
    assert all(effect["source_url"] and effect["source_snapshot_sha256"] and not effect["mechanics_verified"] for effect in new_rows)
    card_by_slug = {entity["source_slug"]: entity for entity in catalog["entities"]}
    for slug in ("kurokumo-clan-wakashu-ryoshu", "molar-boatworks-fixer-ishmael", "cavernous-wailing-sinclair", "branch-of-knowledge-sinclair"):
        assert card_by_slug[slug]["sufficiently_structured"]


def test_semantic_source_validation_fails_on_changed_text():
    baseline = load_component_staging(staging.ROOT / staging.SEMANTIC_COMPONENT_RUN)
    key = "lcb-sinner-ishmael:passives:0"
    component = next(part for part in baseline["catalog"]["components"] if part["source_component_key"] == key)
    with pytest.raises(ValueError, match="Semantic source changed"):
        apply_reviews(component, [], {f"{key}#2": {"source_text": "edited", "snapshot_sha256": "0" * 64}}, None)


def test_published_charge_keeps_one_scoped_spend_bonus(semantic_component_run):
    run, _, catalog = semantic_component_run
    active, support, _ = published_roster("charge-rupture-7-season")
    key = "lce-ego-dimension-shredder-yi-sang:skills:2"
    canonical = "scaling-status-4e79a24cf3a93bf5bed7"
    duplicate = "catalog-direct-dc7cb08f0240f17b72a5"
    part = next(row for row in catalog["components"] if row["source_component_key"] == key)
    assert part["fragments"][1]["context_for_effect_ids"] == [canonical]
    rows = {row["effect_id"]: row for row in load_component_staging(run)["effects"]}
    assert any(rule.get("canonical_effect_id") == canonical for rule in rows[duplicate]["conditions"])
    gate = next(rule for rule in rows[canonical]["conditions"] if rule["condition_type"] == "source_condition_tree")
    assert gate["fragment_ids"] == [f"{key}#1", f"{key}#2"]

    for count, condition in ((None, "unknown"), (6, "not_met"), (7, "met"), (14, "met"), (15, "not_met")):
        battle = {} if count is None else {"source_condition_facts": {key: {
            "statuses_by_recipient": {"self": {"status:Charge": {"count": count}}},
        }}}
        report = analysis.analyze_team(active, support, [{"sinner": "Yi Sang", "source_slug": "dimension-shredder-yi-sang"}],
                                       component_run=run, battle_context=battle)
        assert report["structure"]["ego_equipment_status"] == "valid"
        [row] = [row for row in report["catalog_status_evidence"]["effects"] if row["effect"]["effect_id"] in {canonical, duplicate}]
        assert row["effect"]["effect_id"] == canonical and row["source_condition_status"] == condition
        assert row["interaction"]["activation"] == ("ineligible" if condition == "not_met" else "unknown")
        [spend] = [rule for rule in row["effect"]["conditions"] if rule["condition_type"] == "resource_spend"]
        assert spend["mode"] == "all" and spend["actual_spent"] is None


def test_discard_projects_rank_groups_without_guessing_ties_or_crossing_owners():
    def entry(name, rank, *, category="base_attack", owner="hong", selectable=True, slot=None, component=None):
        return {"entry_id": name, "rank": rank, "category": category, "owner_id": owner, "selectable": selectable,
                "slot_id": slot or name, "component_key": component or name}

    facts = {"event": "on_use", "owner_id": "hong", "source_entry_id": "source",
             "source_slot_id": "one", "source_component_key": "base", "dashboard_complete": True,
             "dashboard": [entry("source", 1, slot="one", component="base"), entry("a", 2, slot="one"),
                           entry("b", 2), entry("c", 3), entry("guard", 1, category="defense"),
                           entry("ego", 4, category="ego"), entry("other", 1, owner="yi"), entry("locked", 1, selectable=False)]}
    rule = {"trigger": "on_use", "scope": "all_owner_slots", "limit": 2, "rank_order": "desc"}
    result = project_skill_discard(rule, facts)
    assert result == {"state": "conditional", "groups": [
        {"rank": 3, "count": 1, "candidate_entry_ids": ["c"], "certain_entry_ids": ["c"]},
        {"rank": 2, "count": 1, "candidate_entry_ids": ["a", "b"], "certain_entry_ids": []}]}
    result = project_skill_discard({**rule, "rank_order": "asc"}, facts)
    assert result["groups"][0]["certain_entry_ids"] == ["a", "b"]
    other = {"trigger": "on_use", "scope": "other_in_source_slot", "limit": 1, "different_component": True}
    assert project_skill_discard(other, facts)["groups"][0]["certain_entry_ids"] == ["a"]
    assert project_skill_discard(rule, {**facts, "dashboard_complete": False})["state"] == "unknown"
    assert project_skill_discard({**rule, "repeat_limit": 1}, {**facts, "repeats_in_scope": 1})["state"] == "ineligible"


def test_catalog_discard_projection_in_7_plus_5_and_tableau_source_scope(semantic_component_run):
    run, audit, catalog = semantic_component_run
    assert audit["component_completion"]["semantic_delta"]["comparison_run"].endswith("run_catalog_7cd7aae6be8da3e9")
    slug = "dieci-assoc-south-section-4-hong-lu"
    key = f"{slug}:skills:1"
    active = [slug if identity == "lcb-sinner-hong-lu" else identity for identity in analysis.PILOT_ACTIVE]
    egos = [*analysis.PILOT_EGO, {"sinner": "Hong Lu", "source_slug": "repudiation-hong-lu"}]
    base = analysis.analyze_team(active, analysis.PILOT_SUPPORT, egos, component_run=run)
    assert base["structure"]["roster_status"] == base["structure"]["ego_equipment_status"] == "valid"
    [paid_bonus] = [row for row in base["catalog_status_evidence"]["effects"]
                    if row["effect"]["source_component_key"] == "repudiation-hong-lu:corrosion:0"
                    and row["effect"]["trigger"] == "coin_start" and row["effect"]["effect_type"] == "modify_power"]
    [operand] = paid_bonus["interaction"]["scaling_operands"]
    assert operand["spend_action"]["requested_amount"] == 10
    assert operand["spend_action"]["actual_spent"] is None
    [before] = [item for item in base["catalog_components"]["execution_effects"]
                if item["effect"]["source_component_key"] == key]
    assert before["activation"] == "unknown" and before["discard_projections"] == [{"state": "unknown", "groups": []}]
    owner = before["identity_id"]
    choices = [{"entry_id": str(rank), "slot_id": str(rank), "owner_id": owner, "component_key": f"{slug}:skills:{rank - 1}",
                "category": "base_attack", "rank": rank, "selectable": True} for rank in (1, 2, 3)]
    report = analysis.analyze_team(active, analysis.PILOT_SUPPORT, egos, component_run=run,
        battle_context={"source_condition_facts": {key: {"event": "on_use", "source_entry_id": "2",
                                                        "dashboard": choices, "dashboard_complete": True}}})
    [after] = [item for item in report["catalog_components"]["execution_effects"]
               if item["effect"]["source_component_key"] == key]
    assert [group["certain_entry_ids"] for group in after["discard_projections"][0]["groups"]] == [["1"], ["3"]]
    data = load_component_staging(run)
    ring = "the-house-of-spiders-the-ring-nursefather-hong-lu:passives:1"
    [loss] = [row for row in data["effects"] if row["source_component_key"] == ring and row["other_value"] == -1]
    condition = next(item["condition_tree"] for item in loss["conditions"] if item["condition_type"] == "source_condition_tree")
    assert evaluate_status_condition(condition, {}) is None
    assert evaluate_status_condition(condition, {"source_actor_is_allied_identity": True, "source_actor_factions": ["The Ring"]}) is True
    assert evaluate_status_condition(condition, {"source_actor_is_allied_identity": True, "source_actor_factions": ["The Middle"]}) is False
    cap = next(item for item in loss["conditions"] if item["condition_type"] == "activation_limit")
    assert (loss["recipient"], loss["trigger"], cap["count"], cap["period"], cap["scope"]) == (
        "self", "ally_skill_use", 1, "turn", "per_actor_identity")


def test_semantic_team_uses_recipient_branches_and_keeps_shield_separate(semantic_component_run):
    run, _, _ = semantic_component_run
    active = ["wuthering-heights-butler-faust" if slug == "blade-lineage-salsu-faust"
              else "lcb-sinner-sinclair" if slug == "lcb-sinner-gregor" else slug for slug in analysis.PILOT_ACTIVE]
    support = ["lcb-sinner-gregor" if slug == "lcb-sinner-sinclair" else slug for slug in analysis.PILOT_SUPPORT]
    egos = [entry for entry in analysis.PILOT_EGO if entry["sinner"] != "Gregor"]
    egos.append({"sinner": "Sinclair", "source_slug": "cavernous-wailing-sinclair"})
    base = analysis.analyze_team(active, support, egos, component_run=run)
    assert base["structure"]["active_count"] == 7 and base["structure"]["support_count"] == 5
    assert base["structure"]["ego_equipment_status"] == "valid"
    parts = {row["source_component_key"]: row for row in base["catalog_components"]["components"]}
    key = "cavernous-wailing-sinclair:awakening:0"
    caster = parts[key]["identity_id"]
    others = list(dict.fromkeys(parts[row]["identity_id"] for row in parts if row.split(":")[0] in active and parts[row]["identity_id"] != caster))
    [first, second, third, *rest] = others
    bubble = "status:ShieldManagerCryingToad"
    facts = {"recipient_facts": {caster: {"status_ids": []}, first: {"hp": 1, "status_ids": [bubble]},
                                 second: {"hp": 2, "status_ids": []}, third: {"hp": 3},
                                 **{owner: {"hp": 50 + index, "status_ids": []} for index, owner in enumerate(rest)}},
             "source_condition_facts": {key: {"highest_resonance": 5, "highest_gloom_absolute_resonance": 4},
                 "wuthering-heights-butler-faust:passives:0": {
                     "statuses_by_recipient": {"target": {"status:EchoOfMansion": True}}}}}
    report = analysis.analyze_team(active, support, egos, component_run=run, battle_context=facts)
    results = report["catalog_status_evidence"]["effects"]
    def named(name):
        return [row for row in results if row["effect"]["source_component_key"] == key and row["effect"]["mechanic"] == name]

    [shield] = named("Shield")
    assert set(shield["interaction"]["recipient_projection"][0]["selected_ids"]) == {caster, first, second, third, *rest[:1]}
    blubber = named("Blubberbubble")
    assert len(blubber) == 4
    enabled = {row["effect"]["effect_type"]: row for row in blubber if row["branch_condition_status"] == "met"}
    assert enabled["apply"]["effect"]["count_delta"] == 3 and enabled["resource_change"]["effect"]["other_value"] == 3
    assert set(enabled["apply"]["interaction"]["recipient_projection"][0]["selected_ids"]) == {caster, second}
    assert enabled["resource_change"]["interaction"]["recipient_projection"][0]["selected_ids"] == [first]
    assert third in enabled["resource_change"]["interaction"]["recipient_projection"][0]["candidate_ids"]
    passive = [row for row in results if row["effect"]["source_component_key"] == "wuthering-heights-butler-faust:passives:0"]
    assert {row["effect"]["potency_delta"]: row["branch_condition_status"] for row in passive} == {1: "not_met", 3: "met"}


def test_semantic_form_displacement_requires_scoped_receipts_and_prior_stage(semantic_component_run):
    run, _, catalog = semantic_component_run
    key = "the-house-of-spiders-the-ring-nursefather-hong-lu"
    [relation] = [row for row in catalog["skill_relations"] if row["source_component_key"] == f"{key}:passives:1"]
    current = f"{key}:skills:0"
    relation = {**relation, "source_component_key": current}
    effect_id = relation["evidence_effect_id"]
    scheduled = {"scheduled": True, "scheduled_at": "turn_end", "slot_id": "slot", "owner_id": "hong",
                 "current_component_key": current}
    history = {"owner_id": "hong", "prior_slot_id": "old", "encounter_id": "battle", "used": False,
               "reason": "replaced_by_different_skill",
               "displaced_component_key": relation["target_component_key"], "displacing_component_key": f"{key}:alternative_skills:1"}
    facts = {"event": "turn_start", "identity_id": "hong", "slot_id": "slot", "encounter_id": "battle",
             "repeats_in_scope": {effect_id: 1}, "schedule_receipts": {effect_id: scheduled}}
    assert project_skill_form([relation], current, facts)["state"] == "unknown"
    for invalid in ({**history, "used": True}, {**history, "owner_id": "other"},
                    {**history, "encounter_id": "past_battle"}, {**history, "reason": "ordinary_slot_loss"}):
        result = project_skill_form([relation], current, {**facts, "displacement_receipts": {effect_id: invalid}})
        assert result["selected_component_key"] == current
    result = project_skill_form([relation], current, {**facts, "displacement_receipts": {effect_id: history}})
    assert result["selected_component_key"] == relation["target_component_key"]
    rows = load_component_staging(run)["effects"]
    proof = next(row for row in rows if row["effect_id"] == "catalog-direct-41b8196ed38e9629f2e9")
    rule = next(item for item in proof["conditions"] if item.get("amount_stage") == "after_optional_resonance_boost")
    prior_id, = rule["source_effect_ids"]
    prior_facts = {"encounter_type": "focused", "encounter_participant_limit": 7,
                   "source_action_owner_id": "don", "source_action_execution_id": "skill",
                   "source_action_resolution_id": "combat_start"}
    receipt = {"owner_id": "don", "execution_id": "skill", "resolution_id": "combat_start",
               "executed": True, "amount": 4, "unit": "level"}
    for stage, expected in (("base_only", None), ("after_optional_resonance_boost", 8)):
        result = project_dependent_operation(rule, {
            **prior_facts, "source_action_outcomes": {prior_id: {**receipt, "amount_stage": stage}},
        })
        assert result["projected_value"] == expected


def test_semantic_team_surfaces_actor_application_dependencies_without_battle_facts(semantic_component_run):
    run, _, _ = semantic_component_run
    replacements = {"the-pequod-captain-ishmael": "lcb-sinner-sinclair",
                    "blade-lineage-mentor-meursault": "rosespanner-workshop-fixer-meursault",
                    "blade-lineage-salsu-faust": "w-corp-l2-cleanup-agent-faust",
                    "lcb-sinner-rodion": "rosespanner-workshop-rep-rodion"}
    active = [replacements.get(slug, slug) for slug in analysis.PILOT_ACTIVE]
    support = ["molar-boatworks-fixer-ishmael" if slug == "lcb-sinner-sinclair" else slug for slug in analysis.PILOT_SUPPORT]
    egos = [{"sinner": "Faust", "source_slug": "telepole-faust"},
            {"sinner": "Rodion", "source_slug": "effervescent-corrosion-rodion"},
            {"sinner": "Gregor", "source_slug": "legerdemain-gregor"},
            {"sinner": "Sinclair", "source_slug": "branch-of-knowledge-sinclair"}]
    report = analysis.analyze_team(active, support, egos, component_run=run)
    assert (report["structure"]["active_count"], report["structure"]["support_count"]) == (7, 5)
    assert report["structure"]["ego_equipment_status"] == "valid"
    effects = report["catalog_status_evidence"]["effects"]
    [driver] = [row for row in effects if row["effect"]["source_component_key"] == "molar-boatworks-fixer-ishmael:passives:1"]
    [needs] = driver["interaction"]["source_application_dependencies"]
    assert driver["passive_activation"] == "unknown" and driver["effect"]["count_delta"] == 1
    assert needs["mechanic_id"] == "status:Vibration" and needs["activation"] == "unknown"
    assert any(partner["source_component_key"].startswith("rosespanner-workshop-rep-rodion:")
               and partner["unit"] == "count" for partner in needs["partners"])
    assert not any(partner["source_component_key"].startswith("rosespanner-workshop-fixer-meursault:")
                   for partner in needs["partners"])
    assert any(row["effect"]["source_component_key"] == "legerdemain-gregor:passive:0"
               and row["effect"]["semantic_review_status"] == "source_interpreted" for row in effects)


@pytest.mark.parametrize(("slug", "group", "expected"), [
    ("dawn-office-fixer-faust", "skills", {("Burn", 1)}),
    ("lccb-assistant-manager-ryoshu", "skills", {("Tremor", 2), ("Rupture", 2)}),
    ("wild-hunt-heathcliff", "defense_skills", {("Sinking", 1)}),
    ("lobotomy-ego-hornet-alteration-meursault", "skills", {("Bleed", 2)}),
])
def test_real_identity_chains_add_explicit_count_with_stable_source(slug, group, expected):
    snapshot = read_identity(slug)
    arguments = {"group": group, "entity_type": "identity_skill" if group == "skills" else "identity_defense_skill",
                 "text_key": "effects_text" if group == "skills" else "text"}
    old = component_effects(slug, snapshot, snapshot[group], **arguments)
    result = component_effects(slug, snapshot, snapshot[group], include_quantified_status=True, **arguments)
    assert result[:len(old)] == old
    new = added(result)
    assert {(row.mechanic, row.count_delta) for row in new} == expected
    assert all(row.source_snapshot_sha256 == snapshot["source_snapshot"]["sha256"] for row in new)
    assert all(row.source_url == snapshot["source_url"] and not row.target_standard_verified for row in new)
    assert [row.effect_id for row in result] == [
        row.effect_id for row in component_effects(slug, snapshot, snapshot[group],
                                                   include_quantified_status=True, **arguments)
    ]


def test_real_passives_keep_roles_resonance_owned_and_unknown_activation():
    fixtures = [
        ("w-corp-l3-cleanup-agent-ryoshu", "combat", "owned", "on_kill", 3),
        ("multicrack-office-rep-faust", "support", "owned", "on_ally_kill", 1),
        ("dawn-office-fixer-sinclair", "support", "res", "deployed_ally_heads_hit", 4),
    ]
    for slug, role, requirement, trigger, cap in fixtures:
        snapshot = read_identity(slug)
        [row] = added(component_effects(
            slug, snapshot, snapshot["passives"], group="passives", entity_type="identity_passive",
            text_key="text", include_quantified_status=True,
        ))
        clauses = {condition["condition_type"]: condition for condition in row.conditions}
        assert clauses["identity_passive_active"]["passive_role"] == role
        assert clauses["sin_requirement"]["activation_type"] == requirement
        assert clauses["sin_requirement"]["status"] == "candidate"
        assert clauses["activation_limit"] == {"condition_type": "activation_limit", "count": cap, "period": "turn"}
        assert row.trigger == trigger and row.conditions_status == "parsed_candidate" and not row.mechanics_verified


def test_explicit_threshold_keeps_both_statuses_and_ambiguous_scope_is_skipped():
    snapshot = {"source_url": "https://example.test", "source_snapshot": {"sha256": "a" * 64}}
    texts = [
        "[On Hit] If target has 4+ Charge Count, inflict 2 Burn and +3 Tremor Count",
        "[On Hit] Inflict 2 Burn and +3 Tremor Count instead",
        "[On Hit] Inflict 2 Burn and +3 Tremor Count (once per turn)",
        "[On Use] Gain 4 Charge",
        "",
    ]
    [effect] = added(component_effects(
        "example", snapshot, [{"effects_text": text} for text in texts],
        group="skills", entity_type="identity_skill", text_key="effects_text", include_quantified_status=True,
    ))
    assert effect.count_delta == 3 and effect.potency_delta is None
    assert effect.conditions == [{"condition_type": "target_status_at_least", "mechanic": "Charge",
                                  "amount": 4, "unit": "count"}]
    assert effect.source_text == texts[0]
    assert MechanicEffect(**effect.to_dict()) == effect


def test_real_ego_expansion_preserves_corrosion_uncertainty_and_no_false_verification():
    slug = "cavernous-wailing-hong-lu"
    stored = staging.read_json(staging.ROOT / staging.EGO_RUN / "json" / f"{slug}.json")
    parsed = {**stored["parsed"], "source_slug": slug}
    expanded = added([entry["effect"] for entry in ego_effects(parsed, {}, include_quantified_status=True)])
    assert {(row.source_group, row.count_delta) for row in expanded} == {("awakening", 3), ("corrosion", 6)}
    corrosion = next(row for row in expanded if row.source_group == "corrosion")
    assert {"condition_type": "random_target"} in corrosion.conditions
    assert corrosion.source_snapshot_sha256 == parsed["source_html_sha256"]
    assert all(not row.target_standard_verified and not row.mechanics_verified for row in expanded)


def test_team_analysis_is_opt_in_and_can_explain_support_to_active_charge():
    replacements = {"blade-lineage-salsu-faust": "blade-lineage-salsu-don-quixote",
                    "lcb-sinner-ryoshu": "w-corp-l3-cleanup-agent-ryoshu"}
    active = tuple(replacements.get(item, item) for item in analysis.PILOT_ACTIVE)
    support = tuple("w-corp-l2-cleanup-agent-faust" if item == "blade-lineage-salsu-don-quixote" else item
                    for item in analysis.PILOT_SUPPORT)
    egos = [{"sinner": "Meursault", "source_slug": "crushbound-past-meursault"}]
    baseline = analysis.analyze_team(active, support, egos)
    extended = analysis.analyze_team(active, support, egos, include_catalog_effects=True)
    block = extended.pop("catalog_status_evidence")
    assert baseline == extended
    assert block["activation"] == "unknown"
    [grant] = [row for row in block["effects"] if row["effect"]["recipient"] == "ally"
               and row["effect"]["source_component_key"].startswith("w-corp-l2-cleanup-agent-faust:passives:")]
    assert grant["effect"]["count_delta"] == 1 and grant["effect"]["trigger"] is None
    assert grant["interaction"]["status"] == "candidate"
    assert any(partner["source_component_key"].startswith("w-corp-l3-cleanup-agent-ryoshu:")
               for partner in grant["interaction"]["partners"])
    assert any(row["effect"]["source_group"] == "corrosion" for row in block["effects"])


def test_real_catalog_audit_links_published_builds_without_mutating_inputs(tmp_path):
    root = staging.ROOT
    protected = (staging.POISE_RUN, staging.BUILD_RUN, staging.IDENTITY_SEED)
    initial = {path: staging.sha((root / path).read_bytes()) for path in protected}
    rows, audit = staging.build_staging(root)
    assert len(rows) == len({row["effect_id"] for row in rows}) == audit["new_effects"]
    assert set(audit["new_effects_by_status"]) == {"Bleed", "Burn", "Charge", "Rupture", "Sinking", "Tremor"}
    assert audit["new_effects_with_independent_verification"] == 0
    assert audit["existing_poise_run"]["total"] == sum(1 for _ in (root / staging.POISE_RUN).read_bytes().splitlines())
    assert audit["published_builds"]["builds_checked"] == len(staging.read_json(root / staging.BUILD_RUN)["builds"])
    assert audit["published_builds"]["builds_with_candidate_dependencies"] > 0
    run, created = staging.publish_staging(tmp_path, rows, audit)
    assert created and staging.publish_staging(tmp_path, rows, audit) == (run, False)
    assert {path: staging.sha((root / path).read_bytes()) for path in protected} == initial


@pytest.fixture(scope="module")
def component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_staging(staging.ROOT)
    run, created = staging.publish_staging(tmp_path_factory.mktemp("component_run"), effects, audit, catalog)
    assert created and staging.publish_staging(run.parents[3], effects, audit, catalog) == (run, False)
    return run, audit, catalog


def test_full_catalog_preserves_missing_parts_and_recovers_visible_skill_rows(component_run):
    run, audit, catalog = component_run
    components = {row["source_component_key"]: row for row in catalog["components"]}
    restored = components["lcb-sinner-faust:skills:0"]
    assert restored["extraction_method"] == "limbusdeck_visible_effect_panel"
    assert restored["source_text"].endswith("[On Hit] Inflict 1 Paralyze")
    [coin] = [frag for frag in restored["fragments"] if "Paralyze" in frag["source_text"]]
    assert coin["coin_index"] == 1 and coin["effect_ids"]
    guard = components["lcb-sinner-yi-sang:defense_skills:0"]
    assert (guard["numbers"]["base_power"], guard["numbers"]["coin_power"], guard["numbers"]["coin_count"]) == (7, 3, 1)
    assert guard["numbers"]["coin_kinds"] is None
    hidden = components["hollow-faust:alternative_skills:0"]
    assert hidden["source_text"] is None and hidden["conditional_skill"]["condition"]["replacement_name"] == "Boucher un trou"
    assert components["hollow-faust:corrosion:0"]["numbers"]["coin_kinds"] == ["unbreakable"] * 3
    mixed = components["4th-match-flame-rodion:awakening:0"]
    assert mixed["tier_exception"]["status"] == "mixed_or_conflicting" and not mixed["target_standard_verified"]
    assert not any(key.startswith("representation-emitter-faust:corrosion:") for key in components)
    assert audit["coverage"]["identity"]["available"] == len([row for row in catalog["entities"] if row["kind"] == "identity"])
    assert audit["coverage"]["skills"]["after_fragments_with_typed_effect"] > audit["coverage"]["skills"]["before_fragments_with_typed_effect"]
    assert load_component_staging(run)["effects"]


@pytest.mark.parametrize("definition", ["Combustion", "Laceration", "Vibration", "Burst", "Sinking", "Breath", "Charge",
                                        "Bullet", "BloodDinner"])
def test_component_actions_for_core_archetypes_and_resources_are_traceable(component_run, definition):
    run, audit, catalog = component_run
    record = audit["archetypes"][f"status:{definition}"]
    assert record["effects"] >= record["components"] > 0
    example = record["example"]
    component = next(row for row in catalog["components"] if row["source_component_key"] == example["source_component_key"])
    assert component["source_snapshot_sha256"] and example["source_url"] == component["source_url"]
    assert component["effect_references"][example["effect_id"]]["mechanic_definition_id"] == f"status:{definition}"


def test_catalog_staging_drives_seven_plus_five_report_with_ego_and_conditions(component_run):
    run, audit, _catalog = component_run
    egos = [*analysis.PILOT_EGO, {"sinner": "Hong Lu", "source_slug": "cavernous-wailing-hong-lu"}]
    result = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, egos, component_run=run)
    assert result["structure"]["active_count"] == 7 and result["structure"]["support_count"] == 5
    assert result["structure"]["ego_equipment_status"] == "valid"
    assert result["catalog_components"]["missing_entity_sources"] == []
    [relation] = [row for row in result["catalog_components"]["skill_relations"] if row["operation"] == "follow_up_skill"]
    assert relation["source_component_key"] == "blade-lineage-mentor-meursault:skills:2"
    assert relation["target_component_key"] == "blade-lineage-mentor-meursault:defense_skills:1"
    assert relation["trigger"] == "clash_lose" and relation["condition"]["condition_tree"]["fact"] == "was_hit_after_clash_loss"
    corrosion = [row for row in result["catalog_status_evidence"]["effects"]
                 if row["effect"]["source_component_key"] == "cavernous-wailing-hong-lu:corrosion:0"]
    assert any(row["effect"]["count_delta"] == 6 for row in corrosion)
    assert any(row["effect"]["effect_type"] == "convert" and row["interaction"]["target"] == "random" for row in corrosion)
    assert all(row["interaction"]["activation"] == "unknown" for row in corrosion)
    assert not any(row["effect"]["source_component_key"].startswith("4th-match-flame-rodion:")
                   for row in result["catalog_status_evidence"]["effects"])
    assert any(row["interaction"]["partners"] for row in result["catalog_status_evidence"]["effects"])
    assert all(row["passive_activation"] in {"active", "unknown"}
               for row in result["catalog_components"]["components"] if row["passive"] is not None)
    assert audit["examples"]["builds_with_component_links"] > 0 and audit["examples"]["reviewed_video_observations"]


@pytest.mark.parametrize(("mode", "context", "status"), [
    ("owned", {}, "unknown"), ("owned", {"sin_stock": {"Pride": 3}}, "active"),
    ("owned", {"sin_stock": {"Pride": 2}}, "inactive"),
    ("res", {"selected_skills": ["Pride", "Lust", "Pride", "Pride"]}, "active"),
    ("absolute_res", {"selected_skills": ["Pride", "Lust", "Pride", "Pride"]}, "inactive"),
])
def test_catalog_passive_availability_requires_the_applicable_battle_facts(mode, context, status):
    assert passive_activation({"mode": mode, "operator": "single", "requirements": [{"sin": "Pride", "amount": 3}]},
                              context, "control:passives:0") == status


@pytest.fixture(scope="module")
def critical_component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_staging(staging.ROOT, critical_data=True)
    path = tmp_path_factory.mktemp("critical_components")
    run, created = staging.publish_staging(path, effects, audit, catalog)
    assert created and staging.publish_staging(path, effects, audit, catalog) == (run, False)
    return run, audit, catalog


def test_critical_staging_uses_explicit_tiers_and_keeps_previous_sources(critical_component_run):
    run, audit, catalog = critical_component_run
    entities = {row["source_slug"]: row for row in catalog["entities"]}
    components = {row["source_component_key"]: row for row in catalog["components"]}
    assert len(catalog["identity_seed_only"]) == 12
    assert {row["playability_status"] for row in catalog["identity_seed_only"]} == {"event_only"}
    assert entities["haute-couture-le-noir-b3f-drying-room-yi-sang"]["fields"]["defense_level"] == 67
    assert entities["haute-couture-le-rouge-b2f-skein-nest-gregor"]["restored_playable_source"]
    assert all(entities[slug]["iv_component_source"] for slug in staging.EGO_TIER_EXCEPTIONS)
    rodion = components["4th-match-flame-rodion:awakening:0"]
    assert rodion["numbers"]["coin_power"] == -18 and rodion["numbers"]["attack_weight"] == 3
    assert rodion["numbers"]["coin_kinds"] == ["ordinary"] and rodion["source_panel"] == "IV-0"
    assert rodion["prior_source_json"] and rodion["source_snapshot_sha256"] != entities[rodion["source_slug"]]["source_snapshot_sha256"]
    hollow = components["hollow-faust:alternative_skills:0"]
    assert hollow["numbers"]["coin_power"] == 2 and hollow["numbers"]["coin_kinds"] == ["unbreakable"]
    assert "Ashen Bullet" in hollow["source_text"] and "Max Capacity" not in hollow["source_text"]
    assert entities["representation-emitter-faust"]["fields"]["corrosion_presence"] == "not_applicable"
    assert entities["hollow-faust"]["fields"]["corrosion_sp_cost"] == 25
    assert entities["hollow-faust"]["fields"]["sanity_display"]["second_value"] == 30
    assert entities["hollow-faust"]["fields"]["overclock_cost"]["sanity"] == [38]
    assert entities["hollow-faust"]["field_reviews"]["sp_cost_evidence"]["corrosion"]["status"] == "source_mode"
    cohort = audit["critical_completion"]["baseline_residual_fragments"]
    assert sum(cohort["without_effect"].values()) == 4410
    assert sum(cohort["selector_or_unknown"].values()) == 107
    assert cohort["without_effect"]["action_now_structured"] > 0
    assert load_component_staging(run)["effects"]


def test_critical_staging_is_used_by_analyzer_for_restored_identities_and_iv_ego(critical_component_run):
    run, _, _ = critical_component_run
    yi_sang = "haute-couture-le-noir-b3f-drying-room-yi-sang"
    gregor = "haute-couture-le-rouge-b2f-skein-nest-gregor"
    active = tuple({"lcb-sinner-hong-lu": yi_sang, "lcb-sinner-gregor": gregor}.get(slug, slug) for slug in analysis.PILOT_ACTIVE)
    support = tuple("lcb-sinner-hong-lu" if slug == "blade-lineage-salsu-yi-sang" else slug for slug in analysis.PILOT_SUPPORT)
    report = analysis.analyze_team(active, support, [*analysis.PILOT_EGO, {"source_slug": "hollow-faust", "sinner": "Faust"}],
                                   component_run=run)
    block = report["catalog_components"]
    assert report["structure"]["ego_equipment_status"] == "valid"
    assert report["structure"]["active_count"] == 7 and report["structure"]["support_count"] == 5
    assert block["missing_entity_sources"] == []
    assert any(row["source_slug"] == yi_sang and row["numbers"]["offense_level"] == 67 for row in block["components"])
    assert any(row["source_slug"] == gregor and row["numbers"]["coin_kinds"] == ["unbreakable"] for row in block["components"])
    [cost] = [entry for entry in block["ego_costs"] if entry["source_slug"] == "hollow-faust"]
    assert cost["sp_by_mode"]["awakening"]["cost"] == 15 and cost["sp_by_mode"]["corrosion"]["cost"] == 25
    assert cost["payment_events_observed"] is None
    [discount] = [row for row in cost["conditional_adjustments"] if row["source_component_key"] == "hollow-faust:awakening:0"]
    assert discount["adjustments"] == {"sp": -5, "gloom": -2, "pride": -2, "envy": -2} and discount["activation"] == "unknown"
    assert any(row["target_component_key"] == "hollow-faust:alternative_skills:0" and row["operation"] == "replace_skill"
               and row["condition"]["condition_fact_label"] == "Ashen Bullet" for row in block["skill_relations"])
    effects = [row["effect"] for row in report["catalog_status_evidence"]["effects"]]
    assert any(row["source_component_key"] == "4th-match-flame-rodion:awakening:0" and row["potency_delta"] == 6 for row in effects)
    assert not any(row["source_component_key"].startswith("4th-match-flame-rodion:") and "without Cracking" in row["source_text"]
                   for row in effects)


@pytest.mark.parametrize(("example", "status"), [
    ("liu-assoc-burn-7", "status:Combustion"), ("blade-lineage-kurokumo-poise-bleed", "status:Laceration"),
    ("heishou-rupture-chapter10", "status:Burst"), ("budget-sinking-tremor", "status:Sinking"),
    ("alteration-shop-rodion-charge-tremor", "status:Charge"),
])
@pytest.mark.parametrize("run_fixture", ["critical_component_run", "completed_component_run"])
def test_critical_staging_works_with_published_rosters(request, run_fixture, example, status):
    run, _, _ = request.getfixturevalue(run_fixture)
    active, support, _ = published_roster(example)
    report = analysis.analyze_team(active, support, [], component_run=run)
    assert any(row.get("mechanic_definition_id") == status for row in report["catalog_status_evidence"]["effects"])


@pytest.fixture(scope="module")
def completed_component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_completion(staging.ROOT)
    path = tmp_path_factory.mktemp("completed_components")
    run, created = staging.publish_staging(path, effects, audit, catalog)
    assert created and staging.publish_staging(path, effects, audit, catalog) == (run, False)
    return run, audit, catalog


def test_completed_catalog_preserves_ids_and_numeric_source_semantics(completed_component_run):
    run, audit, catalog = completed_component_run
    pinned = load_component_staging(staging.ROOT / staging.CRITICAL_COMPONENT_RUN)
    current = load_component_staging(run)
    keyed = {r["source_component_key"]: r for r in catalog["components"]}
    assert {f["fragment_id"] for row in pinned["catalog"]["components"] for f in row["fragments"]} == {
        f["fragment_id"] for row in keyed.values() for f in row["fragments"]}
    assert {r["effect_id"] for r in pinned["effects"]} < {r["effect_id"] for r in current["effects"]}
    assert audit["paired_after"]["unknown_units"] < audit["paired_before"]["unknown_units"]
    assert audit["paired_after"]["confirmed"] == audit["paired_before"]["confirmed"]
    assert audit["component_completion"]["compact_stat_convention"]["fields"]["weight"]["omitted_value"] == 1
    sky = keyed["kurokumo-clan-wakashu-rodion:skills:2"]
    assert sky["name"] == "Sky-clearing Cut" and sky["numbers"]["offense_level"] == 67
    wedge = keyed["wedge-office-rep-outis:alternative_skills:0"]
    assert wedge["numbers"]["attack_weight"] == 1 and [c["ordinal"] for c in wedge["coins"]] == [1, 2, 3]
    assert wedge["numbers"]["coin_kinds"] == ["ordinary"] * 3
    guard = keyed["wedge-office-rep-outis:defense_skills:0"]
    assert guard["numeric_applicability"]["offense_level"] == "not_applicable"
    assert guard["numbers"]["offense_level"] is None and guard["numbers"]["defense_level"] is not None
    assert guard["numeric_applicability"]["attack_weight"] == "applicable"
    red = keyed["red-eyes-(open)-ryoshu:corrosion:0"]
    assert red["numbers"]["attack_weight"] == 3 and red["coins"][0]["power_polarity"] == "negative"
    assert red["coins"][0]["kind"] == "ordinary"
    assert keyed["hollow-faust:alternative_skills:0"]["coins"][0]["kind"] == "unbreakable"
    assert any(row["kind"] is None for component in keyed.values() for row in component.get("coins", ()))


def test_completed_catalog_scopes_source_gate_spend_and_analyzer(completed_component_run):
    run, _, catalog = completed_component_run
    key = "blade-lineage-salsu-faust:skills:2"
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, analysis.PILOT_EGO, component_run=run,
                                   battle_context={"sin_stock": {"Pride": 3}})
    block = report["catalog_components"]
    component = next(part for part in block["components"] if part["source_component_key"] == key)
    assert block["critical_group_coverage"]["skill_power"]
    assert component["numbers"]["attack_weight"] is not None
    passives = {part["source_component_key"]: part["passive_activation"] for part in block["components"] if part["passive"]}
    assert passives["blade-lineage-salsu-don-quixote:passives:1"] == "active"
    assert passives["blade-lineage-salsu-faust:passives:0"] == "inactive"
    assert passives["lcb-sinner-outis:passives:1"] == "unknown"
    actions = [row["effect"] for row in report["catalog_status_evidence"]["effects"] if
               row["effect"]["source_component_key"] == key and row["effect"]["effect_type"] == "apply"
               and "10 Red Plum Blossom" in row["effect"]["source_text"]]
    assert len(actions) == 2
    assert {next(c["coin_index"] for c in row["conditions"] if c["condition_type"] == "source_scope")
            for row in actions} == {1, 2}
    gate = next(c["condition_tree"] for c in actions[0]["conditions"] if c["condition_type"] == "source_condition_tree")
    status = gate["status_at_recipient"]
    facts = lambda count: {"statuses_by_recipient": {"target": {status["mechanic_id"]: {status["unit"]: count}}}}
    assert [evaluate_status_condition(gate, x) for x in (facts(10), facts(9), {})] == [True, False, None]
    assert all(component["condition_projections"][row["effect_id"]]["effect_activation"] == "unknown" for row in actions)
    assert any(r["operation"] == "replace_skill" for r in catalog["skill_relations"])
    effects = load_component_staging(run)["effects"]
    [spend] = [r for r in effects if r["source_component_key"] == "wedge-office-rep-outis:alternative_skills:0"
               and r["effect_type"] == "consume" and r["other_value"] == 25]
    receipt = next(c for c in spend["conditions"] if c["condition_type"] == "resource_spend")
    assert spend["recipient"] == "self" and receipt["requested_amount"] == 25 and receipt["actual_spent"] is None


def test_source_branches_and_shared_timing_do_not_create_a_heading_action():
    dictionary = load_status_dictionary(staging.ROOT)
    units = status_unit_evidence(dictionary.glossary, staging.STATUS_RUN.as_posix())
    names = {name: dictionary.records[next(iter(ids))]["name"] for name, ids in dictionary.names.items() if len(ids) == 1}
    component = {
        "source_component_key": "control:skills:0", "source_entity_type": "identity_skill", "group": "skills",
        "source_snapshot_sha256": "0" * 64, "source_url": "https://example.test/control", "passive": None,
        "source_standard": {}, "target_standard": {}, "target_standard_verified": False, "fragments": [
            {"fragment_id": f"f{index}", "source_text": text, "scope": "coin", "coin_index": coin,
             "unresolved_reason": "unresolved_action_or_mixed_condition"}
            for index, (text, coin) in enumerate([
                ("[On Hit] If target has 2+ Burn Count:", 1), ("- Inflict 1 Burn Count", 1),
                ("- Inflict 2 Burn Potency", 1), ("- Inflict 3 Burn Count", 2),
                ("[On Hit] If (target has 2+ Burn Count or target has 2+ Bleed Count) and not target has 1+ Tremor Count, "
                 "inflict 4 Burn Count; otherwise, inflict 5 Burn Count", 2),
                ("[On Hit] Inflict 6 Burn Count if target has less than 3 Bleed Count", 2),
                ("[On Use] Consume 3 Charge Count to gain Coin Power +1 (max 2 times)", 2),
            ])],
    }
    effects = complete_source_fragments(component, [], dictionary, units, names)
    assert sorted(row.count_delta for row in effects if row.count_delta is not None) == [1, 4, 5, 6]
    assert sum(row.potency_delta == 2 for row in effects) == 1
    header = component["fragments"][0]
    assert "effect_ids" not in header and len(header["context_for_effect_ids"]) == 2
    trees = {r.count_delta: next(c["condition_tree"] for c in r.conditions if c["condition_type"] == "source_condition_tree")
             for r in effects if r.count_delta in {4, 5, 6}}
    assert trees[5] == {"not": trees[4]}
    assert trees[6]["status_at_recipient"]["maximum"] == 2
    spend_and_bonus = [r for r in effects if r.mechanic == "Charge"]
    assert {(r.effect_type, r.other_value) for r in spend_and_bonus} == {("consume", 3), ("conditional_benefit", 1)}
    receipts = [next(c for c in r.conditions if c["condition_type"] == "resource_spend") for r in spend_and_bonus]
    assert receipts[0] == receipts[1] and receipts[0]["actual_spent"] is None
    assert all(next(c for c in r.conditions if c["condition_type"] == "activation_limit")["reset_scope"] == "unknown"
               for r in spend_and_bonus)


def test_contextual_nested_scopes_and_otherwise_are_exclusive():
    dictionary = load_status_dictionary(staging.ROOT)
    names = {name: dictionary.records[next(iter(ids))]["name"] for name, ids in dictionary.names.items() if len(ids) == 1}
    units = status_unit_evidence(dictionary.glossary, staging.STATUS_RUN.as_posix())
    lines = [
        ("[On Hit] If target has 2+ Burn Count:", 1),
        ("- Unless target has 3+ Bleed Count, inflict +1 Burn Count", 1),
        ("- Otherwise, inflict +2 Burn Count", 1),
        ("- Inflict 1 Sinking Potency", 1),
        ("- Gain +5 Poise Count", 2),
        ("[On Hit] If this Skill consumed 2+ Charge Count with the 1st Coin, inflict +3 Burn Count", 2),
    ]
    component = {"source_component_key": "control:skills:0", "source_entity_type": "identity_skill", "group": "skills",
                 "source_snapshot_sha256": "0" * 64, "source_url": "https://example.test/control", "passive": None,
                 "source_text": " ".join(text for text, _ in lines), "source_standard": {}, "target_standard": {},
                 "target_standard_verified": False, "fragments": [
                     {"fragment_id": f"f{index}", "source_text": text, "scope": "coin", "coin_index": coin,
                      "unresolved_reason": "unresolved_action_or_mixed_condition"} for index, (text, coin) in enumerate(lines)]}
    rows = complete_source_fragments(component, [], dictionary, units, names, contextual=True)
    paired = sorted((r for r in rows if r.count_delta in {1, 2}), key=lambda row: row.count_delta)
    markers = [next(c for c in r.conditions if c["condition_type"] == "exclusive_branch") for r in paired]
    assert [marker["choice"] for marker in markers] == ["base", "alternative"]
    assert markers[0]["group_id"] == markers[1]["group_id"]
    trees = [{"all": [c["condition_tree"] for c in r.conditions if c["condition_type"] == "source_condition_tree"]} for r in paired]
    for burn, bleed, expected in [(3, 2, [True, False]), (3, 3, [False, True]), (1, 3, [False, False])]:
        facts = {"statuses_by_recipient": {"target": {"status:Combustion": {"count": burn}, "status:Laceration": {"count": bleed}}}}
        assert [evaluate_status_condition(tree, facts) for tree in trees] == expected
    assert [evaluate_status_condition(tree, {}) for tree in trees] == [None, None]
    heading = component["fragments"][0]
    assert len(heading["context_for_effect_ids"]) == 3 and not heading.get("effect_ids")
    assert not any(row.count_delta == 5 and row.trigger == "on_hit" for row in rows)
    [cross_coin] = [r for r in rows if r.count_delta == 3]
    [tree] = [c["condition_tree"] for c in cross_coin.conditions if c["condition_type"] == "source_condition_tree"]
    receipt = {"change_id": "change", "execution_id": "skill", "owner_id": "user", "resource_id": "status:Charge",
               "action": "consume", "unit": "count", "amount": 2, "coin_index": 1}
    facts = {"skill_execution_id": "skill", "skill_owner_id": "user", "skill_resource_spend": receipt}
    assert evaluate_status_condition(tree, facts) is True
    assert evaluate_status_condition(tree, {**facts, "skill_resource_spend": {**receipt, "coin_index": 2}}) is False
    assert evaluate_status_condition(tree, {**facts, "skill_resource_spend": {**receipt, "execution_id": "prior"}}) is False
    assert evaluate_status_condition(tree, {**facts, "skill_resource_spend": {**receipt, "amount": None}}) is None


@pytest.fixture(scope="module")
def contextual_component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_completion(staging.ROOT, contextual=True)
    output = tmp_path_factory.mktemp("contextual_components")
    run, created = staging.publish_staging(output, effects, audit, catalog)
    assert created and staging.publish_staging(output, effects, audit, catalog) == (run, False)
    return run, audit, catalog, effects


def test_contextual_catalog_covers_all_coin_kinds_and_preserves_source_data(contextual_component_run):
    _, audit, catalog, effects = contextual_component_run
    baseline = load_component_staging(staging.ROOT / staging.CONTEXT_COMPONENT_RUN)
    before = {row["effect_id"]: row for row in baseline["effects"]}
    after = {row["effect_id"]: row for row in effects}
    assert before.keys() <= after.keys() and len(after) == len(effects)
    assert all(after[key] == row for key, row in before.items() if row["mechanics_verified"])
    assert audit["paired_after"]["unknown_units"] <= audit["paired_before"]["unknown_units"]
    assert not any(part.get("unknown") for part in audit["component_completion"]["coin_ordinals_and_kinds"].values())
    linked_reductions = [row for row in effects if row["source_component_key"] == "district-20-yurodivy-hong-lu:skills:2"
                         and row["effect_type"] == "modify_count" and row["count_delta"] == -1]
    gated_coins = {span["coin_index"] for row in linked_reductions for span in row["conditions"]
                   if span["condition_type"] == "source_action_span" and any(
                       "resolved_resource_change" in condition.get("condition_tree", {}) for condition in row["conditions"])}
    assert gated_coins == {3, 4}
    for old, new in zip(baseline["catalog"]["components"], catalog["components"], strict=True):
        assert old["source_component_key"] == new["source_component_key"]
        assert old["source_text"] == new["source_text"] and old["passive"] == new["passive"]
        for prior, coin in zip(old.get("coins", ()), new.get("coins", ()), strict=True):
            assert prior["ordinal"] == coin["ordinal"] and prior["power_polarity"] == coin["power_polarity"]
            assert prior["kind"] is None or prior["kind"] == coin["kind"]


@pytest.mark.parametrize(("plum", "expected"), [(None, ("unknown", "unknown")), (9, ("not_met", "met")), (10, ("met", "not_met"))])
def test_contextual_team_projects_real_alternatives_and_ego(contextual_component_run, plum, expected):
    run, _, catalog, _ = contextual_component_run
    plum_key = "blade-lineage-salsu-faust:passives:0"
    capote_key = "capote-meursault:passive:0"
    facts = {plum_key: {"statuses_by_recipient": {"target": {"status:RedApricotBlossom": {"value": plum}}}}}
    ego = (*analysis.PILOT_EGO, {"sinner": "Meursault", "source_slug": "capote-meursault"})
    report = analysis.analyze_team(analysis.PILOT_ACTIVE, analysis.PILOT_SUPPORT, ego, component_run=run,
                                   battle_context={"sin_stock": {"Pride": 4}, "source_condition_facts": facts,
                                                   "ego_passives_active": {capote_key: True}})
    assert report["structure"]["ego_equipment_status"] == "valid"
    assert any(entry["kind"] == "ego" for entry in report["catalog_components"]["components"])
    decisions = {row["effect"]["mechanic"]: row for row in report["catalog_status_evidence"]["effects"]
                 if row["effect"]["source_component_key"] == plum_key and "branch_condition_status" in row}
    assert set(decisions) == {"Defense Level Down", "Red Plum Blossom"}
    assert tuple(decisions[name]["branch_condition_status"] for name in ("Defense Level Down", "Red Plum Blossom")) == expected
    assert all(not row["interaction"]["partners"] for row in decisions.values() if row["branch_condition_status"] != "met")
    capote = next(row for row in catalog["components"] if row["source_component_key"] == capote_key)
    assert capote["sufficiently_structured"]
    capote_actions = [row["effect"] for row in report["catalog_status_evidence"]["effects"]
                      if row["effect"]["source_component_key"] == capote_key]
    assert {(r["mechanic"], r["trigger"], r["recipient_selector"]) for r in capote_actions} == {
        ("Base Power", "combat_start", None), ("Burn", "when_hit", "attacker"),
    }


@pytest.fixture(scope="module")
def dependent_component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_completion(staging.ROOT, dependent=True)
    output = tmp_path_factory.mktemp("dependent_components")
    run, created = staging.publish_staging(output, effects, audit, catalog)
    assert created and staging.publish_staging(output, effects, audit, catalog) == (run, False)
    return run, audit, catalog, effects


def test_dependent_catalog_links_the_same_execution_and_preserves_fields(dependent_component_run):
    _, audit, catalog, effects = dependent_component_run
    baseline = load_component_staging(staging.ROOT / staging.DEPENDENT_COMPONENT_RUN)
    new_effects = {row["effect_id"]: row for row in effects}
    assert audit["component_completion"]["tracked_residual_cohort"]["eligible"] == 2638
    for row in baseline["effects"]:
        assert row["effect_id"] in new_effects
        if row["mechanics_verified"]:
            assert row == new_effects[row["effect_id"]]
    for before, after in zip(baseline["catalog"]["components"], catalog["components"], strict=True):
        for field in ("source_component_key", "source_text", "numeric_applicability", "source_standard", "numbers", "passive"):
            assert before.get(field) == after.get(field)
        assert before.get("coins") == after.get("coins")
    hong = "district-20-yurodivy-hong-lu:skills:2"
    [burst] = [row for row in effects if row["source_component_key"] == hong and row["mechanic"] == "Tremor Burst"
               and row["recipient"] == "self"]
    [dependency] = [rule for rule in burst["conditions"] if rule["condition_type"] == "dependent_action"]
    assert all(new_effects[key]["source_component_key"] == hong for key in dependency["source_effect_ids"])
    actual = {"execution_id": "execution", "owner_id": "hong", "resolution_id": "fourth-hit", "executed": True}
    facts = {"source_action_execution_id": "execution", "source_action_owner_id": "hong", "source_action_resolution_id": "fourth-hit",
             "source_action_outcomes": {key: actual for key in dependency["source_effect_ids"]},
             "skill_owner_id": "hong", "skill_execution_id": "execution",
             "skill_resource_spend": {"resource_id": "status:Vibration", "unit": "count", "amount": 10, "action": "consume",
                                     "owner_id": "hong", "execution_id": "execution", "event": "on_use", "change_id": "spend"}}
    assert project_dependent_operation(dependency, facts)["state"] == "met"
    key = dependency["source_effect_ids"][0]
    for patch, expected in [({"executed": False}, "not_met"), ({"resolution_id": "prior-hit"}, "not_met"), ({"executed": None}, "unknown")]:
        altered = {**facts, "source_action_outcomes": {**facts["source_action_outcomes"], key: {**actual, **patch}}}
        assert project_dependent_operation(dependency, altered)["state"] == expected
    assert project_dependent_operation(dependency, {})["state"] == "unknown"
    repeat = [rule for row in effects if row["source_component_key"] == "the-thumb-east-capo-iiii-meursault:skills:2"
              for rule in row["conditions"] if rule["condition_type"] == "dependent_action" and rule["operation"] == "repeat"]
    assert len(repeat) == 1 and repeat[0]["additional_repeats"] == 2 and len(repeat[0]["source_effect_ids"]) == 2
    [repetition] = repeat
    paid = {**facts["skill_resource_spend"], "resource_id": "status:BulletPropellantAlly", "unit": "round", "amount": 1,
            "coin_index": 3}
    replay = {**facts, "skill_resource_spend": paid, "source_action_outcomes": {i: actual for i in repetition["source_effect_ids"]}}
    assert project_dependent_operation(repetition, replay) == {"state": "met", "projected_value": 2}
    limiter = repetition["source_effect_ids"][0]
    limited = {**repetition, "inherited_limits": [{"effect_id": limiter, "rule": {"condition_type": "activation_limit"}}]}
    assert project_dependent_operation(limited, replay)["state"] == "unknown"
    assert project_dependent_operation(limited, {**replay, "source_action_remaining_activations": {limiter: 1}})["projected_value"] == 1


def test_dependent_scale_and_replacement_keep_the_original_action_once(dependent_component_run):
    _, _, _, effects = dependent_component_run
    key = "zwei-assoc-west-section-3-ishmael:passives:0"
    [base] = [row for row in effects if row["source_component_key"] == key and any(
        rule["condition_type"] == "dependent_action" and rule["operation"] == "scale_amount" for rule in row["conditions"])]
    [rule] = [rule for rule in base["conditions"] if rule["condition_type"] == "dependent_action"]
    assert rule["source_effect_ids"] == [base["effect_id"]]
    stance = rule["condition_tree"]["all"][1]["status_at_recipient"]["mechanic_id"]
    fact = {"source_action_execution_id": "execution", "source_action_owner_id": "ish", "source_action_resolution_id": "turn",
            "source_action_outcomes": {base["effect_id"]: {"execution_id": "execution", "owner_id": "ish", "resolution_id": "turn",
                                                           "executed": True, "amount": 4, "unit": "potency"}},
            "statuses_by_recipient": {"self": {stance: True}}}
    assert project_dependent_operation(rule, fact) == {"state": "met", "projected_value": 8}
    assert project_dependent_operation(rule, {**fact, "statuses_by_recipient": {"self": {stance: False}}})["state"] == "not_met"
    assert project_dependent_operation(rule, {})["state"] == "unknown"
    [replacement] = [row for row in effects if row["source_component_key"] == "shi-assoc-east-section-3-faust:alternative_skills:0"
                     and any(c["condition_type"] == "source_action_replacement" for c in row["conditions"])]
    [anchor] = [c for c in replacement["conditions"] if c["condition_type"] == "source_action_replacement"]
    affected = [row for row in effects if row["effect_id"] in anchor["source_effect_ids"]]
    assert len(affected) == 2 and replacement["other_value"] == 444
    for stack, expected in [(3, [True, True, False]), (4, [False, False, True]), (None, [None, None, None])]:
        facts = {"statuses_by_recipient": {"self": {"status:AimForTheGoal": {"stack": stack}}}}
        assert [evaluate_status_condition({"all": [x["condition_tree"] for x in row["conditions"]
                                                   if x["condition_type"] == "source_condition_tree"]}, facts)
                for row in (*affected, replacement)] == expected


def test_dependent_selectors_filter_role_status_and_rank_and_sum_actual_spend(dependent_component_run):
    _, _, catalog, effects = dependent_component_run
    actor_key = "haute-couture-le-noir-footwear-hall-ryoshu:passives:3"
    [effect] = [row for row in effects if row["source_component_key"] == actor_key and any(
        c["condition_type"] == "actor_selection" for c in row["conditions"])]
    [actor] = [condition["selection"] for condition in effect["conditions"] if condition["condition_type"] == "actor_selection"]
    assert effect["recipient"] == "target" and not any(c["condition_type"] == "recipient_selection" for c in effect["conditions"])
    [part] = [row for row in catalog["components"] if row["source_component_key"] == actor_key]
    assert part["readiness"]["critical_groups"]["status_resource_interactions"]["status"] == "conditional"
    pool = [{"unit_id": "first", "relation": "ally", "battle_role": "active", "status_ids": [], "has_unique_charge": False, "deployment_order": 1},
            {"unit_id": "eligible", "relation": "ally", "battle_role": "active", "status_ids": [], "has_unique_charge": True, "deployment_order": 2},
            {"unit_id": "support", "relation": "ally", "battle_role": "support", "status_ids": ["status:Charge"], "deployment_order": 0}]
    facts = {"bearer_id": "bearer", "recipient_pool": pool}
    assert project_recipient_selection(actor, facts)["selected_ids"] == ["eligible"]
    unresolved = project_recipient_selection(actor, {**facts, "recipient_pool": [{**pool[0], "has_unique_charge": None}, *pool[1:]]})
    assert unresolved["status"] == "conditional" and set(unresolved["candidate_ids"]) == {"first", "eligible"}
    [rule] = [condition for row in effects if row["source_component_key"] == "lce-ego-aedd-gregor:passives:3" for condition in row["conditions"]
              if condition["condition_type"] == "dependent_action"]
    def receipt(identifier, status, amount, **fields):
        return {"change_id": identifier, "owner_id": "eligible", "period_id": "turn", "resource_id": status,
                "unit": "count", "amount": amount, "action": "consume", "skill_kind": "attack", **fields}
    charge = receipt("1", "status:Charge", 3)
    unique = receipt("2", "status:ChargeNoirAlly", 5)
    scope = {"owner_id": "eligible", "period": "turn", "period_id": "turn", "complete": True, "changes": [charge, unique, charge]}
    assert project_dependent_operation(rule, {"unit_id": "eligible", "source_spend_scope": scope})["projected_value"] == 8
    assert project_dependent_operation(rule, {"unit_id": "other", "source_spend_scope": scope})["state"] == "unknown"
    scope["changes"].append({**charge, "amount": 4})
    assert project_dependent_operation(rule, {"unit_id": "eligible", "source_spend_scope": scope})["state"] == "unknown"


def test_dependent_skill_form_uses_one_slot_and_returns_on_the_next_event(dependent_component_run):
    run, _, catalog, _ = dependent_component_run
    slug = "haute-couture-the-crimson-god-of-le-rouge-sinclair"
    voracity, castration = (f"{slug}:alternative_skills:{i}" for i in (5, 6))
    relations = [r for r in catalog["skill_relations"] if r["source_component_key"].startswith(slug)
                 and r["condition"].get("form_transition")]
    initial = next(r for r in relations if r["source_component_key"] == voracity)
    def hunger(value):
        return {"event": "turn_start", "statuses_by_recipient": {"self": {"status:HungrySinclair": {"stack": value}}},
                "repeats_in_scope": {initial["evidence_effect_id"]: 0}}
    assert project_skill_form(relations, voracity, hunger(150))["selected_component_key"] == castration
    assert project_skill_form(relations, castration, hunger(149))["selected_component_key"] == voracity
    assert project_skill_form(relations, voracity, hunger(None))["selected_component_key"] is None
    active = [slug if value == "lcb-sinner-gregor" else value for value in analysis.PILOT_ACTIVE]
    support = ["lcb-sinner-gregor" if value == "lcb-sinner-sinclair" else value for value in analysis.PILOT_SUPPORT]
    ego = [assignment for assignment in analysis.PILOT_EGO if assignment["sinner"] != "Gregor"]
    report = analysis.analyze_team(active, support, ego, component_run=run)
    assert report["structure"]["active_count"] == 7 and report["structure"]["support_count"] == 5
    assert report["structure"]["ego_equipment_status"] == "valid"
    owner = next(row["identity_id"] for row in report["catalog_components"]["components"] if row["source_component_key"] == voracity)
    facts = {"skill_form_facts": {"slot": {**hunger(150), "identity_id": owner, "current_component_key": voracity}}}
    report = analysis.analyze_team(active, support, ego, component_run=run, battle_context=facts)
    component_report = report["catalog_components"]
    assert component_report["skill_form_projections"]["slot"]["selected_component_key"] == castration
    states = {row["source_component_key"]: row["skill_form_status"] for row in component_report["components"]
              if row["source_component_key"] in {voracity, castration}}
    assert states == {voracity: "not_selected", castration: "available"}
    [scheduled] = [r for r in relations if r["condition"].get("scheduled_at") == "turn_end"]
    base = f"{slug}:skills:0"
    receipt = {"scheduled": True, "scheduled_at": "turn_end", "slot_id": "slot", "owner_id": owner, "current_component_key": base}
    fact = {"event": "turn_start", "identity_id": owner, "current_component_key": base, "slot_position": "leftmost_slot_bottom_row",
            "schedule_receipts": {scheduled["evidence_effect_id"]: receipt}}
    report = analysis.analyze_team(active, support, ego, component_run=run, battle_context={"skill_form_facts": {"slot": fact}})
    assert report["catalog_components"]["skill_form_projections"]["slot"]["selected_component_key"] == voracity
    invalid = {**fact, "schedule_receipts": {scheduled["evidence_effect_id"]: {**receipt, "slot_id": "another"}}}
    report = analysis.analyze_team(active, support, ego, component_run=run, battle_context={"skill_form_facts": {"slot": invalid}})
    assert report["catalog_components"]["skill_form_projections"]["slot"]["selected_component_key"] == base


@pytest.fixture(scope="module")
def deep_component_run(tmp_path_factory):
    effects, audit, catalog = staging.build_component_completion(staging.ROOT, deepen=True)
    directory = tmp_path_factory.mktemp("deep_components")
    run, created = staging.publish_staging(directory, effects, audit, catalog)
    assert created and staging.publish_staging(directory, effects, audit, catalog) == (run, False)
    return run, audit, catalog


def test_deep_staging_uses_existing_rules_and_preserves_known_coin_ordinals(deep_component_run):
    run, audit, catalog = deep_component_run
    base = load_component_staging(staging.ROOT / staging.DEEP_COMPONENT_RUN)
    data = load_component_staging(run)
    before = {r["effect_id"]: r for r in base["effects"]}
    after = {r["effect_id"]: r for r in data["effects"]}
    assert set(before) < set(after) and len(after) == len(data["effects"])
    assert audit["paired_after"]["unknown_units"] < audit["paired_before"]["unknown_units"]
    assert audit["paired_after"]["confirmed"] == audit["paired_before"]["confirmed"]
    changed = [row for key, row in after.items() if key in before and before[key]["other_value_unit"] == "source_value"
               and row["potency_delta"] is not None]
    assert changed and all(row["count_delta"] == before[row["effect_id"]]["count_delta"] for row in changed)
    indexed = {row["source_component_key"]: row for row in catalog["components"]}
    for old in base["catalog"]["components"]:
        if old["passive"]:
            continue
        new = indexed[old["source_component_key"]]
        for old_coin, new_coin in zip(old["coins"], new["coins"], strict=True):
            assert (old_coin["ordinal"], old_coin["power_polarity"]) == (new_coin["ordinal"], new_coin["power_polarity"])
            assert old_coin["kind"] is None or old_coin["kind"] == new_coin["kind"]
    key = "firefist-office-survivor-gregor:passives:0"
    [initial] = [row for row in after.values() if row["source_component_key"] == key and any(
        c["condition_type"] == "component_mechanic_rule" and c["operation"] == "set_value" for c in row["conditions"])]
    assert (initial["recipient"], initial["trigger"], initial["other_value"], initial["other_value_unit"]) == (
        "self", "encounter_start", 100, "stack")
    assert indexed[key]["effect_references"][initial["effect_id"]]["interaction_role"] == "stock_initialization"
    assert indexed[key]["readiness"]["uncovered_material_fragments"]
    dictionary = load_status_dictionary(staging.ROOT)
    ambiguous = {**indexed[key], "fragments": [{**r, "effect_ids": []} for r in indexed[key]["fragments"]] * 2}
    assert not attach_component_rules(ambiguous, [], dictionary)


def test_deep_team_report_exposes_multi_owned_gates_and_explicit_actor(deep_component_run):
    run, _, catalog = deep_component_run
    components = {row["source_component_key"]: row for row in catalog["components"]}
    key = "cinq-assoc-east-section-3-hong-lu:passives:1"
    passive = components[key]["passive"]
    assert passive["operator"] == "and" and passive["mode"] == "owned"
    stock = [{"Pride": 2, "Wrath": 2}, {"Pride": 2, "Wrath": 1}, {"Pride": 2}, {"Pride": 2, "Lust": 2}]
    assert [passive_activation(passive, {"sin_stock": row}, key) for row in stock] == ["active", "inactive", "unknown", "unknown"]
    assert components["cinq-assoc-east-section-3-hong-lu:passives:0"]["passive"]["mode"] == "no_sin_requirement"
    active = ["cinq-assoc-east-section-3-hong-lu" if slug == "lcb-sinner-hong-lu" else slug for slug in analysis.PILOT_ACTIVE]
    support = ["devyat-assoc-north-section-3-sinclair" if slug == "lcb-sinner-sinclair" else slug for slug in analysis.PILOT_SUPPORT]
    report = analysis.analyze_team(active, support, analysis.PILOT_EGO, component_run=run,
                                   battle_context={"sin_stock": {"Pride": 2, "Wrath": 2, "Gluttony": 6}})
    assert report["structure"]["ego_equipment_status"] == "valid"
    parts = {r["source_component_key"]: r for r in report["catalog_components"]["components"]}
    assert parts[key]["passive_activation"] == "active"
    actions = [item for item in report["catalog_status_evidence"]["effects"] if
               item["effect"]["source_component_key"] == "devyat-assoc-north-section-3-sinclair:passives:2" and
               any(c["condition_type"] == "actor_selection" for c in item["effect"]["conditions"])]
    [observation] = actions
    action = observation["effect"]
    [actor] = observation["interaction"]["actor_projection"]
    assert actor["status"] == "conditional" and len(actor["candidate_ids"]) == 7 and actor["selected_ids"] == []
    assert action["recipient"] in {"enemy", "target"} and action["trigger"] == "on_hit"
    gate = next(c["condition_tree"] for c in action["conditions"] if c["condition_type"] == "source_condition_tree")
    assert evaluate_status_condition(gate, {"statuses_by_recipient": {"target": {"status:Burst": False}}}) is False
    assert evaluate_status_condition(gate, {"statuses_by_recipient": {"self": {"status:Burst": True}}}) is None


def test_faction_selector_requires_matching_active_ally_and_excludes_bearer():
    selector = source_ally_selection('all other "Le Noir" allied Identities')
    pool = [dict(unit_id=identifier, battle_role=role, relation="ally", factions=factions) for identifier, role, factions in [
        ("bearer", "active", ["Le Noir"]), ("other", "active", ["Le Noir"]), ("rouge", "active", ["Le Rouge"]),
        ("support", "support", ["Le Noir"]),
    ]]
    assert project_recipient_selection(selector, {"bearer_id": "bearer", "recipient_pool": pool}) == {
        "status": "resolved", "selected_ids": ["other"], "candidate_ids": ["other"]}


@pytest.mark.parametrize(("example", "definition"), [
    ("liu-assoc-burn-7", "status:Combustion"), ("kurokumo-lust-bleed", "status:Laceration"),
    ("molar-rosespanner-tremor", "status:Vibration"), ("heishou-rupture-chapter10", "status:Burst"),
    ("classic-sinking-no-key", "status:Sinking"), ("cinq-pierce-poise", "status:Breath"),
    ("alteration-shop-rodion-charge-tremor", "status:Charge"),
])
def test_deep_catalog_for_seven_archetypes_with_ego(deep_component_run, example, definition):
    run, _, catalog = deep_component_run
    active, support, included = published_roster(example)
    ego = next(e for e in catalog["entities"] if e["kind"] == "ego" and e["sinner"].lower().replace(" ", "_") in included
               and e["fields"]["risk_level"] == "ZAYIN")
    report = analysis.analyze_team(active, support, [{"source_slug": ego["source_slug"], "sinner": ego["sinner"]}], component_run=run)
    assert (report["structure"]["active_count"], report["structure"]["support_count"]) == (7, 5)
    assert report["structure"]["ego_equipment_status"] == "valid"
    matching = [item for item in report["catalog_status_evidence"]["effects"] if item["mechanic_definition_id"] == definition]
    assert matching and any(item["effect"]["effect_type"] in {"gain", "apply", "consume", "conditional_benefit"} for item in matching)
