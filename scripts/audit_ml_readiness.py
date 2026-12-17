"""Read local ML data and reconstruct historical split diagnostics without fitting models."""

from __future__ import annotations

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path, PurePosixPath
from xml.etree import ElementTree
from zipfile import ZipFile

import pandas as pd
from sklearn.model_selection import GroupKFold, KFold, train_test_split

from scripts.compare_identity_sources import normalize_name
from scripts.import_manual_source_based_queue import SHEET_CANDIDATES, find_xlsx
from src.recommender.ego_recommender import SINNER_KEYS
from src.recommender.ml_status_features import STATUSES, TAG_COLUMNS, build_ml_status_features, exact_tokens
from src.recommender.ml_team_features import build_ml_team_features
from src.recommender.sin_resource_estimator import SINS
from src.recommender.team_mechanical_analysis import (
    IDENTITY_MAPPING,
    IDENTITY_SEED,
    INTERIM,
    PLAYABILITY,
    ROOT,
    _load_identity_catalog,
)
from src.recommender.team_sin_profile import sinner_name_key


HUMAN = INTERIM / "human_annotated_teams.csv"
SOURCE = INTERIM / "source_based_recommended_teams.csv"
QUEUE = INTERIM / "expert_team_labeling_queue.csv"
PREDICTIONS = INTERIM / "few_shot_team_ranker_predictions.csv"
TIERS = INTERIM / "external_tier_validation_dataset.csv"
PILOT = INTERIM / "team_mechanical_analysis/pilot_665.json"
MEMBERS = (*[f"member_{i}_full_identity" for i in range(1, 6)], "member_6_optional")
SIN_KEYS = frozenset(name.casefold() for name in SINS)


