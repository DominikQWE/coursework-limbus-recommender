"""Resolve the existing LimbusDeck glossary and attach source-scoped rules."""

from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
import gzip
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

from src.mechanics.combat_registry import enrich_glossary_combat, event_definition_id, extend_combat_registry
from src.mechanics.scaling_effect_candidates import STATUS_DICTIONARY, status_unit_evidence
from src.mechanics.skill_effect_candidates import COIN_BOUNDARY, CORE_STATUSES
from src.mechanics.resource_rules import (
    enrich_definition, evaluate_status_condition, project_status_rule, project_stock_change, source_condition_operands,
)


_SCRIPT_PAYLOAD = re.compile(r'<script(?:\s[^>]*)?>(self\.__next_f\.push\(.*?\)\s*)</script>', re.S)
STATE_CHUNK = re.compile(r"self\.__next_f\.push\((\[1,.*?\])\)\s*$", re.S)
_STATUS_ENTRY = re.compile(r'\{\s*"tag"\s*:\s*"')
_TEXT_REFERENCE = re.compile(r"\$([0-9a-f]+)")
_OWN_LIMIT = re.compile(r"^\s*[-·]?\s*(Min|Max|Base)\s+(Stack|Value|Count|Potency|Capacity)\s*:\s*(\d+)\b", re.I | re.M)
_FAMILY = re.compile(r"^\s*[-·]?\s*Unique (Bleed|Burn|Rupture|Sinking|Tremor|Poise|Charge|Ammo)(?=\s*(?:\(|$))", re.I | re.M)
_TREMOR_RULE = re.compile(r"interacts the same way as normal Tremor", re.I)
_DECAY = re.compile(r"^(?:Turn End|At the end of the turn)[:,]\s*(?:reduce|lose) (?:the )?(?:Count by (\d+)|(\d+) (?:Count|Stack))\.?$", re.I)
_BADGE_ROLE = re.compile(r"(.+?)\s+\((Inflict|Boost|Consume|Gain|Apply|Support)\)$", re.I)
_AFFINITIES = {"wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy"}
_PHYSICAL = {"slash", "pierce", "blunt"}
_OPERAND_DEFINITIONS = {"speed_difference": "combat:speed", "missing_hp": "combat:hp",
                        "negative_status_effects": "combat:negative_status_effects"}


def payload_status_records(script_texts):
    """Extract definition objects from the same payload used by the glossary collector."""
    decoder = json.JSONDecoder()
    payloads = [json.loads(match[1])[1] for text in script_texts if (match := STATE_CHUNK.search(text))]
    encoded = None
    for payload in payloads:
        for entry in _STATUS_ENTRY.finditer(payload):
            record, _ = decoder.raw_decode(payload[entry.start():])
            if not {"tag", "name", "desc"} <= record.keys() or not isinstance(record["desc"], str):
                continue
            if reference := _TEXT_REFERENCE.fullmatch(record["desc"]):
                if encoded is None:
                    encoded = "".join(payloads).encode("utf-8")
                prefix = rb"(?:^|\n)" + reference[1].encode("ascii") + rb":T([0-9a-f]+),"
                chunks = list(re.finditer(prefix, encoded))
                if len(chunks) == 1:
                    chunk = chunks[0]
                    end = chunk.end() + int(chunk[1], 16)
                    if end <= len(encoded):
                        record["desc"] = encoded[chunk.end():end].decode("utf-8")
            yield record


@lru_cache(maxsize=4)
def _glossary_anchors(html):
    document = BeautifulSoup(html, "html.parser")
    anchors = {}
    for header in document.select("li[id] > article > div > h2"):
        name = header.get_text(" ", strip=True)
        images = {image["src"] for image in header.find_all("img", src=True) if image.get("alt") == name}
        anchors[header.find_parent("li")["id"]] = (name, next(iter(images)) if len(images) == 1 else None)
    return anchors


def entity_status_records(path, expected_hash):
    from src.data_import.limbusdeck_parser import read_limbusdeck_html

    try:
        raw = read_limbusdeck_html(path)
    except FileNotFoundError:
        return ()
    if hashlib.sha256(raw).hexdigest() != expected_hash:
        return ()
    return _status_records_from_html(raw)


@lru_cache(maxsize=32)
def _status_records_from_html(raw):
    html = raw.decode("utf-8")
    return tuple(payload_status_records(match[1] for match in _SCRIPT_PAYLOAD.finditer(html)))


