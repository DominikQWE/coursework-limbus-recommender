"""Run release controls against a locally started copy of the Builder."""

from __future__ import annotations

import argparse
import json
import platform
from time import perf_counter
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener
from pathlib import Path

from scripts.package_product import ROOT, MANIFEST, read_json, sha256, write_json


def verify_manifest() -> None:
    for filename, rows in (
        ("release_manifest.json", read_json(ROOT / "release_manifest.json")["files"]),
        (MANIFEST, read_json(ROOT / MANIFEST)),
    ):
        for row in rows:
            path = ROOT / row["path"]
            if not path.is_file() or sha256(path) != row["sha256"]:
                raise ValueError(f"{filename}: content unavailable or changed at {row['path']}")


def roster_ids(team, role):
    return [row["id_code"] for row in team["roster"][role]]


def verify_controls(base_url: str) -> dict:
    url = urlsplit(base_url)
    if url.scheme != "http" or url.hostname not in {"127.0.0.1", "localhost", "::1"} or url.username or url.path:
        raise ValueError("Use the origin of the local HTTP server")
    base_url = base_url.rstrip("/")
    local = build_opener(ProxyHandler({}))

    def endpoint(path, data=None):
        request = Request(base_url + path, data=json.dumps(data).encode("utf-8") if data is not None else None,
                          headers={"Content-Type": "application/json"} if data is not None else {})
        with local.open(request, timeout=40) as response:
            body = response.read()
            return json.loads(body) if "json" in response.headers.get_content_type() else body.decode("utf-8")

    if 'id="selection-policy"' not in endpoint("/builder") or ".roster-grid" not in endpoint("/builder/builder.css"):
        raise ValueError("Builder UI or stylesheet is unavailable")
    reference = read_json(ROOT / "control_scenarios.json")
    results = []
    for scenario in reference["scenarios"]:
        request = scenario["request"]
        started = perf_counter()
        team = endpoint("/builder/build", request)
        elapsed = perf_counter() - started
        model, search = team["team_mechanics"], team["mechanical_search"]
        structure, roster = team["structure"], team["roster"]
        assignments = team["ego"]["equipment"]["assignments"]
        equipment = [{"sinner": row["assigned_sinner"], "slot": row["slot"], "source_slug": row["ego_id"]}
                     for row in assignments]
        status = (
            model["schema_version"] == "team_mechanics_v1"
            and model["component_manifest_sha256"] == scenario["component_manifest_sha256"]
            and model["context_sha256"] == scenario["context_sha256"]
            and search["evaluated_candidates"] > 0
            and all(search[key] == expected for key, expected in scenario["indices"].items())
            and search["selected_index"] == scenario["indices"][f"{request['selection_policy']}_index"]
            and (structure["active_count"], structure["support_count"], structure["distinct_sinners"]) == (7, 5, 12)
            and len({row["sinner"] for members in roster.values() for row in members}) == 12
            and structure["ego_equipment_status"] == "valid"
            and len({(row["sinner"], row["slot"]) for row in equipment}) == len(equipment) > 0
            and all(row["status"] == "valid" for row in assignments)
            and roster_ids(team, "active") == scenario["active"] and roster_ids(team, "support") == scenario["support"]
            and set(request["fixed_identity_ids"]).issubset(roster_ids(team, "active"))
            and team["fixed_identity_ids"] == request["fixed_identity_ids"]
            and equipment == scenario["ego"]
            and team["identity_recommendations"] and team["passives"]["support"]
        )
        if not status:
            raise ValueError(f"Builder diverged from its frozen control: {request} ({scenario['fixed_control']})")
        results.append({"profile": scenario["profile"], "policy": request["selection_policy"],
                        "fixed_control": scenario["fixed_control"], "active": 7, "support": 5, "sinners": 12,
                        "ego": len(equipment), "fixed": request["fixed_identity_ids"],
                        "decision": search["reason"], "selected_index": search["selected_index"],
                        "evaluated_candidates": search["evaluated_candidates"], "seconds_http": round(elapsed, 3)})
        print(f"{scenario['profile']} / {request['selection_policy']} / {scenario['fixed_control'] or 'open'}: {elapsed:.2f} s")

    example = endpoint("/builder/build", {"example": True, "mechanical_ego": True})
    before = "blade_lineage_mentor_meursault"
    after = "dieci_assoc_south_section_4_director_meursault"
    identity = endpoint(f"/builder/identities/{before}")
    comparison = endpoint("/builder/compare", {
        "active_identity_ids": roster_ids(example, "active"), "support_identity_ids": roster_ids(example, "support"),
        "ego_selections": example["ego"]["requested_selections"], "outgoing_identity_id": before, "incoming_identity_id": after,
    })
    if (not identity["skills"] or not identity["passives"] or not identity["ego"]
            or comparison["replacement"]["after"]["id_code"] != after
            or comparison["roster"]["before"]["support"] != comparison["roster"]["after"]["support"]):
        raise ValueError("Identity card, passive, E.G.O. or replacement control failed")
    return {
        "environment": {"python": platform.python_version(), "system": platform.system(), "arch": platform.machine()},
        "release_manifest_sha256": sha256(ROOT / "release_manifest.json"),
        "evidence_manifest_sha256": sha256(ROOT / MANIFEST),
        "control_reference_sha256": reference["reference_sha256"],
        "ui": "passed", "identity_passives_ego_and_replacement": "passed", "runs": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="http://127.0.0.1:8000")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    verify_manifest()
    report = verify_controls(args.origin)
    if args.output:
        write_json(args.output, report)
    print(f"Passed {len(report['runs'])} release controls and the card/replacement checks.")


if __name__ == "__main__":
    main()
