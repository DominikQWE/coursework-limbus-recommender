"""Compare support effects and fielded reserves with their source evidence."""

from collections import Counter
import gzip
import json
import re

from bs4 import BeautifulSoup

from src.mechanics.poise_candidate_adapter import describe_poise_support_rule
from src.mechanics.skill_effect_candidates import CORE_STATUSES, skill_effects, status_links
from src.recommender import team_mechanical_analysis as analysis
from src.recommender.sin_resource_estimator import SINS
from src.recommender.support_team_selector import select_mechanical_supports
from src.recommender.team_sin_profile import sinner_name_key


CONTROL_RUN = analysis.INTERIM / "limbusdeck_control_evidence/run_20261124_catalog_integration"
SUPPORT_PATTERNS = (
    ("Burn", "Burn", "apply", None, "inflicts +1 Burn Count with the effects of their attack skills/coins"),
    ("Burn", "Burn", "apply", None, "Heads Hits, inflict +1 Burn Count"),
    ("Tremor", "Tremor", "gain", "count_delta", "gains +1 more Tremor Count from their Skill or Coin effects"),
    ("Charge", "Charge", "gain", "count_delta", "the said ally gains +2 Charge Count"),
    ("Charge", "Charge", "gain", "count_delta", "the ally gains +3 Charge Count"),
    ("Bleed", "Bleed", "apply", "potency_delta", "inflict +1 Bleed Count when inflicting Bleed Potency"),
    ("Sinking", "Tremor", "apply", "count_delta", "they inflict +1 Sinking Count when inflicting Tremor Count"),
)
TYPED_DAMAGE = re.compile(
    r"\bdeals? \+\d+% (?:damage (?:on Critical Hit )?using (Slash|Pierce|Blunt) Skills\b|(Slash|Pierce|Blunt) damage\b)",
    re.I,
)
DIRECT_POWER = re.compile(r"\ball(?:y|ies)\b[^.!?]{0,100}?\bgains? \+?\d+ (Clash Power|Coin Power)\b(?! Up\b)", re.I)
CORROBORATED_COUNT_CLAUSES = {
    "liu-assoc-south-section-5-hong-lu": ("Burn", "https://limbus-assistant.com/en/persona/0604/"),
    "district-20-yurodivy-ryoshu": ("Tremor", "https://blog.limbus.wiki/docs/identities/support_passive_list/"),
    "lobotomy-ego-in-the-name-of-love-and-hate-don-quixote": ("Charge", "https://limbuscompany.wiki.gg/wiki/Heal"),
}
REQUIREMENT_HEADER = re.compile(
    rf"(?P<sin>{'|'.join(SINS)})\s*[x×]\s*(?P<amount>[1-9][0-9]*)\s+"
    r"(?P<kind>Absolute Resonance|A-Reson\.?|A-Res\.?|Resonance|Res|Owned)\b", re.I,
)


def observe_passive_requirement(role, name, text):
    prefix = f"{role} {name} "
    if not name or not text or not text.casefold().startswith(prefix.casefold()):
        return None
    remaining = text[len(prefix):]
    match = REQUIREMENT_HEADER.match(remaining)
    if not match or REQUIREMENT_HEADER.search(remaining, match.end()):
        return None
    kind = match["kind"].lower()
    return {"sin": match["sin"].capitalize(), "amount": int(match["amount"]),
            "activation_type": "owned" if kind == "owned" else "absolute_res" if kind.startswith(("absolute", "a-")) else "res",
            "source_text": match[0], "status": "candidate"}


def _resource_gate(requirement, verified, active, stock):
    if requirement is None:
        return "unknown"
    kind, sin, amount = (requirement[key] for key in ("activation_type", "sin", "amount"))
    if verified and kind == "owned" and sin in stock:
        return analysis.evaluate_support_activation([{"sin": sin, "amount": amount}], kind, "single", stock)["status"]
    suppliers = sum(any(skill.get("sin") == sin for skill in row["skills"]) for row in active)
    if (kind == "owned" and suppliers) or (kind == "res" and suppliers >= amount):
        return "potential"
    return "unknown"


def _status_data(root):
    path = root / CONTROL_RUN / "status_definitions.json"
    return json.loads(path.read_bytes()) if path.is_file() else {"records": []}


