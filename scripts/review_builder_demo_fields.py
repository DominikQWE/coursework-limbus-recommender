"""Compare pinned LimbusDeck fields with explicit tier panels on wiki.gg."""

from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import csv
import json
import re
import unicodedata

from bs4 import BeautifulSoup

from api.builder_details import _defense_values
from scripts.collect_builder_demo_sources import RUN
from src.data_import.limbusdeck_ego_parser import parse_ego_html
from src.data_import.limbusdeck_parser import _skill, _text, _unwrap_view_source
from src.recommender import team_mechanical_analysis as analysis
from src.recommender.sin_resource_estimator import SINS
from src.recommender.support_team_evidence import observe_passive_requirement


ATTACKS = ("Slash", "Pierce", "Blunt")
SKILL_FIELDS = ("name", "sin", "attack_type", "base_power", "coin_power", "coin_count", "copies")
DEFENSE_TYPES = {"SkillGuard.png": "Guard", "Guard.png": "Guard", "SkillEvade.png": "Evade", "Evade.png": "Evade",
                 "SkillCounter.png": "Counter", "Counter.png": "Counter"}
UPTIE = "wiki.gg Uptie IV"
THREADSPIN = "wiki.gg Threadspin IV"
EGO_RUN = json.loads((analysis.ROOT / analysis.EGO_EVIDENCE).read_bytes())["staging_run"]
OFFICIAL = {
    "ego/4th-match-flame-ryoshu": {
        "url": "https://www.youtube.com/watch?v=G3Pi7V_-DH0",
        "label": "Project Moon · анонс Threadspin V для 4th Match Flame Ryōshū",
    },
    "identity/blade-of-the-house-of-spiders-ryoshu": {
        "url": "https://www.youtube.com/watch?v=G3Pi7V_-DH0",
        "label": "Project Moon · офіційне представлення Identity",
    },
}
IDENTITY_CLAUSES = {
    "Blade Lineage Mentor Meursault": (1, "[On Use] Gain +2 Poise Count"),
    "The Manager of La Manchaland Don Quixote": (1, "[On Hit] Inflict 2 Bleed"),
    "Liu Assoc. South Section 4 Director Rodion": (1, "[On Hit] Inflict 1 Burn"),
}
EGO_CLAUSES = {
    "Representation Emitter Faust": "[Attack End] Heal 12 SP for 4 allies with the least SP",
}


def normalized(value):
    if not isinstance(value, str):
        return value
    value = unicodedata.normalize("NFKD", value.casefold()).replace("’", "'")
    return " ".join(re.sub(r"[^\w\s']", "", value.replace("−", "-")).split())


def read_checked(path, expected_hash):
    content = path.read_bytes()
    if sha256(content).hexdigest() != expected_hash:
        raise ValueError(f"Snapshot hash mismatch: {path}")
    return content


def judgement(primary, independent=None, scope=None, *, comparable=True):
    if primary is None or primary == "" or primary == {}:
        status = "unknown"
    elif independent is None or not comparable:
        status = "candidate"
    else:
        status = "confirmed" if normalized(primary) == normalized(independent) else "conflict"
    return {"status": status, "primary": primary, "independent": independent, "scope": scope}


def text_status(value):
    return {"status": "candidate" if value else "unknown", "scope": "LimbusDeck"}


def matching_clause(primary, panels, name, excerpt):
    def fold(text):
        return " ".join(unicodedata.normalize("NFKC", text).casefold().split())

    if fold(excerpt) not in fold(primary or ""):
        return False
    for panel in panels:
        for heading in panel.select(".skillgrad-font"):
            if normalized(_text(heading)) != normalized(name) or not heading.find_parent("td"):
                continue
            stripped = BeautifulSoup(str(heading.find_parent("td")), "html.parser")
            for tooltip in stripped.select(".tooltip-contents"):
                tooltip.decompose()
            if fold(excerpt) in fold(_text(stripped)):
                return True
    return False


def signed_int(text):
    value = re.sub(r"\s+", "", text.replace("−", "-"))
    return int(value) if re.fullmatch(r"[+-]?\d+", value) else None