def _rule(event, action, **fields):
    return {"event": event, "action": action, **fields}


def _count_decay(event, condition=None):
    return _rule(event, "decrease", unit="count", amount=1, condition=condition)


_CORE = {
    "Breath": ("Potency визначає шанс критичного влучання. Count зменшується після криту й наприкінці ходу.", [
        _rule("on_hit", "critical_chance", based_on="potency", multiplier=None),
        _count_decay("on_hit", "critical_hit"), _count_decay("turn_end"),
    ]),
    "Laceration": ("Кидок монети атаки завдає власнику фіксованої шкоди за Potency і зменшує Count.", [
        _rule("attack_coin_toss", "fixed_damage", based_on="potency", recipient="bearer"), _count_decay("attack_coin_toss"),
    ]),
    "Combustion": ("Наприкінці ходу власник отримує фіксовану шкоду за Potency, після чого Count зменшується.", [
        _rule("turn_end", "fixed_damage", based_on="potency", recipient="bearer"), _count_decay("turn_end"),
    ]),
    "Burst": ("Влучання атаки завдає власнику додаткової фіксованої шкоди за Potency й зменшує Count.", [
        _rule("hit_by_attack", "fixed_damage", based_on="potency", recipient="bearer"), _count_decay("hit_by_attack"),
    ]),
    "Sinking": ("Влучання атаки завдає SP-шкоди за Potency. Для цілей без SP джерело описує Gloom-шкоду.", [
        _rule("hit_by_attack", "fixed_sp_damage", based_on="potency", recipient="bearer", condition="has_sp"),
        _rule("hit_by_attack", "gloom_damage", based_on="potency", recipient="bearer", condition="no_sp"),
        _count_decay("hit_by_attack"),
    ]),
    "Vibration": ("Tremor Burst піднімає поріг Stagger за Potency цілі. Count зменшується наприкінці ходу.", [
        _rule("tremor_burst_from_skill", "raise_stagger_threshold", based_on="potency", recipient="bearer"),
        _count_decay("turn_end"),
    ]),
    "Charge": ("Навички можуть використовувати Charge як ресурс. Глосарій окремо описує запас Count та його спад.", [
        _rule("skill_specific", "resource_use", amount=None),
        _rule(None, "limit", unit="count", upper=20), _count_decay("turn_end"),
    ]),
}

# Each rule refers to the glossary record that states the interaction. The projections retain its event and gating.
_OUTPUTS = {
    "NailPersonality": [_rule("turn_start", "generate", mechanic_id="status:Laceration", unit="count",
                              recipient="bearer", based_on="count")],
    "EchoOfMansion": [_rule("sinking_gain_from_skill_or_coin", "amplify", mechanic_id="status:Sinking", unit="count",
                            recipient="bearer", amount=1, chance_percent=50)],
    "ChargeForceField": [_rule("turn_end", "generate", mechanic_id="status:Charge", unit="count",
                               recipient="bearer", based_on="charge_barrier_value")],
}

_MODIFIERS = {
    "Enhancement": ("final_power", "increase", "count", "attack_skills"),
    "Reduction": ("final_power", "decrease", "count", "attack_skills"),
    "Endurance": ("final_power", "increase", "count", "defense_skills"),
    "Disarming": ("final_power", "decrease", "count", "defense_skills"),
    "AttackDmgUp": ("outgoing_skill_damage", "increase", "count", None),
    "AttackDmgDown": ("outgoing_skill_damage", "decrease", "count", None),
    "Vulnerable": ("incoming_skill_damage", "increase", "count", None),
    "Protection": ("incoming_skill_damage", "decrease", "count", None),
    "Agility": ("speed", "increase", "count", None),
    "Binding": ("speed", "decrease", "count", None),
    "AttackUp": ("offense_level", "increase", "potency", None),
    "AttackDown": ("offense_level", "decrease", "potency", None),
    "DefenseUp": ("defense_level", "increase", "potency", None),
    "DefenseDown": ("defense_level", "decrease", "potency", None),
    "ParryingResultUp": ("clash_power", "increase", "value", "clash"),
    "ParryingResultDown": ("clash_power", "decrease", "value", "clash"),
}