def _identity_views(catalog, slugs, root):
    roster = {}
    for slug in slugs:
        entry, row = catalog.resolve(slug)
        roster[slug] = {"source_slug": slug, "id_code": row["id_code"], "name": entry["identity_name"],
                        "sinner": row["sinner"], "source_url": entry["source_url"]}
    registry = json.loads((root / analysis.IDENTITY_EVIDENCE).read_bytes())
    snapshots, reviews = analysis._identity_inputs(root, roster, registry)
    dictionary = _status_data(root)
    names = [status["name"] for status in dictionary["records"]]
    views = {}
    for slug, row in roster.items():
        snapshot = snapshots[slug]
        skills = [{"slot": skill["slot"], "name": skill.get("name"), "sin": skill.get("sin"),
                   "attack_type": skill.get("attack_type")} for skill in snapshot.get("skills", [])]
        effects = skill_effects(slug, snapshot, names)
        views[slug] = {**row, "skills": skills, "effects": effects,
                       "defense_skills": snapshot.get("defense_skills", []), "passives": snapshot.get("passives", []),
                       "source_issue": reviews[slug].get("source_issue"), "reviewed_fields": reviews[slug]["fields"]}
    return views, dictionary


def _coverage(views):
    rows = list(views)
    return {
        "sin_slots": dict(Counter(skill["sin"] for row in rows for skill in row["skills"] if skill["sin"])),
        "attack_slots": dict(Counter(skill["attack_type"] for row in rows for skill in row["skills"] if skill["attack_type"])),
        "status_sources": sorted({f"{effect.mechanic}:{effect.effect_type}"
                                  for row in rows for effect in row["effects"] if effect.effect_type in {"apply", "gain"}}),
        "unknown_skill_slots": 3 * len(rows) - sum(len(row["skills"]) for row in rows),
        "status": "candidate_observations",
    }


def _support_links(view, active, stock):
    results = []
    effects = [effect for row in active for effect in row["effects"]]
    attack_types = {skill["attack_type"] for row in active for skill in row["skills"]}
    for index, passive in enumerate(view["passives"]):
        if passive["type"] != "support":
            continue
        text = passive.get("text") or ""
        activation = view["reviewed_fields"].get(f"passives.{index}.effects.activation", {})
        excerpt = activation.get("local", {}).get("excerpt")
        verified_requirement = analysis._verified_uptie_value(activation) if excerpt and excerpt in text else None
        requirement = verified_requirement or observe_passive_requirement("Support", passive.get("name"), text)
        base = {"passive_name": passive.get("name"), "source_text": text, "source_url": view["source_url"],
                "source_component_key": f"{view['source_slug']}:passives:{index}", "activation": "unknown",
                "verification_status": "candidate", "applied_bonus": None, "resource_requirement": requirement,
                "resource_gate": _resource_gate(requirement, verified_requirement is not None, active, stock)}
        for mechanic, prerequisite, expected, field, clause in SUPPORT_PATTERNS:
            if clause.casefold() not in text.casefold():
                continue
            matches = [effect.to_dict() for effect in effects if prerequisite == effect.mechanic and effect.effect_type == expected
                       and (field is None or getattr(effect, field) is not None)]
            if matches:
                cross_check = CORROBORATED_COUNT_CLAUSES.get(view["source_slug"])
                results.append({**base, "category": "status", "mechanic": mechanic, "action": "count_support", "matches": matches,
                                "independent_source_url": cross_check[1] if cross_check and cross_check[0] == mechanic else None})
        poise = describe_poise_support_rule(passive.get("name"), text) if text else None
        if poise:
            unit = poise["required_gain_unit"]
            matches = [effect.to_dict() for effect in effects if effect.mechanic == "Poise" and effect.effect_type == "gain"
                       and (effect.count_delta if unit == "poise_count" else effect.potency_delta) is not None]
            if matches:
                results.append({**base, "category": "status", "mechanic": "Poise", "action": unit, "matches": matches})
        for power in sorted({match[1].title() for match in DIRECT_POWER.finditer(text)}):
            results.append({**base, "category": "universal", "mechanic": power, "action": "power_bonus",
                            "conditional_value": None, "matches": []})
        match = TYPED_DAMAGE.search(text)
        if not match or (attack := (match[1] or match[2]).title()) not in attack_types:
            continue
        path = f"passives.{index}.effects.slash_critical_damage_percent"
        field = view["reviewed_fields"].get(path, {})
        reviewed = analysis._verified_uptie_value(field) if field else None
        excerpt = field.get("local", {}).get("excerpt")
        verified = attack == "Slash" and reviewed is not None and excerpt and excerpt in text
        results.append({**base, "category": "universal", "mechanic": f"{attack} damage", "action": "damage_bonus",
                        "attack_type": attack, "matches": [row["source_slug"] for row in active
                                                           if any(skill["attack_type"] == attack for skill in row["skills"])],
                        "conditional_value": reviewed if verified else None, "value_unit": "percent" if verified else None,
                        "verification_status": "verified_effect" if verified else "candidate"})
    return results