def skill_numbers(heading, *, defense=False):
    info = heading.find_parent("td")
    powers = info.find_previous_sibling("td") if info else None
    if not powers or not powers.select_one(".skillIcon"):
        return {}
    sin = next((name for name in SINS if powers.select_one(f'.skillIcon img[alt^="{name}"]')), None)
    numbers = [signed_int(_text(tag)) for tag in powers.find_all("b", recursive=False)]
    # Only count the coin row before the named skill and ignore the effect icons below it.
    icons = []
    for tag in info.find_all(["img", "div"]):
        if tag is heading:
            break
        if tag.name == "img":
            icons.append(tag.get("alt", ""))
    count = sum(bool(re.fullmatch(r"Coin(?: - [^.]*)?\.png", icon)) for icon in icons)
    if defense:
        attack = next((value for alt, value in DEFENSE_TYPES.items() if info.find("img", alt=alt)), None)
    else:
        attack = next((name for name in ATTACKS if powers.find("img", alt=f"{name}.png")), None)
    copies = re.search(r"\bAmt\.\s*[×x]\s*(\d+)", _text(info))
    return {"name": _text(heading), "sin": sin, "attack_type": attack,
            "base_power": numbers[0] if len(numbers) == 2 else None,
            "coin_power": numbers[1] if len(numbers) == 2 else None,
            "coin_count": count or None, "copies": int(copies[1]) if copies else None,
            "unbreakable_coin": "Coin - Unbreakable.png" in icons if count else None}


def matched_skill(panels, name, *, defense=False):
    records = [skill_numbers(heading, defense=defense) for panel in panels
               for heading in panel.select(".skillgrad-font") if normalized(_text(heading)) == normalized(name)]
    records = [row for row in records if row]
    return records[0] if records and all(row == records[0] for row in records) else {}


def recover_effects(snapshot, html):
    doc = BeautifulSoup(_unwrap_view_source(html.decode("utf-8-sig")), "html.parser")
    missing = {(row["slot"], row["name"]) for row in snapshot["skills"] if not row.get("effects_text")}
    recovered = {}
    for article in doc.select("article"):
        header = _text(article.find("h3"))
        if not any(name == header for _, name in missing):
            continue
        skill = _skill(article)
        if not skill or (skill["slot"], skill["name"]) not in missing:
            continue
        blocks = article.find("div", recursive=False).find_all("div", recursive=False)
        # Some cards have no badge row. The effect block is then the third block.
        if len(blocks) == 3 and not blocks[2].select('[data-slot="badge"]') and _text(blocks[2]):
            recovered[skill["slot"]] = _text(blocks[2])
    return recovered


def wiki_passives(doc, role, name):
    output = []
    for tier in doc.select('[id="mw-customcollapsible-ut4"]'):
        previous = tier.find_previous_sibling()
        if _text(previous) not in ({"Support Passive", "Support Passives"} if role == "support"
                                   else {"Combat Passive", "Combat Passives"}):
            continue
        for heading in tier.select(".skillgrad-font"):
            if normalized(_text(heading)) != normalized(name):
                continue
            activation = {}
            parent = heading.parent
            for sibling in parent.next_siblings:
                if getattr(sibling, "name", None) == "br":
                    break
                if getattr(sibling, "name", None) == "img":
                    match = re.fullmatch(r"LcbSin(\w+)\.png", sibling.get("alt", ""))
                    if match and match[1] in SINS:
                        activation.setdefault("sin", set()).add(match[1])
                if getattr(sibling, "name", None) == "span":
                    match = re.fullmatch(r"(\d+)\s*(Owned|Res(?:onance)?\.?)", _text(sibling), re.I)
                    if match:
                        activation.setdefault("gate", set()).add((int(match[1]), "owned" if match[2].lower() == "owned" else "res"))
            requirement = None
            if len(activation.get("sin", [])) == len(activation.get("gate", [])) == 1:
                amount, kind = next(iter(activation["gate"]))
                requirement = {"sin": next(iter(activation["sin"])), "amount": amount, "activation_type": kind}
            output.append((_text(heading), requirement))
    return output[0] if len(output) == 1 else (None, None)