_COMBAT = {
    "base_power": ("Base Power", (), "Початкова сила навички перед модифікаторами монет.", "M01"),
    "coin_power": ("Coin Power", (), "Знакова зміна сили, пов’язана з монетою.", "M02"),
    "clash_power": ("Clash Power", (), "Сила, яку використовує порівняння в Clash.", "ParryingResultUp"),
    "final_power": ("Final Power", (), "Результат розрахунку сили навички з урахуванням внеску монет і відповідних модифікаторів.", "M02"),
    "sp": ("Sanity", ("SP",), "Стан персонажа, який може змінюватися від ефектів навичок, E.G.O і статусів.", "Sinking"),
    "shield": ("Shield", ("HP Shield", "Shield HP"), "Щит, який окремі ефекти надають і можуть прив’язувати до стану статусу.", "ChargeForceField"),
    "attack_weight": ("Attack Weight", ("Atk Weight",), "Параметр охоплення цілей навички, який можуть змінювати її ефекти.", "M06"),
    "sin_resonance": ("Sin Resonance", ("sin_resonance",), "Вимога до вибраних навичок поточного ходу. Для Absolute Resonance важливий порядок.", "M08"),
    "sin_resource": ("Sin Resource", ("sin_resource",), "Запас ресурсів за спорідненістю для вимог Owned і вартості E.G.O.", "M11"),
}

_CORE_GAPS = {
    "Breath": ["critical_probability_outside_supported_potency_and_special_overrides", "critical_damage_modifier_order"],
    "Laceration": ["special_coin_toss_contexts"],
    "Combustion": ["turn_end_order_relative_to_other_rules"],
    "Burst": ["exceptions_to_hit_trigger"],
    "Sinking": ["gloom_damage_calculation_and_modifiers", "exceptions_to_unit_sp_classification"],
    "Vibration": ["burst_variants_and_stagger_threshold_limits"],
    "Charge": ["potency_generation", "skill_specific_spend_and_conversion"],
}

_COMBAT_RULES = {
    "base_power": [_rule(None, "initial_skill_power", unit="power")],
    "coin_power": [_rule("heads", "add_signed_coin_power", unit="power", model="simplified_uniform_coins")],
    "final_power": [_rule("coin_results_known", "base_plus_signed_heads_contributions", unit="power",
                         model="simplified_uniform_coins", excludes=["extra_modifiers", "coin_reuse", "special_coins"])],
}


def _descriptors(record, evidence):
    tag, name, text = record["tag"], record["name"], record["desc"]
    # Caveats stay available verbatim even when only part of the behavior is machine-readable.
    limits = [{"kind": match[1].lower(), "unit": match[2].lower(), "value": int(match[3]),
               "source_text": match[0].strip()} for match in _OWN_LIMIT.finditer(text)]
    lines = [line.lstrip("-· ").strip() for line in text.splitlines() if line.strip()]
    family = _FAMILY.search(text)
    related = ([{"name": family[1].title(), "relation": "unique_variant"}] if family else
               [{"name": "Tremor", "relation": "stated_potency_count_interaction"}] if _TREMOR_RULE.search(text) else [])
    units = {rule["unit"] for rule in limits if rule["unit"] != "capacity"}
    if evidence:
        units.add(evidence["unit"])
    explanation, rules = _CORE.get(tag, (None, ()))
    rules = [dict(rule) for rule in rules]
    if tag in _CORE:
        units.update(("potency", "count"))
    else:
        for line in lines:
            decay = _DECAY.fullmatch(line)
            if decay:
                unit = "stack" if line.lower().endswith(("stack", "stack.")) else "count"
                units.add(unit)
                rules.append(_rule("turn_end", "decrease", unit=unit, amount=int(decay[1] or decay[2]),
                                   source_text=line, conditions=None))
    if tag in _MODIFIERS:
        parameter, direction, unit, scope = _MODIFIERS[tag]
        units.add(unit)
        rules.append(_rule("clash" if scope == "clash" else None, "modify", parameter=parameter,
                           direction=direction, based_on=unit, scope=scope,
                           duration="one_turn" if "for one turn" in text else None))
    if tag == "Bullet":
        rules.append(_rule("skill_specific", "spend", failure="some_attacks_cancel_when_missing"))
    elif tag == "BloodDinner":
        rules.extend([_rule("bleed_damage_in_zone", "store", unit="value", pool="shared"),
                      _rule("zone_change", "reset", unit="value"),
                      _rule("skill_specific", "spend", pool="shared", condition="higher_kindred_priority")])
    elif tag == "NailPersonality":
        units.add("count")
        rules.append(_rule("turn_end", "halve", unit="count", rounding="down"))
    elif tag == "VibrationExplosion":
        rules.append(_rule("tremor_burst", "raise_stagger_threshold", mechanic_id="status:Vibration", based_on="potency"))
    if related and related[0]["name"] in {"Tremor", "Charge"} and "Potency" in text and "Count" in text:
        units.update(("potency", "count"))
    rules.extend(dict(rule) for rule in _OUTPUTS.get(tag, ()))
    return {"mechanic_id": f"status:{tag}", "name": name, "aliases": [], "source_key": tag, "kind": "status",
            "source_text": text, "explanation": explanation, "units": sorted(units), "limits": limits, "rules": rules,
            "related": related, "source": None, "icon_url": None, "source_rule_status":
                "structured_from_text" if rules else "described" if text else "missing",
            "independent_verification": "unknown", "battle_observation": "unknown",
            "remaining": ["application_and_stacking_rules", *_CORE_GAPS.get(tag, ())] if rules else
                         ["structured_behavior"], "clauses": lines}