def read_csv(path: Path) -> list[dict]:
    with (ROOT / path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _rating(value: str) -> float | None:
    try:
        score = float(value)
    except (ValueError, TypeError):
        return None
    return score if 1 <= score <= 5 else None


def _distribution(values) -> dict:
    return dict(sorted(Counter(values).items()))


def _source(path: Path) -> dict:
    absolute = ROOT / path
    return {"path": absolute.relative_to(ROOT).as_posix(), "sha256": hashlib.sha256(absolute.read_bytes()).hexdigest()}


def _workbook_queue(path: Path) -> tuple[str, list[dict]]:
    """Read the existing queue worksheet using its OpenXML parts."""
    with ZipFile(path) as archive:
        workbook = ElementTree.fromstring(archive.read("xl/workbook.xml"))
        relations = ElementTree.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        targets = {row.attrib["Id"]: row.attrib["Target"] for row in relations}
        sheets = {sheet.attrib["name"]: sheet for sheet in workbook.findall("./{*}sheets/{*}sheet")}
        name = next((name for name in SHEET_CANDIDATES if name in sheets), next(iter(sheets)))
        relation = next(value for key, value in sheets[name].attrib.items() if key.endswith("}id"))
        target = targets[relation]
        part = target.lstrip("/") if target.startswith("/") else (PurePosixPath("xl") / target).as_posix()
        worksheet = ElementTree.fromstring(archive.read(part))
        shared = []
        if "xl/sharedStrings.xml" in archive.namelist():
            strings = ElementTree.fromstring(archive.read("xl/sharedStrings.xml"))
            shared = ["".join(node.itertext()) for node in strings]

    cells = []
    for row in worksheet.findall("./{*}sheetData/{*}row"):
        values = {}
        for cell in row:
            col = cell.attrib["r"].rstrip("0123456789")
            value = cell.findtext("{*}v", "")
            if cell.get("t") == "s":
                value = shared[int(value)]
            elif cell.get("t") == "inlineStr":
                value = "".join(cell.find("{*}is").itertext())
            values[col] = value.strip()
        cells.append(values)
    headers, *body = cells
    return name, [{header: row.get(col, "") for col, header in headers.items() if header}
                  for row in body if any(row.values())]


def _team_audit(row: dict, names: dict, catalog, *, queue: bool = False) -> dict:
    id_code = row["team_id"]
    members = row["member_ids"].split(";") if queue else [row[column] for column in MEMBERS]
    keys, identities, unresolved = [], [], []
    for member in (value.strip() for value in members if value.strip()):
        matches = names.get(normalize_name(member), set()) if not queue else {member}.intersection(catalog.seed)
        if len(matches) == 1:
            identity_id = next(iter(matches))
            identities.append(identity_id)
            keys.append("id:" + identity_id)
        else:
            unresolved.append({"member": member, "seed_matches": sorted(matches)})
            keys.append("name:" + normalize_name(member))

    unique_seed = all(len(catalog.seed[key]) == 1 for key in identities)
    sinners = [sinner_name_key(catalog.seed[key][0]["sinner"]) for key in identities] if unique_seed else []
    valid_sinners = bool(sinners) and len(set(sinners)) == len(sinners) and all(sinner in SINNER_KEYS for sinner in sinners)
    return {
        "team_id": id_code, "core_size": len(keys), "core_key": tuple(sorted(keys)),
        "exact_seed_resolution": not unresolved and unique_seed and bool(keys),
        "target_mapped_ids": all(catalog.mapped_ids[key] == 1 for key in identities),
        "distinct_known_sinners": valid_sinners, "event_only_ids": sorted(set(identities) & catalog.event_only),
        "unresolved_members": unresolved, "identity_ids": identities,
    }


def _team_stats(teams: list[dict], catalog) -> dict:
    resolved = [team for team in teams if team["exact_seed_resolution"]]
    valid = [team for team in resolved if team["distinct_known_sinners"] and not team["event_only_ids"]]
    tagged = [
        set().union(*(exact_tokens(catalog.seed[key][0][column]) for key in team["identity_ids"] for column in TAG_COLUMNS))
        for team in valid
    ]
    multiplicities = Counter(team["core_key"] for team in teams)
    return {
        "active_core_sizes": _distribution(team["core_size"] for team in teams),
        "exact_seed_resolved": len(resolved), "valid_on_known_seed_rules": len(valid),
        "valid_and_uniquely_mapped": sum(team["target_mapped_ids"] for team in valid),
        "distinct_core_compositions": len(multiplicities),
        "duplicate_core_rows_beyond_first": len(teams) - len(multiplicities),
        "duplicate_core_groups": [sorted(team["team_id"] for team in teams if team["core_key"] == key)
                                  for key, count in sorted(multiplicities.items()) if count > 1],
        "teams_with_event_only_ids": [team["team_id"] for team in resolved if team["event_only_ids"]],
        "resolved_teams_with_sinner_violation": [team["team_id"] for team in resolved if not team["distinct_known_sinners"]],
        "unresolved_by_team": {team["team_id"]: team["unresolved_members"] for team in teams if team["unresolved_members"]},
        "tagged_team_counts": {status: sum(status in tokens for tokens in tagged) for status in STATUSES},
    }


def _similarity(teams: list[dict], shared_members: int, source_families: dict | None = None) -> dict:
    pairs = {"exact": [], "near": []}
    families = source_families or {}
    group_by_id = {team["team_id"]: frozenset((team["team_id"],)) for team in teams}
    if len(group_by_id) != len(teams):
        raise ValueError("Duplicate team_id in split audit")
    for first, second in combinations(teams, 2):
        a, b = first["team_id"], second["team_id"]
        left, right = first["core_key"], second["core_key"]
        if left == right:
            pairs["exact"].append((a, b))
        elif len(left) == len(right) and len(set(left) & set(right)) >= shared_members:
            pairs["near"].append((a, b))
        elif not families.get(a) or families[a] != families.get(b):
            continue
        merged = group_by_id[a] | group_by_id[b]
        for member in merged:
            group_by_id[member] = merged
    pairs["groups_by_size"] = _distribution(len(group) for group in set(group_by_id.values()))
    pairs["group_by_team"] = {team: min(group) for team, group in group_by_id.items()}
    return pairs


def _split_overlap(train: list[str], test: list[str], similarity: dict) -> dict:
    left, right = set(train), set(test)
    # Row IDs are distinct even when multiple rows represent the same composition.
    return {"train_rows": len(train), "test_rows": len(test),
            **{name + "_crossing": sorted((a, b) for a, b in similarity[name]
                                         if (a in left and b in right) or (b in left and a in right))
               for name in ("exact", "near")}}


def _historical_splits(rows: list[dict], teams: list[dict], seed: list[dict]) -> dict:
    from scripts.run_active_learning_simulation import get_labeled
    from scripts.train_few_shot_team_ranker import filter_labeled

    frame = pd.DataFrame(rows)
    few = filter_labeled(frame)["team_id"].tolist()
    active = get_labeled(frame)["team_id"].tolist()
    similarity = _similarity(teams, shared_members=5)
    if folds := min(5, len(few)) if len(few) >= 2 else None:
        cv = [
            _split_overlap([few[i] for i in train], [few[i] for i in test], similarity)
            for train, test in KFold(n_splits=folds, shuffle=True, random_state=42).split(few)
        ]
    else:
        cv = []
    holdout_stop = 10 + max(5, round(0.2 * len(active)))

    # Replay only sampled membership on today's seed, discarding the proxy target entirely.
    rng = random.Random(42)
    sampled = [rng.sample(range(len(seed)), 5) for _ in range(2500)]
    proxy = [{"team_id": str(i), "core_key": tuple(sorted(seed[j]["id_code"] for j in indices))}
             for i, indices in enumerate(sampled) if len({seed[j]["sinner"] for j in indices}) == 5]
    proxy_train, proxy_test = train_test_split([row["team_id"] for row in proxy], test_size=0.2, random_state=42)
    proxy_overlap = _split_overlap(proxy_train, proxy_test, _similarity(proxy, shared_members=4))
    return {
        "historical_folds_reconstructed_on_current_csv": cv,
        "few_shot_seed_holdout": _split_overlap(few[:10], few[10:15], similarity),
        "active_learning_seed_and_pool_vs_holdout": _split_overlap(
            active[:10] + active[holdout_stop:], active[10:holdout_stop], similarity,
        ),
        "proxy_membership_reconstructed_on_current_seed": proxy_overlap,
        "human_core_similarity": {name: similarity[name] for name in ("groups_by_size", "exact", "near")},
    }


def _legacy_feasibility(human: list[dict], teams: list[dict], catalog, seed: list[dict]) -> dict:
    """Check structural and feature eligibility, then form folds without a target fit."""
    frame = pd.DataFrame(seed)
    labels = {row["team_id"]: _rating(row["human_score"]) for row in human}
    families = {row["team_id"]: normalize_name(row["source_build_name"]) for row in human}
    valid_teams, problems = [], {}
    feature_names = []
    for team in teams:
        if (not team["exact_seed_resolution"] or not team["distinct_known_sinners"]
            or not team["target_mapped_ids"] or team["event_only_ids"] or labels[team["team_id"]] is None):
            continue
        ids = team["identity_ids"]
        if any(catalog.seed[key][0][f"skill_{slot}_sin"].strip().casefold() not in SIN_KEYS
               or catalog.seed[key][0][f"skill_{slot}_attack_type"].strip().casefold() not in {"slash", "pierce", "blunt"}
               for key in ids for slot in (1, 2, 3)):
            problems[team["team_id"]] = "unknown_or_invalid_attack_affinity_or_type"
            continue
        try:
            features = build_ml_team_features(frame, ids) | build_ml_status_features(frame, ids)
        except ValueError as error:
            problems[team["team_id"]] = str(error)
            continue
        feature_names = list(features)
        valid_teams.append(team)

    similarity = _similarity(valid_teams, shared_members=5, source_families=families)
    rows = [team["team_id"] for team in valid_teams]
    groups = [similarity["group_by_team"][row] for row in rows]
    n_splits = min(5, len(set(groups)))
    fold_summary = []
    if n_splits >= 2:
        for train, test in GroupKFold(n_splits=n_splits).split(rows, groups=groups):
            train_ids, test_ids = [rows[i] for i in train], [rows[i] for i in test]
            fold_summary.append({
                **_split_overlap(train_ids, test_ids, similarity),
                "train_groups": len({groups[i] for i in train}), "test_groups": len({groups[i] for i in test}),
                "training_low_rated_rows": sum(labels[key] <= 2 for key in train_ids),
                "test_low_rated_rows": sum(labels[key] <= 2 for key in test_ids),
            })
    return {
        "accepted_rows": len(rows), "nonconstant_feature_policy": "detect_variance_only_on_each_training_fold",
        "feature_names": feature_names, "rejected_feature_rows": problems,
        "groups_by_size": similarity["groups_by_size"], "folds": fold_summary,
        "exact_mapped_pairs": similarity["exact"], "near_mapped_pairs": similarity["near"],
    }


def _expert_matrix_probe(source: list[dict]) -> dict:
    from scripts.train_expert_labeled_ranker import build_feature_matrix, get_labeled_frame

    labeled, target = get_labeled_frame(pd.DataFrame(source))
    matrix = build_feature_matrix(labeled)
    return {"actual_input_status": "available", "target_column": target, "rows": len(labeled),
            "identical_human_score_in_feature_matrix": int(matrix["human_score"].eq(labeled["_target"]).sum())
            if "human_score" in matrix else 0,
            "metadata_columns_in_feature_matrix": [column for column in ("queue_id", "source_confidence_num",
                                                                         "aggregated_external_tier_score_num")
                                                   if column in matrix]}


def build_audit() -> dict:
    catalog = _load_identity_catalog(ROOT)
    seed = read_csv(IDENTITY_SEED)
    names = defaultdict(set)
    for row in seed:
        names[normalize_name(row["display_name"])].add(row["id_code"])
    for entries in catalog.mapping.values():
        for row in entries:
            if row["mapping_status"] == "mapped":
                names[normalize_name(row["identity_name"])].add(row["local_id_code"])

    human, source, queue, predictions, tiers = map(read_csv, (HUMAN, SOURCE, QUEUE, PREDICTIONS, TIERS))
    human_teams = [_team_audit(row, names, catalog) for row in human]
    queue_teams = [_team_audit(row, names, catalog, queue=True) for row in queue]
    book = find_xlsx()
    workbooks = []
    queue_by_id = {row["team_id"]: row for row in queue}
    for path in sorted((ROOT / "reports").glob("*queue*.xlsx")):
        sheet, rows = _workbook_queue(path)
        ratings_by_queue_id = {row["queue_id"]: _rating(row.get("expert_rating_1_5")) for row in rows if row.get("queue_id")}
        rated_legacy = [row["team_id"] for row in rows if row.get("team_id") in queue_by_id
                        and row.get("member_ids") == queue_by_id[row["team_id"]]["member_ids"]
                        and _rating(row.get("expert_rating_1_5")) is not None]
        workbooks.append({**_source(path), "sheet": sheet, "rows": len(rows),
                          "rated_rows": sum(_rating(row.get("expert_rating_1_5")) is not None for row in rows),
                          "selected_by_importer": path == book,
                          "rated_team_ids_matching_five_identity_queue": rated_legacy,
                          "csv_matching_ratings_by_queue_id": sum(
                              _rating(row["human_score"]) is not None
                              and _rating(row["human_score"]) == ratings_by_queue_id.get(row["queue_id"])
                              for row in human),
                          })

    pilot = json.loads((ROOT / PILOT).read_bytes())
    analyses = [row["analysis"] for row in pilot["candidates"]]
    target_groups = _similarity([{
        "team_id": "|".join(candidate["active_slugs"]), "core_key": tuple(sorted(candidate["active_slugs"])),
    } for candidate in pilot["candidates"]], shared_members=6)["groups_by_size"]
    pilot_ratings = sum(_rating(row.get("human_score")) is not None for row in pilot["candidates"])
    human_labels = [row for row in human if _rating(row["human_score"]) is not None]
    legacy = _legacy_feasibility(human, human_teams, catalog, seed)
    return {
        "status_7_plus_5_ego": "blocked",
        "status_historical_six_identity": "limited_experiment_only" if legacy["folds"] else "blocked",
        "input_files": [_source(path) for path in (HUMAN, SOURCE, QUEUE, PREDICTIONS, TIERS, PILOT,
                                                   IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY)],
        "human_annotated": {
            "rows": len(human), "rated_rows": len(human_labels), "unlabeled_rows": len(human) - len(human_labels),
            "source_csv_rows": len(source), "source_csv_byte_identical": (ROOT / HUMAN).read_bytes() == (ROOT / SOURCE).read_bytes(),
            "annotators": _distribution(row["annotator_id"] for row in human_labels),
            "rating_matches_expert_field": sum(_rating(row["human_score"]) == _rating(row["expert_rating_1_5"]) for row in human_labels),
            "scores": _distribution(row["human_score"] for row in human_labels),
            "bench_values_filled": sum(bool(row["member_7_bench"].strip()) for row in human),
            "source_types": _distribution(row["source_type"] for row in human),
            "profiles": _distribution(row["profile"] for row in human),
            "low_rated_valid_on_known_seed_rules": [team["team_id"] for team, row in zip(human_teams, human, strict=True)
                                                   if (_rating(row["human_score"]) in {1, 2} and team["exact_seed_resolution"]
                                                       and team["distinct_known_sinners"] and not team["event_only_ids"])],
            **_team_stats(human_teams, catalog),
        },
        "expert_queue": {"rows": len(queue), "rated_rows": sum(_rating(row["expert_rating_1_5"]) is not None for row in queue),
                         "profiles": _distribution(row["profile"] for row in queue), **_team_stats(queue_teams, catalog)},
        "workbooks": workbooks,
        "external_tiers": {item_type: {"rows": len(items), "weak_priors": sum(bool(row["aggregated_external_tier_score"]) for row in items),
                                      "human_scores": sum(_rating(row["human_score"]) is not None for row in items)}
                           for item_type in ("identity", "team")
                           for items in [[row for row in tiers if row["item_type"] == item_type]]},
        "predictions": {"rows": len(predictions), "populated": sum(bool(row["predicted_human_score"]) for row in predictions),
                        "matches_human_dataset_ids": [row["team_id"] for row in predictions] == [row["team_id"] for row in human]},
        "splits": _historical_splits(human, human_teams, seed),
        "expert_training_feature_probe": _expert_matrix_probe(source),
        "legacy_feature_and_fold_preflight": legacy,
        "pilot_665": {**pilot["counts"], "scored_as_human": pilot_ratings, "near_group_sizes": target_groups,
                      "shape_counts": _distribution(f'{row["structure"]["active_count"]}+{row["structure"]["support_count"]}+{len(row["ego"]["equipment"]["assignments"])} E.G.O'
                                                    for row in analyses),
                      "verified_poise_links": sum(row["poise"]["features"]["verified_potential_interactions"] for row in analyses),
                      "candidate_poise_links_per_team": _distribution(row["poise"]["features"]["candidate_potential_interactions"] for row in analyses),
                      "unknown_poise_pairs_per_team": _distribution(row["poise"]["features"]["unknown_interactions"] for row in analyses)},
    }


def target_review_preflight(packet: dict, manifest: dict) -> tuple[dict, dict]:
    """Re-analyze the frozen teams with the accepted catalog and no battle state."""
    from scripts.build_review_dataset_667 import _canon, _json_bytes
    from scripts.prepare_review_668 import audit_packet
    from src.recommender.catalog_team_comparison import team_capabilities
    from src.recommender.ml_team_features import TARGET_FEATURE_NAMES, build_target_team_features
    from src.recommender.team_mechanical_analysis import (
        CURRENT_COMPONENT_RUN, EGO_CATALOG, EGO_EVIDENCE, IDENTITY_EVIDENCE, SUPPORT_IMPORT,
        MechanicalSearchInputs, analyze_team,
    )

    audit = audit_packet(packet, manifest)
    if audit["cross_family_near_pairs"]:
        raise ValueError("Review families contain cross-family near duplicates")
    expected = {row["team_id"]: row["composition"] for row in manifest["teams"]}
    catalog = _load_identity_catalog(ROOT)
    inputs = MechanicalSearchInputs(ROOT, CURRENT_COMPONENT_RUN)
    tier_exceptions = {row["source_slug"]: row for row in inputs.staging["catalog"]["entities"]
                       if row["kind"] == "ego" and row["tier_exception"]}
    features, changed_identity, changed_ego, missing = {}, set(), set(), set()
    affected_cards = defaultdict(list)
    contexts = set()
    signatures = {}
    for card in packet["cards"]:
        team_id = card["team_id"]
        active, support = ([item["source_slug"] for item in card[role]] for role in ("active", "support"))
        ego = [{key: item[key] for key in ("sinner", "source_slug", "slot")} for item in card["ego"]]
        report = analyze_team(active, support, ego, root=ROOT, _catalog=catalog,
                              component_run=CURRENT_COMPONENT_RUN, include_team_mechanics=True, _search_inputs=inputs)
        if _json_bytes(_canon(report)) != _json_bytes(expected[team_id]):
            raise ValueError(f"Current catalog resolves a different composition for {team_id}")
        model = report["team_mechanics"]
        contexts.add(model["context_sha256"])
        missing.update(model["missing_entity_sources"])
        conflicts = tier_exceptions.keys() & {item["source_slug"] for item in ego}
        for slug in conflicts:
            affected_cards[slug].append(team_id)
        features[team_id] = build_target_team_features(model, team_capabilities(model), tier_conflicts=conflicts)
        whole = report["evidence"]["identities"]
        for item in card["active"] + card["support"]:
            slug = item["source_slug"]
            current = whole[slug]["source_snapshot"]
            if (item["snapshot"] or {}).get("sha256") != (current or {}).get("sha256"):
                changed_identity.add(slug)
        for item in card["ego"]:
            slug = item["source_slug"]
            current = report["ego"]["threadspin_evidence"][slug]["snapshot"]
            if item["snapshot"]["source_html_sha256"] != current["source_html_sha256"]:
                changed_ego.add(slug)
        signatures[_review_signature(active, support, ego)] = team_id

    kt5 = Path("defense_artifacts/tables/kt5_comparison_2026-12-14.json")
    runs = json.loads((ROOT / kt5).read_bytes())["runs"]
    candidates, winners = set(), []
    changed_picks = 0
    valid_picks = 0
    for run in runs:
        comparison = run["comparison"]
        choices = comparison["comparisons"]
        ids = [signatures.get(_review_signature(row["active"], row["support"], row["ego"])) for row in choices]
        candidates.update(team_id for team_id in ids if team_id)
        baseline, mechanical = (comparison[key] for key in ("baseline_index", "mechanical_index"))
        winners.append({"profile": run["profile"], "published_control": run["published_control"],
                        "baseline_team_id": ids[baseline], "mechanical_team_id": ids[mechanical]})
        changed_picks += choices[baseline]["active"] != choices[mechanical]["active"]
        valid_picks += sum(run[key]["structure"]["roster_status"] == "valid"
                           and run[key]["structure"]["ego_equipment_status"] == "valid"
                           for key in ("baseline", "mechanical"))

    return features, {
        "packet": {key: audit[key] for key in (
            "packet_id", "cards_sha256", "manifest_sha256", "teams", "families", "cross_family_near_pairs",
        )},
        "features": {"schema": "team_mechanics_v1", "names": TARGET_FEATURE_NAMES,
                     "matrix_sha256": hashlib.sha256(_json_bytes(features)).hexdigest(),
                     "unknown_by_feature": {key: sum(row[key] is None for row in features.values())
                                            for key in TARGET_FEATURE_NAMES},
                     "distinct_values_by_feature": {key: len({row[key] for row in features.values() if row[key] is not None})
                                                    for key in TARGET_FEATURE_NAMES},
                     "component_run": CURRENT_COMPONENT_RUN.as_posix(), "component_manifest_sha256": inputs.manifest,
                     "context_sha256": sorted(contexts), "missing_entity_sources": sorted(missing),
                     "changed_identity_snapshot_slugs": sorted(changed_identity),
                     "changed_ego_snapshot_slugs": sorted(changed_ego),
                     "review_card_ego_tier_exceptions": {
                         slug: {"teams": sorted(team_ids), "exception": tier_exceptions[slug]["tier_exception"],
                                "threadspin_iv_source": tier_exceptions[slug]["iv_component_source"]}
                         for slug, team_ids in sorted(affected_cards.items())
                     },
                     "sources": [_source(path) for path in (IDENTITY_SEED, IDENTITY_MAPPING, PLAYABILITY,
                                                            IDENTITY_EVIDENCE, EGO_EVIDENCE, EGO_CATALOG, SUPPORT_IMPORT,
                                                            inputs.definitions.path)]},
        "kt5": {"source": _source(kt5), "runs": len(runs), "valid_policy_picks": valid_picks,
                "changed_active_picks": changed_picks, "matching_candidate_team_ids": sorted(candidates),
                "matching_policy_choices": winners,
                "paired_choices_in_review_packet": sum(bool(row["baseline_team_id"] and row["mechanical_team_id"])
                                                       for row in winners)},
    }


def _review_signature(active, support, ego) -> tuple:
    return (tuple(sorted(active)), tuple(sorted(support)),
            tuple(sorted((sinner_name_key(row["sinner"]), row["slot"], row["source_slug"]) for row in ego)))


if __name__ == "__main__":
    print(json.dumps(build_audit(), ensure_ascii=False, indent=2, sort_keys=True))