def identity_fields(snapshot, html, doc):
    record = {}
    recovered = recover_effects(snapshot, html) if any(not row.get("effects_text") for row in snapshot["skills"]) else {}
    for index, skill in enumerate(snapshot["skills"]):
        path = f"skills.{index}"
        panels = doc.select(f'article[id^="Skill_{skill["slot"]}-"] [id="mw-customcollapsible-ut4"]')
        observed = matched_skill(panels, skill["name"])
        for name in SKILL_FIELDS:
            record[f"{path}.{name}"] = judgement(skill.get(name), observed.get(name), UPTIE)
        record[f"{path}.effects_text"] = text_status(skill.get("effects_text"))
        if skill["slot"] in recovered:
            record[f"{path}.effects_text"] = {"status": "candidate", "scope": "LimbusDeck HTML", "recovered": recovered[skill["slot"]]}
        target_slot, excerpt = IDENTITY_CLAUSES.get(snapshot["identity_name"], (None, None))
        if skill["slot"] == target_slot and matching_clause(skill["effects_text"], panels, skill["name"], excerpt):
            record[f"{path}.effect_clause"] = judgement(excerpt, excerpt, UPTIE)
    defense = doc.select('article[id^="Defense"] [id="mw-customcollapsible-ut4"]')
    for index, skill in enumerate(snapshot["defense_skills"]):
        path = f"defense_skills.{index}"
        values = _defense_values(skill)
        raw_type = values.get("attack_type", "")
        observed = matched_skill(defense, skill["name"], defense=True)
        for name in SKILL_FIELDS:
            if name != "copies":
                primary = skill["name"] if name == "name" else values.get(name)
                other = observed.get(name)
                # A physical damage type is distinct from the Counter category.
                if name == "attack_type" and raw_type not in DEFENSE_TYPES.values():
                    other = None
                record[f"{path}.{name}"] = judgement(primary, other, UPTIE)
        record[f"{path}.effects_text"] = text_status(skill.get("text"))
    for index, passive in enumerate(snapshot["passives"]):
        path = f"passives.{index}"
        name, gate = wiki_passives(doc, passive["type"], passive["name"])
        req = observe_passive_requirement(passive["type"].capitalize(), passive["name"], passive["text"])
        primary = {key: req[key] for key in ("sin", "amount", "activation_type")} if req else None
        record[f"{path}.name"] = judgement(passive["name"], name, UPTIE)
        record[f"{path}.activation"] = judgement(primary, gate, UPTIE)
        record[f"{path}.text"] = text_status(passive["text"])
    return record


def wiki_costs(doc):
    label = doc.find("td", string=lambda value: value and value.strip() == "E.G.O Resources")
    if not label or not (cell := label.find_next_sibling("td")):
        return None
    costs = {}
    for image in cell.find_all("img"):
        sin = re.fullmatch(r"LcbSin(\w+)\.png", image.get("alt", ""))
        amount = re.match(r"\s*[×x]\s*(\d+)", str(image.next_sibling))
        if not sin or not amount or sin[1] not in SINS or sin[1].lower() in costs:
            return None
        costs[sin[1].lower()] = int(amount[1])
    return costs or None


def ego_fields(parsed, doc):
    tier_v = bool(doc.select_one('article[id^="V-"]'))
    tier = doc.select_one('article[id^="IV-"]')
    tier_scope = "wiki.gg картка E.G.O."
    record = {"name": judgement(parsed["display_name"], _text(doc.find("h1")) or None, tier_scope),
              "resource_cost": judgement(parsed["resource_cost"], wiki_costs(doc), tier_scope, comparable=not tier_v)}
    headings = tier.select(".skillgrad-font") if tier else []
    # Awakening and Corrosion appear as the first two battle skill tables inside the IV panel.
    skills = [value for heading in headings if (value := skill_numbers(heading))]
    for index, component in enumerate(("awakening", "corrosion")):
        primary = parsed.get(component) or {}
        name = primary.get("name")
        if component == "corrosion" and primary.get("extraction_status") == "absent_in_source" and len(skills) == 1:
            record["corrosion.present"] = judgement(False, False, THREADSPIN)
            continue
        observed = skills[index] if index < len(skills) and name and normalized(skills[index]["name"]) == normalized(name) else {}
        record[f"{component}.name"] = judgement(name, observed.get("name"), THREADSPIN)
        numeric = primary.get("numeric") or {}
        for field in ("base_power", "coin_power", "coin_count"):
            record[f"{component}.{field}"] = judgement(numeric.get(field), observed.get(field), THREADSPIN)
        text = primary.get("description_raw")
        for field, choices in (("sin", SINS), ("attack_type", ATTACKS)):
            if text and name:
                header = text.partition(name)[2].split("Base Power", 1)[0]
                primary_value = next((item for item in choices if re.search(rf"\b{item}\b", header)), None)
            else:
                primary_value = None
            record[f"{component}.{field}"] = judgement(primary_value, observed.get(field), THREADSPIN)
        if text and "Unbreakable Coin" in text and observed.get("unbreakable_coin") is False:
            record[f"{component}.description_raw"] = {
                "status": "conflict", "scope": THREADSPIN,
                "primary": "Unbreakable Coin показано в описі",
                "independent": "У заголовку Threadspin IV звичайна монета",
            }
        else:
            record[f"{component}.description_raw"] = text_status(text)
        excerpt = EGO_CLAUSES.get(parsed["display_name"])
        if component == "awakening" and tier and excerpt and matching_clause(text, [tier], name, excerpt):
            record[f"{component}.effect_clause"] = judgement(excerpt, excerpt, THREADSPIN)
    record["passive.description_raw"] = text_status((parsed.get("passive") or {}).get("description_raw"))
    for index, alternative in enumerate(parsed.get("alternative_skills") or []):
        record[f"alternative_skills.{index}.description_raw"] = text_status(alternative.get("description_raw"))
    return record


