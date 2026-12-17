"""Read-only projections of the existing catalog evidence for the builder UI."""

import hashlib
import json
from functools import lru_cache
import re
from urllib.parse import quote

from src.data_import.ego_threadspin_evidence import load_threadspin_iv_review
from src.recommender import team_mechanical_analysis as analysis
from src.recommender.ego_recommender import normalize_sin_name, parse_sin_resource_cost
from src.recommender.sin_resource_estimator import SINS
from src.recommender.support_team_evidence import observe_passive_requirement
from src.recommender.team_sin_profile import sinner_name_key


ASSET_REGISTRY = analysis.INTERIM / "visual_assets_registry.csv"
DEMO_RUN = analysis.INTERIM / "builder_demo/run_20261125_predefense"
EGO_SOURCE_PREFIX = "https://limbusdeck.com/en/database/egos/"
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
PORTRAIT_ROLES = {
    "identity": {"identity_illustration_candidate", "identity_portrait"},
    "ego": {"ego_illustration_candidate", "ego_portrait", "ego_icon"},
}
SKILL_FIELDS = ("sin", "attack_type", "base_power", "coin_power", "coin_count", "copies")


def demo_assets(entity_type, root, sources=None, *, only_key=None):
    root = root.resolve()
    run = root / DEMO_RUN
    registry = run / "assets.csv"
    if not registry.is_file():
        return {}
    files = {}
    for row in analysis._csv_rows(registry):
        key = row["entity_id"]
        if ((only_key is not None and key != only_key) or row["entity_type"] != entity_type
                or row["usage_status"] != "local_predefense_only"
                or row["availability"] != "downloaded" or not row["local_path"]):
            continue
        if sources is not None and (key not in sources or row["source_page_url"] != sources[key]["source_url"]):
            continue
        path = (root / row["local_path"]).resolve()
        cache = run / "cache/assets" / entity_type
        if (path.parent != cache or path.stem != key or path.suffix not in IMAGE_TYPES or not path.is_file()):
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]:
            files[key] = path
    return files


def local_portraits(roster, root=analysis.ROOT, *, entity_type="identity"):
    registry = root / ASSET_REGISTRY
    if not roster:
        return {}
    demo = demo_assets(entity_type, root, roster)
    if not registry.is_file():
        return demo
    portraits = {}
    root = root.resolve()
    for row in analysis._csv_rows(registry):
        if (row["entity_type"] != entity_type or row["entity_key"] not in roster or not row["local_path"]
                or row["asset_role_candidate"] not in PORTRAIT_ROLES[entity_type]
                or row["usage_rights_status"] not in {"permitted", "licensed", "approved"}
                or row["review_status"] not in {"verified", "approved"}):
            continue
        identity = roster[row["entity_key"]]
        path = (root / row["local_path"]).resolve()
        if (not identity["source_url"] or not path.is_relative_to(root) or path.suffix.lower() not in IMAGE_TYPES
                or row["source_page_url"] != identity["source_url"] or not row["sha256"] or not path.is_file()):
            continue
        if hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"]:
            portraits.setdefault(row["entity_key"], path)
    return {**demo, **portraits}


def ego_portrait_urls(sources, root=analysis.ROOT):
    portraits = local_portraits(sources, root, entity_type="ego")
    return {slug: f"/builder/ego-portraits/{quote(slug, safe='')}" for slug in portraits}


@lru_cache(maxsize=4)
def _read_demo_review(path, modification_time):
    return json.loads(path.read_bytes())


def demo_review(kind, slug, source_url, sha256, root):
    path = root / DEMO_RUN / "field_review.json"
    if not sha256 or not path.is_file():
        return {}
    report = _read_demo_review(path, path.stat().st_mtime_ns)[kind].get(slug, {})
    if report.get("primary_sha256") != sha256 or report.get("primary_url") != source_url:
        return {}
    return report


def _field(value, evidence):
    if evidence.get("status") == "verified_target":
        scope = evidence["scope"]
        standards = {"level": ("identity_level",), "uptie": ("identity_uptie",),
                     "level_uptie": ("identity_level", "identity_uptie")}.get(scope, ())
        observations = [row["value"] for row in evidence["evidence"]
                        if standards and all(row.get(key) == analysis.IDENTITY_TARGET[key] for key in standards)]
        target = evidence.get("target_value")
        if target is not None and observations and all(item == target for item in observations):
            return {"value": target, "status": "verified"}
    if evidence.get("status") == "conflict":
        return {"value": value, "status": "conflict"}
    return {"value": value, "status": "candidate" if value not in (None, "") else "unknown"}


def _reviewed_field(value, evidence, observation):
    field = _field(value, evidence)
    if observation.get("status") == "conflict":
        return {"value": None, "status": "conflict", "observation": observation}
    if field["status"] == "candidate" and observation.get("status") == "confirmed":
        field["status"] = "confirmed"
    return field


def _tag_labels(tags):
    return list(dict.fromkeys(tag.partition(" (")[0] for tag in tags if isinstance(tag, str) and tag))


def card_summaries(roster, snapshots, evidence):
    portraits = local_portraits(roster)
    summaries = {}
    for slug, identity in roster.items():
        skills = snapshots[slug].get("skills") or []
        fields = evidence[slug]["fields"]
        summaries[slug] = {
            "portrait_url": f"/builder/portraits/{identity['id_code']}" if slug in portraits else None,
            "status_tags": _tag_labels(tag for skill in skills for tag in skill.get("tags", [])),
            "defense_skills": [{"name": row["name"], "type": values.get("attack_type"), "sin": values.get("sin")}
                               for row in snapshots[slug].get("defense_skills", []) if (values := _defense_values(row))],
            "skills": [{"slot": skill["slot"], "name": skill.get("name"),
                        "sin": normalize_sin_name(_field(skill.get("sin"), fields.get(f"skills.{index}.sin", {}))["value"]) or None,
                        "attack_type": _field(skill.get("attack_type"), fields.get(f"skills.{index}.attack_type", {}))["value"]}
                       for index, skill in enumerate(skills)],
        }
    return summaries


