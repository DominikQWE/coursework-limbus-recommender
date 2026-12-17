"""Prepare and validate independent A/B sessions for the frozen №667 sample."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from collections import Counter
from datetime import date
from html import escape
from itertools import combinations
from pathlib import Path
from urllib.parse import urlsplit

from scripts.build_review_dataset_667 import OUTPUT as SOURCE
from scripts.build_review_dataset_667 import (
    ROOT, _attack_tag_coverage, _canon, _families, _json_bytes, _publish_review_files, _team_id,
)


OUTPUT = Path("data/evaluation/team_review_668/v1")
RUBRIC = "668-v1"
CARD_SHA = "0282e8c887aabdd964afda51d66aee06d16158e785ac2594a24466aab2040bba"
MANIFEST_SHA = "e1f176ab4bd557e0683309c2be30e9632671d25cd3aeeb12c90d8ebe6ac3acdf"
REVIEWERS = {"A": "reviewer_a", "B": "reviewer_b"}
CONTEXT = ("reviewer_id", "team_id", "packet_id", "packet_sha256", "rubric_version")
ENTRY = ("overall_rating", "confidence", "reason", "mechanical_interactions", "uncertainties", "evidence_refs", "reviewed_on")
DELIMITER = ";"
PROHIBITED_KEYS = {
    "team_score", "legacy_score", "team_rank", "legacy_baseline", "human_score", "expert_rating",
    "expert_rating_1_5", "predicted_human_score", "overall_rating", "family_id", "channel", "sampling_group", "seed",
}


def _hidden_keys(value) -> set[str]:
    if isinstance(value, dict):
        return PROHIBITED_KEYS.intersection(value).union(*(_hidden_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*map(_hidden_keys, value))
    return set()


def load_frozen() -> tuple[dict, dict]:
    files = []
    for name, expected in (("reviewer_cards.json", CARD_SHA), ("manifest.json", MANIFEST_SHA)):
        raw = (ROOT / SOURCE / name).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"SHA-256 mismatch for frozen №667 file: {name}")
        files.append(json.loads(raw))
    packet, manifest = files
    if manifest["reviewer_cards_sha256"] != CARD_SHA or manifest["packet_id"] != packet["packet_id"]:
        raise ValueError("Manifest and cards identify different source packets")
    if hidden := _hidden_keys(packet):
        raise ValueError(f"Reviewer packet contains reserved fields: {', '.join(sorted(hidden))}")
    return packet, manifest


def audit_packet(packet: dict, manifest: dict) -> dict:
    teams, cards = manifest["teams"], packet["cards"]
    by_id = {row["team_id"]: row for row in teams}
    card_ids = [row["team_id"] for row in cards]
    if set(by_id) != set(card_ids) or len(by_id) != len(card_ids) or len(by_id) != len(teams):
        raise ValueError("Duplicate or unmatched team IDs in frozen packet")
    for card in cards:
        roster = {role: card[role] for role in ("active", "support")}
        assignments = [{"assigned_sinner": item["sinner"], "slot": item["slot"], "ego_id": item["source_slug"]}
                       for item in card["ego"]]
        actual = _canon({"roster": roster, "ego": {"equipment": {"assignments": assignments}}})
        expected = by_id[card["team_id"]]["composition"]
        if _json_bytes(actual) != _json_bytes(expected) or _team_id(actual) != card["team_id"]:
            raise ValueError(f"Roster or E.G.O differs from frozen team: {card['team_id']}")

    groups = _families(teams)
    if (_json_bytes(groups) != _json_bytes(manifest["families"])
        or any(row["family_id"] != groups["family_by_team"][row["team_id"]] for row in teams)):
        raise ValueError("Recomputed families differ from the frozen assignments")
    roster_only = _families([{**row, "sampling_group": row["team_id"]} for row in teams])
    cross = []
    for left, right in combinations(teams, 2):
        if left["family_id"] == right["family_id"]:
            continue
        a, b = left["composition"], right["composition"]
        active = len(set(a["active_ids"]) & set(b["active_ids"]))
        all_ids = len(set(a["active_ids"] + a["support_ids"]) & set(b["active_ids"] + b["support_ids"]))
        shared_ego = len({item[2] for item in a["ego_assignments"]} & {item[2] for item in b["ego_assignments"]})
        cross.append((active, all_ids, shared_ego))
    links = {card["team_id"]: len(card["poise"]["potential_interactions"]) for card in cards}
    return {
        "rubric_version": RUBRIC, "packet_id": packet["packet_id"], "cards_sha256": CARD_SHA, "manifest_sha256": MANIFEST_SHA,
        "teams": len(teams), "families": len(groups["family_sizes"]), "family_sizes": groups["family_sizes"],
        "exact_duplicates": len(teams) - len({_team_id(row["composition"]) for row in teams}),
        "near_pairs": len(groups["near_pairs"]), "cross_family_pairs_checked": len(cross),
        "cross_family_near_pairs": sum(active >= 5 or all_ids >= 10 for active, all_ids, _ in cross),
        "cross_family_pairs_at_wider_4_active_or_9_any": sum(active >= 4 or all_ids >= 9 for active, all_ids, _ in cross),
        "max_shared_active_cross_family": max(row[0] for row in cross),
        "max_shared_identities_cross_family": max(row[1] for row in cross),
        "cross_family_pairs_with_shared_ego": sum(bool(row[2]) for row in cross),
        "same_groups_without_sampling_lineage": groups["family_by_team"] == roster_only["family_by_team"],
        "poise_parser": {"candidate_tag_team_count": _attack_tag_coverage(packet)["poise"],
                         "links_per_card_distribution": dict(Counter(links.values())),
                         "families_with_links": sorted({by_id[key]["family_id"] for key, count in links.items() if count}),
                         "teams_with_links": sum(bool(count) for count in links.values()),
                         "candidate_links": sum(item["verification_status"] == "candidate" for card in cards
                                                for item in card["poise"]["potential_interactions"])},
        "evidence_scope": {
            "teams_with_identity_field_reviews": sum(any(row["reviewed_fields"] for row in card["active"] + card["support"])
                                                    for card in cards),
            "fully_target_verified_identity_placements": sum(row["target_standard_verified"] for card in cards
                                                             for row in card["active"] + card["support"]),
            "ego_placements_with_verified_iv_fields": sum(bool(row["verified_threadspin_iv_fields"]) for card in cards
                                                          for row in card["ego"]),
            "ego_placements_with_candidate_cost": sum(row["catalog_resource_cost_status"] == "candidate" for card in cards
                                                      for row in card["ego"]),
            "ego_placements": sum(len(card["ego"]) for card in cards),
        },
    }


def _details(title: str, body: str) -> str:
    return f"<details><summary>{escape(title)}</summary>{body}</details>"


def _fields(item) -> str:
    return "<pre>" + escape(json.dumps(item, ensure_ascii=False, indent=2)) + "</pre>"


def _source_link(url: str) -> str:
    if urlsplit(url).scheme in {"https", "http"}:
        return f'<a href="{escape(url, quote=True)}">Джерело</a>'
    return escape(url)


def _identity(item: dict, description: dict) -> str:
    skills = []
    for skill in description.get("skills", []):
        title = " · ".join(str(skill[key]) for key in ("slot", "name", "sin", "attack_type") if skill[key] is not None)
        text = skill.get("effects_text") or "Опис ефекту відсутній у локальному знімку."
        tags = ", ".join(skill.get("tags") or [])
        source_tags = f"<br>Позначки джерела: {escape(tags)}" if tags else ""
        skills.append(f"<p><strong>{escape(title)}</strong><br>{escape(text)}{source_tags}</p>")
    context = {key: item[key] for key in ("target_standard_verified", "snapshot", "staging_sha256", "source_issue", "reviewed_fields")}
    return _details(item["name"] + " · " + item["sinner"],
                    f'<p>{_source_link(item["source_url"])} · опис: <code>{escape(description["status"])}</code></p>'
                    + "".join(skills)
                    + _details("Захисні навички та пасивки", _fields({
                        "defense_skills": description.get("defense_skills"), "passives": description.get("passives"),
                    })) + _details("Підтвердження, конфлікти та знімок", _fields(context)))


def _ego(item: dict, description: dict) -> str:
    title = " · ".join(item[key] for key in ("name", "sinner", "slot"))
    notes = {key: value for key, value in item.items() if key not in {"source_slug", "sinner", "slot", "name"}}
    return _details(title, f'<p>{_source_link(item["snapshot"]["source_url"])}</p>'
                    + _details("Локальний кандидатний опис", _fields(description))
                    + _details("Слот, докази Threadspin IV та ресурси", _fields(notes)))


def render_cards(packet: dict) -> str:
    html = [
        '<!doctype html><html lang="uk"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">',
        '<title>Картки 7+5+E.G.O · №668 v1</title>',
        '<style>body{font:16px/1.55 system-ui,sans-serif;max-width:72rem;margin:2rem auto;padding:0 1rem;color:#18212b;background:#fbfcfe}'
        'article{background:white;border:1px solid #d6dce4;border-radius:.55rem;padding:1rem 1.35rem;margin:1.15rem 0}'
        'pre{white-space:pre-wrap;overflow-wrap:anywhere;background:#f1f4f8;padding:.8rem}'
        'nav a{display:inline-block;margin:.14rem .5rem .14rem 0}a{color:#175a8a}summary{cursor:pointer;margin:.25rem 0}</style>',
        '<body><h1>Картки команд 7+5+E.G.O</h1>',
        '<p>Подання №668 v1 · Identity Level 65 / Uptie IV та E.G.O Threadspin IV — цільові стандарти.</p>',
        '<p>Знайдіть команду за <code>team_id</code> з бланка. Почніть зі складу, описів і умов активації. '
        'Статуси джерел пояснюють, наскільки висновок можна підтвердити. Наявність афінності S1–S3 сама по собі не встановлює оплату E.G.O. '
        'Доступність спорядження та Identity на акаунті поза межами оцінки.</p>',
        '<p>Автоматичний покажчик охоплює лише Nightly Stroll і Bestow. У всіх картках він у згорнутому розділі після основних фактів. '
        'За потреби використовуйте його для пошуку конкретного опису. Порожній покажчик залишає механічне питання відкритим.</p>',
        '<nav aria-label="Команди">',
    ]
    for card in packet["cards"]:
        key = escape(card["team_id"], quote=True)
        html.append(f'<a href="#{key}">{key}</a>')
    html.append("</nav>")
    html.append(_details("Джерела перевірки полів Identity", "<ul>" + "".join(
        f"<li>{escape(key)} · {_source_link(item['url'])} · {escape(item.get('notes', ''))}</li>"
        for key, item in packet["identity_evidence_sources"].items()
    ) + "</ul>"))
    for card in packet["cards"]:
        key = escape(card["team_id"], quote=True)
        html.append(f'<article id="{key}"><h2>{key}</h2>')
        for role, title in (("active", "Активні Identity"), ("support", "Identity підтримки")):
            html.append(f"<h3>{title}</h3>")
            html.extend(_identity(item, packet["identity_descriptions"][item["source_slug"]]) for item in card[role])
        html.append("<h3>E.G.O</h3>")
        html.extend(_ego(item, packet["ego_descriptions"][item["source_slug"]]) for item in card["ego"])
        html.append(_details("Support Passive та умови активації", _fields(card["support_passives"])))
        html.append(_details("Sin та невідомі умови", _fields(card["sin"]) + "<ul>" + "".join(
            f"<li>{escape(note)}</li>" for note in card["evidence_limits"]
        ) + "</ul>"))
        notes = card["poise"]["potential_interactions"]
        body = "".join(_details(note["passive_name"], _fields(note)) for note in notes)
        html.append(_details("Додатковий покажчик джерел Poise", body or "<p>У цьому вузькому пошуку записів немає.</p>"))
        html.append("</article>")
    return "\n".join(html + ["</body></html>\n"])


def template_bytes(packet: dict, reviewer: str) -> bytes:
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, CONTEXT + ENTRY, delimiter=DELIMITER)
    writer.writeheader()
    for card in packet["cards"]:
        writer.writerow({"reviewer_id": REVIEWERS[reviewer], "team_id": card["team_id"], "packet_id": packet["packet_id"],
                         "packet_sha256": CARD_SHA, "rubric_version": RUBRIC})
    return stream.getvalue().encode("utf-8-sig")


def _rating(value: str) -> str:
    if value in {"", "1", "2", "3", "4", "5", "insufficient_evidence"}:
        return value
    raise ValueError("overall_rating must be 1–5, insufficient_evidence or blank")


def read_submission(raw: bytes, manifest: dict, reviewer: str, *, complete: bool = False) -> tuple[dict, dict]:
    """Validate the session and return only explicit outcomes keyed by team ID."""
    stream = io.StringIO(raw.decode("utf-8-sig"), newline="")
    header = stream.readline()
    for delimiter in (DELIMITER, ","):
        if next(csv.reader([header], delimiter=delimiter), None) == list(CONTEXT + ENTRY):
            break
    else:
        raise ValueError("CSV must keep the exact №668 template headers (semicolon or comma)")
    reader = csv.reader(stream, delimiter=delimiter, strict=True)
    expected = {team["team_id"] for team in manifest["teams"]}
    seen = set()
    outcomes = {}
    counts = Counter(pending=0, draft=0, numeric=0, insufficient_evidence=0)
    errors = []
    for cells in reader:
        line = reader.line_num + 1
        try:
            row = dict(zip(CONTEXT + ENTRY, map(str.strip, cells), strict=True))
            team_id = row["team_id"]
            if team_id not in expected or team_id in seen:
                raise ValueError(f"Unknown or duplicate team_id: {team_id}")
            seen.add(team_id)
            if row["reviewer_id"] != REVIEWERS[reviewer]:
                raise ValueError("Reviewer does not match this session")
            if (row["packet_id"], row["packet_sha256"], row["rubric_version"]) != (manifest["packet_id"], CARD_SHA, RUBRIC):
                raise ValueError("Wrong packet, source fingerprint or rubric version")
            rating = _rating(row["overall_rating"])
            if not rating:
                counts["draft" if any(row[key] for key in ENTRY) else "pending"] += 1
                continue
            if row["confidence"] not in {"low", "medium", "high"} or not row["reason"]:
                raise ValueError("A result requires confidence (low/medium/high) and reason")
            required = ("uncertainties",) if rating == "insufficient_evidence" else ("mechanical_interactions", "evidence_refs")
            if missing := [key for key in required if not row[key]]:
                raise ValueError("Result requires: " + ", ".join(missing))
            if date.fromisoformat(row["reviewed_on"]).isoformat() != row["reviewed_on"]:
                raise ValueError("reviewed_on must be YYYY-MM-DD")
            outcomes[team_id] = int(rating) if rating != "insufficient_evidence" else rating
            counts["insufficient_evidence" if rating == "insufficient_evidence" else "numeric"] += 1
        except ValueError as error:
            errors.append(f"CSV line {line}: {error}")
    if missing_ids := expected.difference(seen):
        errors.append("Missing team IDs: " + ", ".join(sorted(missing_ids)))
    if complete and (unfinished := counts["pending"] + counts["draft"]):
        errors.append(f"{unfinished} teams lack an explicit result")
    if errors:
        raise ValueError("\n".join(errors))
    return {"reviewer_id": REVIEWERS[reviewer], **counts}, outcomes


def validate_submission(raw: bytes, manifest: dict, reviewer: str, *, complete: bool = False) -> dict:
    summary, _ = read_submission(raw, manifest, reviewer, complete=complete)
    return summary


def _archive(directory: Path, reviewer: str, raw: bytes) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / (REVIEWERS[reviewer] + ".csv")
    with target.open("xb") as stream:
        stream.write(raw)
    return target


def write_materials(directory: Path, packet: dict, manifest: dict) -> None:
    if directory.exists():
        raise FileExistsError(f"Frozen №668 output already exists: {directory}")
    output = {
        "reviewer_cards.html": render_cards(packet).encode("utf-8"),
        "reviewer_a.csv": template_bytes(packet, "A"), "reviewer_b.csv": template_bytes(packet, "B"),
        "coordinator_audit.json": _json_bytes(audit_packet(packet, manifest)),
    }
    _publish_review_files(directory, output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="command", required=True)
    prepare = modes.add_parser("prepare", help="Generate offline cards and two blank CSV templates")
    prepare.add_argument("--output", type=Path, default=ROOT / OUTPUT)
    for name in ("validate", "archive"):
        command = modes.add_parser(name)
        command.add_argument("--reviewer", choices=REVIEWERS, required=True)
        command.add_argument("--input", type=Path, required=True)
        if name == "archive":
            command.add_argument("--archive-dir", type=Path, required=True)
    args = parser.parse_args()
    try:
        packet, manifest = load_frozen()
        if args.command == "prepare":
            write_materials(args.output, packet, manifest)
            return
        raw = args.input.read_bytes()
        result = validate_submission(raw, manifest, args.reviewer, complete=args.command == "archive")
        if args.command == "archive":
            result["archived"] = str(_archive(args.archive_dir, args.reviewer, raw))
        print(json.dumps(result, ensure_ascii=False))
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