def _character(row):
    return {key: row[key] for key in ("source_slug", "id_code", "name", "sinner", "source_url", "skills", "defense_skills", "source_issue")}


def _reserve_candidate(candidate, active, stock):
    links = _support_links(candidate, active, stock)
    return {"identity": _character(candidate), "support_links": links,
            "verified_links": [link for link in links if link["verification_status"] == "verified_effect" and link["resource_gate"] != "inactive"],
            "reserve": _coverage([candidate])}


def assess_supports(catalog, by_id, active_slugs, fallback_slugs, *, stock, root=analysis.ROOT, selected_slugs=None):
    active_keys = {sinner_name_key(catalog.resolve(slug)[1]["sinner"]) for slug in active_slugs}
    fallbacks = {sinner_name_key(catalog.resolve(slug)[1]["sinner"]): slug for slug in fallback_slugs}
    bench_candidates = {slug: catalog.resolve(slug)[1] for slug in by_id.values()
                        if sinner_name_key(catalog.resolve(slug)[1]["sinner"]) not in active_keys}
    views, dictionary = _identity_views(catalog, (*active_slugs, *bench_candidates), root)
    active = [views[slug] for slug in active_slugs]
    active_coverage = _coverage(active)
    groups = {sinner: {} for sinner in fallbacks}
    for slug, row in bench_candidates.items():
        candidate = _reserve_candidate(views[slug], active, stock)
        links, reserve = candidate["support_links"], candidate["reserve"]
        reserves_shared = set(reserve["status_sources"]) & set(active_coverage["status_sources"])
        reserve_sins = set(reserve["sin_slots"]) & set(active_coverage["sin_slots"])
        criteria = {
            "status": {link["mechanic"] for link in links if link["category"] == "status" and link["resource_gate"] != "inactive"},
            "universal": {link["mechanic"] for link in links if link["category"] == "universal" and link["resource_gate"] != "inactive"},
            "reserve": reserves_shared | {f"Sin:{sin}" for sin in reserve_sins},
        }
        groups[sinner_name_key(row["sinner"])][slug] = {**candidate, "criteria": {key: items for key, items in criteria.items() if items}}
    choice = select_mechanical_supports(groups, fallbacks)
    selected_by_sinner = {sinner_name_key(catalog.resolve(slug)[1]["sinner"]): slug for slug in selected_slugs or ()}
    support = []
    for sinner, selected in choice["selected"].items():
        slug = selected_by_sinner.get(sinner, selected["source_slug"])
        selected_data = groups[sinner][slug]
        support.append({key: value for key, value in selected_data.items() if key != "criteria"} | {
            "reason": selected["reason"] if slug == selected["source_slug"] else "team_mechanics",
            "baseline": _character(views[fallbacks[sinner]]),
            "alternatives": [_character(views[option]) for option in choice["alternatives"][sinner] if option != slug],
        })
    effects = {slug: views[slug]["effects"] for slug in active_slugs}
    return {"support": support, "links": status_links(effects), "active_coverage": active_coverage,
            "active_identities": [_character(row) for row in active],
            "status_dictionary": {"source_url": dictionary.get("source_url"), "count": len(dictionary["records"])},
            "effect_counts": {"with_trigger": sum(len(rows) for rows in effects.values()),
                              "with_known_trigger_and_candidate_conditions": sum(bool(effect.conditions) for rows in effects.values() for effect in rows)}}