def review(output):
    sources = json.loads((output / "sources.json").read_bytes())
    evidence = {"identity": {}, "ego": {}}
    for key, source in sources["records"].items():
        kind, slug = key.split("/", 1)
        wiki = source["wiki"]
        cached = read_checked(analysis.ROOT / wiki["path"], wiki["sha256"]) if wiki["path"] else b""
        doc = BeautifulSoup(cached, "html.parser")
        heading = _text(doc.find("h1"))
        if heading and normalized(heading) != normalized(source["name"]):
            print(f"Unmatched wiki title {kind}/{slug}: {heading!r} != {source['name']!r}")
            doc = BeautifulSoup("", "html.parser")
        if kind == "identity":
            stage = read_checked(analysis.ROOT / source["staging_file"], source["staging_sha256"])
            snapshot = json.loads(stage)
            html_path = snapshot["source_snapshot"]["html_file"]
            html = read_checked(analysis.ROOT / html_path, source["html_sha256"])
            fields = identity_fields(snapshot, html, doc)
            pin = source["staging_sha256"]
        else:
            staging = analysis.ROOT / analysis.EGO_EVIDENCE.parent / EGO_RUN
            staged = json.loads((staging / source["staging_file"]).read_bytes())["parsed"]
            html_path = staging / "html" / f"{slug}.html"
            html = read_checked(html_path, source["html_sha256"])
            parsed = parse_ego_html(html, source_url=source["page_url"])
            if parsed != staged:
                raise ValueError(f"E.G.O. provenance mismatch: {slug}")
            fields = ego_fields(parsed, doc)
            pin = source["html_sha256"]
        canonical = doc.find("link", rel="canonical")
        url = canonical.get("href") if canonical else wiki["url"]
        if urlsplit(url).hostname != "limbuscompany.wiki.gg":
            url = wiki["url"]
        evidence[kind][slug] = {"primary_url": source["page_url"], "primary_sha256": pin,
                                "independent_url": url, "independent_sha256": wiki["sha256"], "fields": fields}
        if key in OFFICIAL:
            evidence[kind][slug]["official_reference"] = OFFICIAL[key]
    with (output / "field_review.json").open("x", encoding="utf-8") as stream:
        json.dump(evidence, stream, ensure_ascii=False, indent=2)
    with (output / "field_review.csv").open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("entity_type", "entity_id", "field", "status", "primary", "independent", "scope",
                         "primary_url", "independent_url"))
        for kind, records in evidence.items():
            for slug, entry in records.items():
                for field, row in entry["fields"].items():
                    writer.writerow((kind, slug, field, row["status"], row.get("primary", row.get("recovered")),
                                     row.get("independent"), row["scope"], entry["primary_url"], entry["independent_url"]))
    for kind, records in evidence.items():
        print(kind, dict(Counter(field["status"] for row in records.values() for field in row["fields"].values())))


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=RUN)
    args = parser.parse_args()
    review(analysis.ROOT / args.output)


if __name__ == "__main__":
    main()