def _defense_values(skill):
    text = skill.get("text") or ""
    name = re.escape(skill.get("name") or "")
    match = re.match(rf"^(?P<sin>{'|'.join(SINS)})?\s*{name}\s+(?P<kind>[\w ]+?)\s+Base Power\s+(?P<base>\d+)"
                     r"(?:\s+Coin\s*[×x]\s*(?P<count>\d+)\s*(?P<power>[+-]\s*\d+))?", text)
    if not match:
        return {}
    return {"sin": match["sin"], "attack_type": match["kind"], **{
        field: int(match[key].replace(" ", "")) for field, key in
        (("base_power", "base"), ("coin_count", "count"), ("coin_power", "power")) if match[key] is not None
    }}


def _related_ego(sinner, root):
    items = []
    sources = {}
    for row in analysis._csv_rows(root / analysis.INTERIM / "ego_seed.csv"):
        if sinner_name_key(row["sinner"]) != sinner_name_key(sinner):
            continue
        url = row["source_url"]
        slug = url.removeprefix(EGO_SOURCE_PREFIX)
        observed = None
        verified_fields = []
        if url.startswith(EGO_SOURCE_PREFIX) and slug:
            sources[slug] = {"source_url": url}
        if re.fullmatch(r"[a-z0-9-]+", slug):
            try:
                evidence = load_threadspin_iv_review(root / analysis.EGO_EVIDENCE,
                                                     catalog_path=root / analysis.EGO_CATALOG, source_slug=slug)["records"][slug]
                observed = evidence["staging"]["parsed"]
                verified_fields = list(evidence["verified_iv_fields"])
            except (FileNotFoundError, ValueError):
                pass
        items.append({"name": row["ego_name"], "grade": row["ego_slot"], "source_url": url, "source_slug": slug,
                      "sin_cost": {sin: value for sin, value in parse_sin_resource_cost(row["sin_resource_cost"]).items() if value > 0},
                      "verified_fields": verified_fields, "components": observed and {
                          key: observed.get(key) for key in ("awakening", "corrosion", "alternative_skills", "passive")
                      }})
    portraits = ego_portrait_urls(sources, root)
    for item in items:
        item["portrait_url"] = portraits.get(item["source_slug"])
    return sorted(items, key=lambda item: item["name"])


def identity_details(identity, snapshot, evidence, portrait, root=analysis.ROOT):
    fields = evidence["fields"]
    crosscheck = demo_review("identity", identity["source_slug"], identity["source_url"], evidence.get("staging_sha256"), root)
    reviewed = crosscheck.get("fields", {})
    skills = []
    for group in ("skills", "defense_skills"):
        for index, row in enumerate(snapshot.get(group) or []):
            path = f"{group}.{index}"
            values = row if group == "skills" else _defense_values(row)
            text_review = reviewed.get(f"{path}.effects_text", {})
            effects = row.get("effects_text", row.get("text")) or text_review.get("recovered")
            skills.append({"slot": row.get("slot"), "kind": "attack" if group == "skills" else "defense_or_alternate",
                           "name": row.get("name"), "name_status": reviewed.get(f"{path}.name", {}).get("status"),
                           "effects_text": effects, "effects_status": text_review.get("status"),
                           "effect_excerpt": reviewed.get(f"{path}.effect_clause", {}).get("primary"),
                           "fields": {key: _reviewed_field(values.get(key), fields.get(f"{path}.{key}", {}),
                                                          reviewed.get(f"{path}.{key}", {})) for key in SKILL_FIELDS}})
    passives = []
    for index, passive in enumerate(snapshot.get("passives") or []):
        path = f"passives.{index}.effects.activation"
        review = fields.get(path, {})
        text = passive.get("text") or ""
        excerpt = review.get("local", {}).get("excerpt")
        verified = analysis._verified_uptie_value(review) if excerpt and excerpt in text else None
        candidate = observe_passive_requirement(passive["type"].capitalize(), passive.get("name"), text)
        passives.append({**passive, "source_component_key": f"{identity['source_slug']}:passives:{index}",
                         "name_status": reviewed.get(f"passives.{index}.name", {}).get("status"),
                         "requirement": _reviewed_field(candidate, review if verified else {}, reviewed.get(path, {}))})
    meta = snapshot.get("meta_description") or ""
    hp = re.search(r"\bHP (\d+)\b", meta)
    speed = re.search(r"\bspeed (\d+)[–-](\d+)\b", meta)
    stats = {"hp": int(hp[1]) if hp else None, "speed_min": int(speed[1]) if speed else None,
             "speed_max": int(speed[2]) if speed else None, "defense_level": None}
    verified_tags = _tag_labels(tag for key, value in fields.items() if key.endswith(".tags")
                                 for tag in (analysis._verified_uptie_value(value) or []))
    return {"identity": identity, "portrait_url": portrait, "evidence_status": evidence["status"],
            "snapshot": evidence.get("source_snapshot"), "source_issue": evidence.get("source_issue"),
            "independent_source_url": crosscheck.get("independent_url"),
            "official_reference": crosscheck.get("official_reference"),
            "stats": {key: _field(value, fields.get(key, {})) for key, value in stats.items()},
            "skills": skills, "passives": passives, "verified_status_tags": verified_tags,
            "candidate_status_tags": _tag_labels(tag for skill in snapshot.get("skills", []) for tag in skill.get("tags", [])),
            "ego": _related_ego(identity["sinner"], root)}