def reserve_scenario(catalog, active, support, outgoing, incoming, *, root=analysis.ROOT):
    analysis._identity_roster(catalog, active, support)
    if len(outgoing) not in {1, 2} or len(outgoing) != len(incoming):
        raise ValueError("Choose one or two active and an equal number of reserve Identities")
    if len(set(outgoing)) != len(outgoing) or len(set(incoming)) != len(incoming) or (
        not set(outgoing) <= set(active) or not set(incoming) <= set(support)
    ):
        raise ValueError("Reserve scenario must use distinct members of the current roster")
    views, _ = _identity_views(catalog, (*active, *support), root)
    replacements = dict(zip(outgoing, incoming, strict=True))
    alternative = [replacements.get(slug, slug) for slug in active]
    before, after = (_coverage(views[slug] for slug in group) for group in (active, alternative))
    return {"mode": "analytical_after_loss", "before": before, "after": after,
            "departed": [_character(views[slug]) for slug in outgoing], "fielded": [_character(views[slug]) for slug in incoming],
            "fielded_combat_passives": {slug: [row.get("name") for row in views[slug]["passives"] if row["type"] == "combat"]
                                       for slug in incoming},
            "retained_status_sources": sorted(set(before["status_sources"]) & set(after["status_sources"])),
            "lost_status_sources": sorted(set(before["status_sources"]) - set(after["status_sources"])),
            "changed_sin_slots": analysis._field_changes(before["sin_slots"], after["sin_slots"]),
            "changed_attack_slots": analysis._field_changes(before["attack_slots"], after["attack_slots"])}


def compare_support_option(catalog, active, support, outgoing, incoming, *, stock, root=analysis.ROOT):
    if outgoing not in support or outgoing == incoming:
        raise ValueError("Choose a different Identity for a support slot")
    alternative = [incoming if slug == outgoing else slug for slug in support]
    analysis._identity_roster(catalog, active, support)
    analysis._identity_roster(catalog, active, alternative)
    views, _ = _identity_views(catalog, (*active, outgoing, incoming), root)
    actives = [views[slug] for slug in active]
    before, after = (_reserve_candidate(views[slug], actives, stock) for slug in (outgoing, incoming))
    return {"before": before, "after": after,
            "changed_sin_slots": analysis._field_changes(before["reserve"]["sin_slots"], after["reserve"]["sin_slots"]),
            "changed_attack_slots": analysis._field_changes(before["reserve"]["attack_slots"], after["reserve"]["attack_slots"])}


def control_builds(catalog, *, root=analysis.ROOT):
    path = root / CONTROL_RUN / "control_builds.json"
    if not path.is_file():
        return {"status": "unavailable", "controls": []}
    source = json.loads(path.read_bytes())
    index = path.parent / "html/recommended-parties.html.gz"
    archetypes = {}
    if index.is_file():
        listing = BeautifulSoup(gzip.decompress(index.read_bytes()), "html.parser")
        for link in listing.select('a[href^="/en/recommended-parties/"]'):
            archetypes[link["href"]] = [text for badge in link.select('[data-slot="badge"]')
                                          if (text := badge.get_text(" ", strip=True)) in CORE_STATUSES]
    slugs = {entry["source_slug"] for row in source["controls"] for role in row["roles"].values() for entry in role}
    available = set()
    for slug in slugs:
        try:
            catalog.resolve(slug)
        except analysis._IdentityUnavailable:
            continue
        available.add(slug)
    views, _ = _identity_views(catalog, sorted(available), root)
    for row in source["controls"]:
        row["source_archetypes"] = archetypes.get(f"/en/recommended-parties/{row['party_slug']}")
        primary = set()
        for role, members in row["roles"].items():
            for member in members:
                slug = member["source_slug"]
                member["local_id_code"] = views[slug]["id_code"] if slug in available else None
                if role != "Alternative Identities":
                    primary.add(slug)
        row["catalog_match"] = {"matched": len(primary & available), "total": len(primary)}
        scope = _coverage(views[slug] for slug in sorted(primary & available))
        scope["unknown_skill_slots"] += 3 * len(primary - available)
        row["observed_member_coverage"] = scope
    return {"status": "observed", **source}