def normalize_clause(text):
    return " ".join(COIN_BOUNDARY.sub("", text.strip()).split())


def _safe_unit(definition, measurement):
    if not definition or definition["kind"] != "status":
        return None
    text = definition["source_text"]
    tag = definition["source_key"]
    if tag == "ArrowShiFau" and measurement == "resource_spent" and "Arrows spent by certain Skills" in text:
        return "arrow"
    if definition["name"] in CORE_STATUSES or set(definition["units"]) == {"potency", "count"}:
        return None
    if "Unique Charge (fixed Potency)" in text and definition["units"] in (["stack"], ["value"]):
        return definition["units"][0]
    if tag in {"ParryingResultUp", "ParryingResultDown"} and "equal to the value" in text:
        return "value"
    if tag == "TakeHpHealReduce" and "value of this effect" in text:
        return "value"
    return None


class StatusDictionary:
    def __init__(self, glossary, path, html=None):
        self.records = {}
        self.names = defaultdict(set)
        self.entity_keys = defaultdict(lambda: defaultdict(set))
        self.entity_sources = {}
        self.conflicts = {}
        self.glossary = glossary
        self.path = path
        source_rows = glossary["records"]
        self.family_ids = {row["name"]: f"status:{row['tag']}" for row in source_rows
                           if row["name"] in (*CORE_STATUSES, "Ammo")}
        self.core_ids = {value for name, value in self.family_ids.items() if name != "Ammo"}
        self.rule_extensions = set()
        self.new_rule_definitions = set()
        self.glossary_text_count = sum(bool(row["desc"]) and not _TEXT_REFERENCE.fullmatch(row["desc"]) for row in source_rows)
        self.decoded_descriptions = 0
        anchors = _glossary_anchors(html) if html else {}
        embedded = {row["tag"]: row for row in _status_records_from_html(html)} if html and self.glossary_text_count < len(source_rows) else {}
        records = []
        for record in source_rows:
            tag = record["tag"]
            title, image = anchors.get(tag, (None, None))
            source = {"path": path.as_posix(), "url": glossary.get("source_url"),
                      "sha256": glossary.get("source_html_sha256"), "collected_at": glossary.get("collected_at"),
                      "html_anchor": tag if title == record["name"] else None}
            if record["desc"] and _TEXT_REFERENCE.fullmatch(record["desc"]):
                decoded = embedded.get(tag, {})
                source["serialized_reference"] = record["desc"]
                text = decoded.get("desc") if decoded.get("name") == record["name"] else None
                text = text if text and not _TEXT_REFERENCE.fullmatch(text) else ""
                self.decoded_descriptions += bool(text)
                record = {**record, "desc": text}
            records.append((record, source, image if source["html_anchor"] else None))
        self.unit_evidence = status_unit_evidence(glossary, path.as_posix())
        enriched_units = status_unit_evidence({**glossary, "records": [row for row, _, _ in records]}, path.as_posix())
        for record, source, image in records:
            self._add(record, source, enriched_units.get(record["name"]))
            if image:
                asset_url = urljoin(source["url"] or "", image)
                if urlparse(asset_url).scheme in {"https", "http"}:
                    definition = self.by_source_key(record["tag"])
                    definition["icon_url"] = asset_url
                    definition["icon_evidence"] = {"url": asset_url, "source_key": record["tag"], "source": source,
                                                   "mechanic_id": definition["mechanic_id"], "basis": "keyed_card_heading_image"}
        for key, (name, aliases, explanation, basis) in _COMBAT.items():
            identifier = f"combat:{key}"
            supporting = self.records.get(f"status:{basis}")
            source = ({**supporting["source"], "related_source_key": basis} if supporting else {
                "path": "docs/mechanics/M01_M03_skill_power.md" if basis in {"M01", "M02"} else "docs/mechanics_registry.md",
                "registry_rule": basis,
            })
            if basis in {"M08", "M11"}:
                source["context_path"] = "docs/mechanics/team_composition_sources.md"
            rules = _COMBAT_RULES.get(key, [])
            self.records[identifier] = {"mechanic_id": identifier, "name": name, "aliases": list(aliases), "kind": "combat",
                                        "source_key": None, "source": source, "source_text": supporting["source_text"] if supporting else None,
                                        "icon_url": None, "units": ["power"] if rules else [], "rules": [dict(rule) for rule in rules],
                                        "limits": [], "related": [supporting["mechanic_id"]] if supporting else [],
                                        "explanation": explanation, "source_rule_status": "registry_model" if rules else "described",
                                        "independent_verification": "unknown", "battle_observation": "unknown",
                                        "remaining": ["complete_rules_and_exceptions"]}
            enrich_definition(self.records[identifier], self.core_ids)
            for label in (name, *aliases):
                self.names[label.casefold()].add(identifier)
        charge = self.records.get("status:Charge")
        variant = self.records.get("status:ChargeNoirAlly")
        if charge and variant and "normal Charge" in variant["source_text"] and "Charge Potency and Count" in variant["source_text"]:
            charge["unit_evidence"] = {"potency": {"mechanic_id": variant["mechanic_id"], "source": variant["source"],
                                       "source_text": next(line for line in variant["clauses"] if "normal Charge" in line)}}
        elif charge:
            charge["units"] = ["count"]
        if entanglement := self.records.get("status:FusionVibration"):
            fusion = next((rule for rule in entanglement["rules"] if rule["action"] == "fuse_status_behavior"), None)
            if fusion:
                identifier = fusion["output_id"]
                name = fusion["output"]
                self.records[identifier] = {
                    "mechanic_id": identifier, "name": name, "aliases": [], "kind": "status", "source_key": None,
                    "source": {**entanglement["source"], "related_source_key": "FusionVibration"},
                    "source_text": entanglement["source_text"], "icon_url": None, "units": fusion["preserve"],
                    "rules": [dict(rule) for rule in entanglement["rules"] if rule["action"] != "fuse_status_behavior"],
                    "limits": [], "related": [{"mechanic_id": "status:FusionVibration", "relation": "created_by"}],
                    "families": ["derived_status", "mechanic_interaction"], "readiness": "partial",
                    "source_rule_status": "structured_from_text", "independent_verification": "unknown",
                    "battle_observation": "unknown", "remaining": ["component_effect_order", "variant_conflicts"],
                    "explanation": "Поєднані ефекти варіантів Tremor зі збереженими Potency та Count.",
                }
                self.names[name.casefold()].add(identifier)
        self.combat_registry_before = {key: self.rule_signature(row) for key, row in self.records.items()}
        extend_combat_registry(self)
        self.component_rule_ids = defaultdict(set)
        for identifier, definition in self.records.items():
            for rule in definition["rules"]:
                source = rule.get("source", {})
                if source.get("source_component_key") and source.get("sha256"):
                    self.component_rule_ids[source["source_component_key"], source["sha256"]].add(identifier)

    @staticmethod
    def rule_signature(record):
        return tuple(json.dumps(rule, sort_keys=True, ensure_ascii=False) for rule in record["rules"])

    def _add(self, record, source, evidence=None):
        definition = _descriptors(record, evidence)
        identifier = definition["mechanic_id"]
        definition["source"] = source
        for related in definition["related"]:
            related["mechanic_id"] = self.family_ids.get(related["name"])
        before = len(definition["rules"])
        enrich_definition(definition, self.core_ids)
        if len(definition["rules"]) > before:
            self.rule_extensions.add(identifier)
            if before == 0:
                self.new_rule_definitions.add(identifier)
        self.records[identifier] = definition
        for label in (definition["name"], *definition["aliases"]):
            self.names[label.casefold()].add(identifier)

    def register_entity(self, root, path, sha256, url):
        if not path or not sha256:
            return
        self.entity_sources[sha256] = (root / path, Path(path).as_posix())
        for row in entity_status_records(root / path, sha256):
            identifier = f"status:{row['tag']}"
            source = {"path": Path(path).as_posix(), "url": url, "sha256": sha256, "html_anchor": None}
            if identifier not in self.records:
                self._add(row, source)
                definition = self.records[identifier]
                self.combat_registry_before[identifier] = self.rule_signature(definition)
                enrich_glossary_combat(definition, self)
            definition = self.records[identifier]
            if _TEXT_REFERENCE.fullmatch(row["desc"]) or row["desc"] != definition["source_text"] or row["name"] != definition["name"]:
                self.conflicts[sha256, identifier] = {"mechanic_id": identifier, "source": source,
                                                     "name": row["name"], "source_text": row["desc"]}
            self.entity_keys[sha256][row["name"].casefold()].add(identifier)

    def resolve(self, name, sha256=None):
        if name in self.records:
            return self.records[name]
        label = (name or "").casefold()
        context = self.entity_keys.get(sha256, {}).get(label)
        identifiers = context or self.names.get(label, ())
        if len(identifiers) == 1:
            return self.records[next(iter(identifiers))]
        return None

    def by_source_key(self, source_key):
        if not source_key:
            return None
        return self.records.get(f"status:{source_key.removeprefix('#')}")

    def project_status(self, identifier, *, event, state, skill=None):
        """Evaluate supported clauses for an already applicable definition."""
        if identifier not in self.records:
            return None
        projected = []
        for rule in self.records[identifier]["rules"]:
            if rule.get("implementation") != "src.mechanics.resource_rules.project_status_rule":
                continue
            if event == rule["event"] and rule.get("variant_inputs") and any(
                state.get(key) is not None and not self._is_tremor_variant(state[key], allow_superposition=key == "current_variant")
                for key in rule["variant_inputs"]
            ):
                result = {"status": "inactive"}
            else:
                result = project_status_rule(rule, event=event, state=state, skill=skill)
            projected.append({"rule": rule["action"], "result": result})
        return projected

    def project_stock(self, identifier, *, stock, instruction, facts):
        """Apply the resource definition's scope and spending permission to one request."""
        definition = self.resolve(identifier)
        if definition is None or not (profile := definition.get("resource_profile")):
            return None
        eligible = None
        if instruction["action"] == "consume":
            gates = [{"fact": "source_component_can_use_pool", "value": True}]
            gates.extend(rule["condition_tree"] for rule in definition["rules"] if rule["action"] == "check_spend_priority")
            eligible = evaluate_status_condition({"all": gates}, facts)
        return project_stock_change(definition["mechanic_id"], profile, stock, instruction, eligible=eligible)

    def _is_tremor_variant(self, identifier, *, allow_superposition):
        if not isinstance(identifier, str):
            return False
        if identifier == "derived:tremor_superposition":
            return allow_superposition
        definition = self.records.get(identifier)
        return identifier == "status:Vibration" or bool(definition and any(
            isinstance(related, dict) and related.get("mechanic_id") == "status:Vibration" for related in definition["related"]
        ))

    def classify_tag(self, label, category, *, sha256=None, source_key=None):
        """Resolve a label in its source namespace. Badge roles are hints."""
        value = (label or "").strip()
        if not value:
            return None
        role = None
        definition = None
        candidates = None
        if category in {"status_badge", "component_badge", "tooltip"}:
            if match := _BADGE_ROLE.fullmatch(value):
                value, role = match[1], match[2].casefold()
            key = value.casefold()
            if category == "component_badge" and role is None and source_key is None and key in _AFFINITIES | _PHYSICAL:
                category = "sin_affinity" if key in _AFFINITIES else "physical_damage"
            elif category != "component_badge" or role or source_key or key in self.names or key in self.entity_keys.get(sha256, {}):
                category = "mechanical_status"
                candidates = self.entity_keys.get(sha256, {}).get(key) or self.names.get(key, set())
                if source_key:
                    definition = self.by_source_key(source_key)
                    if definition and candidates and definition["mechanic_id"] not in candidates:
                        return {"label": label, "category": category, "mechanic_id": None, "source_key": source_key,
                                "resolution": "conflicting_key_and_label", "role_hint": role}
                elif len(candidates) == 1:
                    definition = self.records[next(iter(candidates))]
                if definition and definition["kind"] == "combat":
                    definition = None
                if definition and (sha256, definition["mechanic_id"]) in self.conflicts:
                    return {"label": label, "category": category, "mechanic_id": None, "source_key": definition["source_key"],
                            "resolution": "definition_conflict", "role_hint": role}
                if definition and "resource" in definition["families"]:
                    category = "resource_status"
            else:
                category = "unclassified_badge"
        elif (category == "sin_affinity" and value.casefold() not in _AFFINITIES) or (
            category == "physical_damage" and value.casefold() not in _PHYSICAL
        ):
            return {"label": label, "category": category, "mechanic_id": None, "source_key": None,
                    "resolution": "unknown_label", "role_hint": None}
        resolution = "resolved" if definition else "ambiguous" if candidates and len(candidates) > 1 else (
            "unknown_label" if category in {"mechanical_status", "unclassified_badge"} else "categorized"
        )
        return {"label": label, "value": value.casefold(), "category": category,
                "mechanic_id": definition["mechanic_id"] if definition else None,
                "source_key": definition["source_key"] if definition else source_key,
                "resolution": resolution, "role_hint": role}

    def catalog_tags(self, kind, snapshot, groups, *, passive_role=None):
        from src.data_import.limbusdeck_parser import visible_catalog_badges

        metadata = snapshot.get("source_snapshot") or {}
        digest = metadata.get("sha256") or snapshot.get("source_html_sha256")
        path = self.entity_sources.get(digest)
        entries = []
        if path:
            try:
                from src.data_import.limbusdeck_parser import read_limbusdeck_html

                raw = read_limbusdeck_html(path[0])
            except FileNotFoundError:
                raw = None
            if raw and hashlib.sha256(raw).hexdigest() == digest:
                entries.extend(visible_catalog_badges(raw, kind))
        for group in groups:
            items = snapshot.get(group) or []
            for index, component in enumerate([items] if isinstance(items, dict) else items):
                if not component.get("name") or (group == "passives" and passive_role and component.get("type") != passive_role):
                    continue
                location = f"{group}:{index}"
                role = component.get("type") if group == "passives" else group
                if role:
                    entries.append((location, "component_type", role, None))
                entries.extend((location, "component_badge", tag, None) for tag in component.get("tags") or ())
                for field, category in (("sin", "sin_affinity"), ("attack_type", "physical_damage")):
                    if value := component.get(field):
                        entries.append((location, category, value, None))
        rows = []
        for component, category, label, href in dict.fromkeys(entries):
            row = self.classify_tag(label, category, sha256=digest)
            if row:
                rows.append({**row, "component": component, "source_href": href, "source_url": snapshot.get("source_url"),
                             "source_snapshot_sha256": digest, "source_html": path[1] if path else None})
        for _, keys in sorted(self.entity_keys.get(digest, {}).items()):
            for key in sorted(keys):
                definition = self.records[key]
                row = self.classify_tag(definition["name"], "tooltip", sha256=digest, source_key=definition["source_key"])
                rows.append({**row, "component": "entry", "source_href": None, "source_url": snapshot.get("source_url"),
                             "source_snapshot_sha256": digest, "source_html": path[1] if path else None,
                             "basis": "entity_status_payload"})
        return rows

    def compatible(self, name, consumer, supplier):
        if name != supplier.mechanic:
            return False
        first = self.resolve(name, consumer.source_snapshot_sha256)
        second = self.resolve(supplier.mechanic, supplier.source_snapshot_sha256)
        if first and second:
            return first["mechanic_id"] == second["mechanic_id"]
        return len(self.names.get(name.casefold(), ())) < 2 if name else False

    def effect_references(self, effect):
        def reference(name):
            if name in _OPERAND_DEFINITIONS:
                return _OPERAND_DEFINITIONS[name]
            definition = self.resolve(name, effect.source_snapshot_sha256)
            return definition["mechanic_id"] if definition else None

        related = set()
        for condition in effect.conditions:
            related.add(reference(condition.get("mechanic")))
            related.update(reference(operand.get("mechanic")) for operand in condition.get("operands", ()))
            if condition["condition_type"] == "source_condition_tree":
                related.update(operand["mechanic_id"] for operand in source_condition_operands(
                    condition["condition_tree"], include_negated=True,
                ))
        related.add(reference((effect.other_value_unit or "").replace("_", " ")))
        primary = reference(effect.mechanic)
        if primary and (effect.source_snapshot_sha256, primary) not in self.conflicts:
            related.update(rule.get("mechanic_id") for rule in self.records[primary]["rules"] if rule.get("stock_change"))
        label = (effect.mechanic or "").casefold()
        if not primary:
            status = "ambiguous" if len(self.names.get(label, ())) > 1 else "unresolved"
        elif (effect.source_snapshot_sha256, primary) in self.conflicts:
            status = "definition_conflict"
        else:
            status = "entity_source_key" if self.entity_keys.get(effect.source_snapshot_sha256, {}).get(label) else "dictionary_name"
        if effect.mechanic in _OPERAND_DEFINITIONS:
            status = "operand_definition"
        elif effect.mechanic == "status" and effect.effect_type in {"modify_power", "modify_damage"} and any(
            condition.get("condition_type") == "status_sum_scaling" and len(condition.get("operands", ())) > 1
            for condition in effect.conditions
        ):
            status = "not_applicable_multiple_operands"
        return {"mechanic_definition_id": primary, "definition_match_status": status,
                "related_definition_ids": sorted(related - {None, primary}),
                "component_rule_definition_ids": sorted(self.component_rule_ids.get(
                    (effect.source_component_key, effect.source_snapshot_sha256), ())),
                "event_definition_id": event_definition_id(effect.trigger)}

    def refine_effect(self, effect, reviewed_thresholds):
        """Use only an identified source row and an applicable field-level rule."""
        def unit_info(name, measurement):
            definition = self.resolve(name, effect.source_snapshot_sha256)
            if not definition or (effect.source_snapshot_sha256, definition["mechanic_id"]) in self.conflicts:
                return None, None
            unit = _safe_unit(definition, measurement)
            return unit, {"basis": "glossary_resource_rule", "mechanic_id": definition["mechanic_id"], **definition["source"]}

        conditions = []
        review_key = (effect.source_component_key, effect.source_snapshot_sha256, normalize_clause(effect.source_text))
        review = reviewed_thresholds.get(review_key)
        for condition in effect.conditions:
            if condition["condition_type"] in {"target_status_at_least", "self_status_at_least"} and condition.get("unit") is None:
                unit, evidence = unit_info(condition["mechanic"], "threshold")
                if (review and condition["condition_type"] == "self_status_at_least" and condition["mechanic"] == "Poise"
                        and condition["amount"] == review["amount"] and effect.other_value == review["coin_power"]):
                    unit, evidence = review["unit"], review["source"]
                if unit:
                    condition = {**condition, "unit": unit, "unit_evidence": evidence}
            elif "operands" in condition:
                operands = []
                statuses = condition.get("field_status", {}).get("operands")
                statuses = [dict(status) for status in statuses] if statuses is not None else None
                for index, operand in enumerate(condition["operands"]):
                    if operand.get("unit") is None:
                        unit, evidence = unit_info(operand.get("mechanic"), operand["parameter"])
                        if unit:
                            operand = {**operand, "unit": unit, "unit_evidence": evidence}
                            if statuses is not None:
                                statuses[index]["unit"] = "glossary_resource_rule"
                    operands.append(operand)
                condition = {**condition, "operands": operands}
                if statuses is not None:
                    condition["field_status"] = {**condition["field_status"], "operands": statuses}
            conditions.append(condition)
        if effect.other_value_unit == "source_value" and effect.effect_type in {"gain", "apply"}:
            unit, evidence = unit_info(effect.mechanic, "application")
            if unit:
                conditions.append({"condition_type": "source_unit_evidence", **evidence})
                return replace(effect, other_value_unit=unit, conditions=conditions, conditions_status="parsed_candidate")
        return replace(effect, conditions=conditions) if conditions != effect.conditions else effect


def load_status_dictionary(root, glossary=None, path=STATUS_DICTIONARY):
    glossary = json.loads((root / path).read_bytes()) if glossary is None else glossary
    archive = root / path.parent / "html/status-dictionary.html.gz"
    html = gzip.decompress(archive.read_bytes()) if archive.is_file() else None
    if html is not None and hashlib.sha256(html).hexdigest() != glossary.get("source_html_sha256"):
        raise ValueError("Status glossary provenance mismatch")
    return StatusDictionary(glossary, path, html)
