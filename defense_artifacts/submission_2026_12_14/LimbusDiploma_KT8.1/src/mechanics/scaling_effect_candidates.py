"""Extract explicit per-step bonuses from existing component clauses."""

import hashlib
from pathlib import Path
import re

from src.mechanics.resource_rules import FORM_RESOURCE_IDS, resource_bound

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.poise_candidate_adapter import _coin_power_condition
from src.mechanics.skill_effect_candidates import COIN_BOUNDARY, CORE_STATUSES, TRIGGERS, _EXPLICIT_THRESHOLD, _MORE_TRIGGERS


STATUS_DICTIONARY = Path("data/interim/limbusdeck_control_evidence/run_20261125_mechanical_demo/status_definitions.json")
_NUMBER = r"[1-9]\d*"
_PERCENT = r"(?:\d+(?:\.\d+)?|\.\d+)"
_POWER = r"(?:Coin|Clash|Final|Base) Power|Atk Weight|Attack Weight|(?:Offense|Defense) Level"
_SINS = "Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy"
_BONUS = re.compile(
    rf"(?:(?P<scope>This Skill|This Coin|The final Coin|The next Coin)\s+(?:gains?|deals?)\s+)?"
    rf"(?:(?P<power>{_POWER})\s*\+(?P<power_amount>{_NUMBER})"
    rf"|(?:Gain\s+)?\+(?P<gained_amount>{_NUMBER})\s+(?P<gained_power>{_POWER})"
    rf"|(?:Deals?\s+)?\+(?P<damage>{_PERCENT})%\s+(?:more\s+)?"
    rf"(?:(?P<affinity>{_SINS}|Slash|Pierce|Blunt)\s+)?Damage"
    rf"(?P<crit>\s+on Critical Hit(?:\s+using Base Attack Skills)?)?"
    rf"|Gain\s+\+?(?P<status_amount>{_NUMBER})\s+(?P<status>[^+%;]+?)\s+(?P<status_unit>Count|Potency))",
    re.I,
)
_STEP = re.compile(rf"^(?P<amount>{_NUMBER})(?P<percent>%)?\s+")
_PER_STEP = re.compile(r"\s+for\s+(?:every|each)\s+", re.I)
_CAP = re.compile(rf"(?:\s*\((?:max|up to)\s*\+?(?P<max>{_PERCENT})(?P<max_pct>%)?\)"
                  rf"|[;,]?\s+(?:up to|max)\s*\+?(?P<up_to>{_PERCENT})(?P<up_pct>%)?)$", re.I)
_SCOPE = re.compile(r"\s+on\s+(?P<scope>self|this unit|(?:the )?main target|(?:the )?target|all targets)$", re.I)
_UNIT = re.compile(r"\s+(Potency|Count|Stack)$", re.I)
_RESONANCE = re.compile(rf"(?P<affinity>highest|{_SINS})\s+(?P<type>A-Reson\.?|Absolute Resonance|Reson\.?|Resonance)", re.I)
_MISSING_HP = re.compile(r"(?:of )?missing HP(?: on self)?", re.I)
_NEGATIVE_EFFECT_COUNT = re.compile(r"(?:(?P<distinct>types? of )?negative (?:status )?effects?)", re.I)
_CRACKED_COIN_PENALTY = re.compile(
    r"Base Power\s*-\s*(\d+) for every Cracked Coin \(max -\s*(\d+)\)\.?$", re.I,
)
_SPEED = re.compile(
    rf"^If this unit['’]s Speed is faster than (?:the )?(?P<target>main target|target)['’]s"
    rf"(?: by (?P<gap>{_NUMBER}) or more)?,\s*", re.I,
)
_SPEED_WRAPPER = re.compile(rf"gain (?P<power>{_POWER}) based on Speed difference\s*\((?P<body>.+)\)", re.I)
_SELECTOR = re.compile(r"^(?P<selector>1 ally (?:with|that has) the (?:lowest|highest|fastest|slowest|least) "
                       r"(?:Max HP|HP|SP|Speed))(?::\s+|\s+(?=deals?\b))", re.I)
_HEADER = re.compile(rf"^(?:Skills|{_SINS})\s+.+?\bBase Power\s+\d+\s+(?:Coin|\+ Coin)\s+(?:×|x)\s+"
                     r"(?:\d+\s+)?[+-]?\s*\d+\s+(?:=\s+)?Max\s+\d+\s+", re.I)
_TRIGGER_LABELS = {key.casefold(): value for key, value in (TRIGGERS | _MORE_TRIGGERS).items()}
_INLINE = re.compile(rf"^({'|'.join(map(re.escape, _TRIGGER_LABELS))})\s*[:,]\s+", re.I)
_BULLETS = re.compile(r"\s+-\s+(?=(?:Gain|Deal|(?:Coin|Clash|Final|Base) Power|This (?:Skill|Coin)|The final Coin)\b)", re.I)
_PASSIVE_DAMAGE_LABEL = re.compile(rf"^DMG\s+\+(?P<value>{_PERCENT})%\s+(?=Deal\s+\+(?P=value)%)", re.I)
_FOLLOWING_GAIN = re.compile(
    rf"^(?P<effect>.+\(max\s*\+?{_PERCENT}%?\))\s+Gain\s+\+?{_NUMBER}\s+"
    r"(?P<new_status>[^;]+)\s+next turn$",
    re.I,
)
_DECLARED_UNIT = re.compile(r"^\s*-?\s*(?:Max|Base)\s+(Stack|Value|Count|Potency)\s*:\s*\d+\b", re.I | re.M)
_OWN_UNIT = re.compile(r"\b(?:this effect|the effect)[’']s\s+(Stack|Count|Potency)\b", re.I)
_OWNED_SIN = re.compile(rf"(?P<sin>{_SINS}) (?:E\.G\.O\.? )?resources? owned", re.I)
_SPENT = re.compile(
    r"(?:(?:consumed|spent) (?P<front>.+)|(?P<name>.+?)(?P<subject> this unit)? (?:consumed|spent)"
    r"(?: (?P<scope>by (?:this|the) Skill|by this unit|by self|in this Encounter)|(?P<shared> \(shared\)))?)", re.I,
)
_EXCESS = re.compile(rf"excess (?P<name>.+?) consumed past (?P<amount>{_NUMBER})", re.I)
_SPEND_PREFIX = re.compile(
    rf"^(?:consume|spend)\s+(?:(?:up to|a maximum of) (?P<max>{_NUMBER})\s+|(?P<all>all)\s+"
    rf"|(?P<fixed>{_NUMBER})\s+)?(?P<resource>.+?)"
    r"(?=\s+to\s+(?:gain|apply)\s+the following effects:|\s+and\s+(?:gain|apply)\s+the following effects:"
    r"|\s+(?:and|to)\s+(?:deal|gain|inflict)\b|\s*;\s*(?:then,\s*)?(?:deal|gain|inflict)\b"
    r"|\.\s+(?:deal|gain|inflict)\b|\s+-\s+|$)", re.I,
)
_RESOURCE_GATE = re.compile(
    rf"^(?:At|If this unit has) (?P<low>{_NUMBER})(?P<plus>\+|[~–-](?P<high>{_NUMBER})) "
    r"(?P<resource>[^,;:]+)\s*[:,]\s*(?:-\s+)?", re.I,
)
_RESOURCE_OUTPUT = re.compile(rf"(?P<verb>Gain|Inflict)\s+\+?(?P<amount>{_NUMBER})\s+(?P<status>.+)", re.I)
_SPEND_WRAP = re.compile(r"^to gain (?:Coin|Clash|Final|Base) Power\s*\((?P<bonus>.+)\)$", re.I)
_STATE_BRANCH = re.compile(r"\s+-\s+When in (?P<state>.+?) state,\s*(?=(?:deal|gain|inflict)\b)", re.I)
_OTHER_BRANCH = re.compile(r"\s+-\s+If (?:this consumed|this unit failed to consume)\b", re.I)
_SPEND_AMOUNT = r"(?:(?:up to|a maximum of) (?P<max>[1-9]\d*)|(?P<all>all)(?: of)?|(?P<fixed>[1-9]\d*))"
_RESOURCE_EVENT = re.compile(r"^\[(?P<event>[^\[\]]+)\]\s*|^(?P<timing>Turn Start|Turn End|Attack End|Combat Start):\s*", re.I)


def _spend_fields(match):
    return {"measurement": "spending_instruction", "mode": "up_to" if match["max"] else "all" if match["all"] else
            "fixed" if match["fixed"] else "unknown", "max_spend": int(match["max"]) if match["max"] else None,
            "requested_amount": int(match["fixed"]) if match["fixed"] else None, "spender": "source_unit",
            "current_stock": None, "actual_spent": None}


def status_unit_evidence(dictionary, source_path):
    """Use the glossary's explicit own-unit labels, leaving competing dimensions open."""
    by_name = {}
    for row in dictionary.get("records", []):
        text = row.get("desc") or ""
        name = row["name"]
        labels = list(_DECLARED_UNIT.finditer(text)) + list(_OWN_UNIT.finditer(text))
        units = {label[1].lower() for label in labels}
        if name in CORE_STATUSES or len(units) != 1 or re.search(r"\bUnique Charge\b", text, re.I):
            continue
        unit = next(iter(units))
        if unit == "stack" and re.search(r"\b(?:its|this effect[’']s)\s+(?:Potency|Count)\b", text, re.I):
            continue
        prior = by_name.setdefault(name, [])
        prior.append({
            "unit": unit, "basis": "glossary_own_dimension", "status_tag": row["tag"],
            "source_path": source_path, "source_url": dictionary.get("source_url"),
            "source_snapshot_sha256": dictionary.get("source_html_sha256"),
            "source_excerpt": labels[0][0].strip(),
        })
    return {name: evidence[0] for name, evidence in by_name.items()
            if len(evidence) == 1}


def _refine_operand(operand, units):
    if operand.get("unit") is not None or (evidence := units.get(operand.get("mechanic"))) is None:
        return operand
    return {**operand, "unit": evidence["unit"], "unit_evidence": evidence}


def _resource(text, names, units, *, head=None):
    text = text.strip()
    value = re.match(r"^value of\s+", text, re.I)
    if value:
        text = text[value.end():]
    if head and text.casefold() in {"count", "potency", "stack"}:
        if head.get("unit") not in {None, text.casefold()}:
            return None
        return {**head, "unit": text.casefold()}
    if sin := re.fullmatch(rf"({_SINS})\s+(?:E\.G\.O\.?\s+)?(?:Sin\s+)?resources?", text, re.I):
        return {"mechanic": "Sin Resource", "unit": "sin_resource", "sin": sin[1].lower(), "recipient": "team"}
    operand = _operand(text, names)
    if not operand or operand["parameter"] != "status" or operand["recipient"] not in {None, "self"}:
        return None
    operand = _refine_operand(operand, units)
    result = {key: operand[key] for key in ("mechanic", "unit", "recipient", "unit_evidence") if key in operand}
    if value and result["unit"] is None:
        result["unit"] = "value"
    return result


def _spent_operand(text, names, units, spending):
    if excess := _EXCESS.fullmatch(text):
        name, scope = excess["name"], None
    elif match := _SPENT.fullmatch(text):
        name = match["front"] or match["name"]
        scope = (match["scope"] or ("by this unit" if match["subject"] else "")).lower()
        if match["shared"]:
            scope = "shared"
    else:
        return None
    resource = _resource(name, names, units, head=spending)
    if resource is None:
        return None
    matched = bool(spending and all(resource.get(key) == spending.get(key) for key in ("mechanic", "sin"))
                   and spending.get("unit") in {None, resource.get("unit")})
    if spending and not matched:
        return None
    recipient = "team" if scope == "shared" else resource.get("recipient")
    if scope in {"by this unit", "by self", "by this skill", "by the skill"} or (matched and recipient is None):
        recipient = recipient or "self"
    return {
        **resource, "parameter": "resource_spent", "measurement": "actual_spent",
        "recipient": recipient, "spend_scope": scope or ("same_clause" if matched else None),
        "pool_scope": "shared" if scope == "shared" else resource.get("recipient"),
        "current_stock": None, "actual_spent": None,
        "excess_past": int(excess["amount"]) if excess else None,
        "linked_spend": "same_clause" if matched else None,
    }


def _number(value):
    return float(value) if "." in value else int(value)


def _operand(text, names, shared=None):
    scope_match = _SCOPE.search(text)
    scope = scope_match["scope"].lower().removeprefix("the ") if scope_match else shared
    if scope == "this unit":
        scope = "self"
    if scope_match:
        text = text[:scope_match.start()]
    unit_match = _UNIT.search(text)
    unit = unit_match[1].lower() if unit_match else None
    if unit_match:
        text = text[:unit_match.start()]
    aggregate = text.lower().startswith("total sum of ")
    name = names.get((text[13:] if aggregate else text).casefold())
    if name:
        recipient = {"self": "self", "main target": "target", "target": "target", "all targets": "targets"}.get(scope)
        return {"parameter": "status", "mechanic": name, "unit": unit, "recipient": recipient,
                "target_scope": scope, "aggregation": "sum" if aggregate else None}
    if scope is None and (res := _RESONANCE.fullmatch(text)):
        return {"parameter": "sin_resonance", "unit": "resonance",
                "sin": None if res["affinity"].lower() == "highest" else res["affinity"].lower(),
                "selection": "highest" if res["affinity"].lower() == "highest" else "named_affinity",
                "resonance_type": "absolute" if res["type"].lower().startswith(("a-", "absolute")) else None,
                "recipient": "team"}
    if scope is None and text.casefold() == "speed difference":
        return {"parameter": "speed_difference", "unit": "speed", "recipient": None}
    if scope in {None, "self"} and _MISSING_HP.fullmatch(text):
        return {"parameter": "missing_hp", "unit": "percent_hp", "recipient": scope}
    if effects := _NEGATIVE_EFFECT_COUNT.fullmatch(text):
        return {"parameter": "negative_status_effects",
                "unit": "distinct_effect_types" if effects["distinct"] else "effect_count",
                "recipient": {"self": "self", "main target": "target", "target": "target"}.get(scope),
                "target_scope": scope}
    return None


def _operands(text, names):
    if not text.startswith("("):
        return [_operand(text, names)]
    end = text.rfind(")")
    if end == -1:
        return []
    suffix = text[end + 1:]
    common = _SCOPE.fullmatch(suffix)
    if suffix and common is None:
        return []
    shared = common["scope"].lower().removeprefix("the ") if common else None
    terms = re.split(r"\s*\+\s*", text[1:end].strip())
    return [_operand(term, names, shared) for term in terms] if len(terms) > 1 else []


def _bonus_clause(text, names, *, resource_units=None, spending=None):
    parts = _PER_STEP.split(text, maxsplit=1)
    if len(parts) != 2:
        return None
    head = parts[0].strip()
    if resource_units is not None:
        head = re.sub(rf"^Gain\s+(?=(?:{_POWER})\s*\+)", "", head, flags=re.I)
    skill_scope = re.search(r"\s+(?:using|with) this Skill$", head, re.I) if resource_units is not None else None
    bonus = _BONUS.fullmatch(head[:skill_scope.start()] if skill_scope else head)
    output = _RESOURCE_OUTPUT.fullmatch(head) if not bonus and resource_units is not None else None
    if not (bonus or output):
        return None
    bonus = bonus.groupdict() if bonus else dict.fromkeys(_BONUS.groupindex)
    measure = parts[1].strip()
    cap = _CAP.search(measure)
    cap_amount = (cap["max"] or cap["up_to"]) if cap else None
    cap_percent = bool(cap and (cap["max_pct"] or cap["up_pct"]))
    if cap:
        measure = measure[:cap.start()].strip().removesuffix(".").rstrip()
    step = _STEP.match(measure)
    if step:
        measure = measure[step.end():]
    spent = _spent_operand(measure, names, resource_units, spending) if resource_units is not None else None
    owned = _OWNED_SIN.fullmatch(measure) if resource_units is not None and not spent and not spending else None
    if resource_units is not None:
        if not (spent or owned):
            return None
        operands = [spent or {"parameter": "sin_resource", "measurement": "current_stock",
                             "mechanic": "Sin Resource", "sin": owned["sin"].lower(),
                             "unit": "sin_resource", "recipient": "team", "current_stock": None}]
    else:
        operands = _operands(measure, names)
    if not operands or any(operand is None for operand in operands):
        return None
    if any(operand["parameter"] == "missing_hp" for operand in operands) != bool(step and step["percent"]):
        return None
    if len(operands) > 1 and any(operand["parameter"] != "status" for operand in operands):
        return None
    if cap and cap_percent != bool(bonus["damage"]):
        return None

    outcome = bonus["power"] or bonus["gained_power"] or bonus["status"]
    result_mechanic = names.get(outcome.casefold()) if bonus["status"] else None
    if bonus["status"] and result_mechanic is None:
        return None
    if output:
        resource = _resource(output["status"], names, resource_units)
        if not resource or resource["mechanic"] == "Sin Resource":
            return None
        effect_type = "apply" if output["verb"].lower() == "inflict" else "gain"
        result, result_mechanic = resource["unit"], resource["mechanic"]
    elif bonus["damage"]:
        effect_type, result = "modify_damage", "damage_percent"
    elif result_mechanic:
        effect_type, result = "gain", bonus["status_unit"].lower()
    else:
        effect_type = "modify_power"
        result = outcome.lower().replace("atk weight", "attack weight").replace(" ", "_")
    affinity = bonus["affinity"].lower() if bonus["affinity"] else None
    damage_type = affinity if affinity in {"slash", "pierce", "blunt"} else None
    scale = {
        "condition_type": "status_sum_scaling" if len(operands) > 1 else "parameter_scaling",
        "operands": operands, "step": int(step["amount"]) if step else 1,
        "step_source": "explicit" if step else "per_unit_wording",
        "bonus_per_step": _number(output["amount"] if output else (
            bonus["power_amount"] or bonus["gained_amount"] or bonus["damage"] or bonus["status_amount"]
        )),
        "max_bonus": _number(cap_amount) if cap_amount else None, "output_unit": result,
        "output_sin": None if damage_type else affinity, "output_damage_type": damage_type,
        "rounding": None, "evaluation_timing": None,
        "scope": "this_skill" if skill_scope else bonus["scope"].lower().replace(" ", "_") if bonus["scope"] else None,
        "source_excerpt": text,
        "field_status": {
            "step": "source_stated" if step else "per_unit_wording",
            "bonus_per_step": "source_stated",
            "max_bonus": "source_stated" if cap else "unknown",
            "rounding": "unknown", "evaluation_timing": "unknown",
            "scope": "source_stated" if bonus["scope"] or skill_scope else "unknown",
            "operands": [{
                "parameter": "source_stated",
                "unit": "source_stated" if operand["unit"] else "unknown",
                "recipient": "source_stated" if operand.get("recipient") else "unknown",
            } for operand in operands],
        },
    }
    if result_mechanic:
        scale["output_mechanic"] = result_mechanic
    extra = [{"condition_type": "critical_hit", "source_text": bonus["crit"].strip()}] if bonus["crit"] else []
    return effect_type, result, result_mechanic, scale, extra


def _resource_scalings(text, names, units):
    conditions = []
    if gate := _RESOURCE_GATE.match(text):
        requirement = _resource(gate["resource"], names, units)
        if requirement is None:
            return
        conditions.append({
            **requirement, "condition_type": "resource_stock_requirement", "current_stock": None,
            "minimum": int(gate["low"]), "maximum": int(gate["high"]) if gate["high"] else None,
            "source_text": gate[0].strip(),
        })
        text = text[gate.end():]
    spend = None
    if prefix := _SPEND_PREFIX.match(text):
        resource = _resource(prefix["resource"], names, units)
        if resource is None:
            return
        spend = {
            **resource, "condition_type": "resource_spend", **_spend_fields(prefix), "source_text": prefix[0],
        }
        conditions.append(spend)
        text = text[prefix.end():].strip()
        if wrapped := _SPEND_WRAP.fullmatch(text):
            text = wrapped["bonus"]
        else:
            text = re.sub(r"^(?:to |and )(?:gain|apply) the following effects:\s*|^(?:to |and )|^[.;]\s*(?:then,\s*)?",
                          "", text, flags=re.I).strip().removeprefix("-").strip()
    if other := _OTHER_BRANCH.search(text):
        text = text[:other.start()]
    branches = list(_STATE_BRANCH.finditer(text))
    candidates = [(text[:branches[0].start()] if branches else text, conditions)]
    for index, branch in enumerate(branches):
        end = branches[index + 1].start() if index + 1 < len(branches) else len(text)
        content = text[branch.end():end]
        override = re.search(r"\s+instead(?=\s*\(max\b)", content, re.I)
        candidates.append((
            content[:override.start()] + content[override.end():] if override else content,
            [*conditions, {"condition_type": "resource_state_active", "state": branch["state"],
                           "replaces_base": True if override else None, "source_text": branch[0].strip()}],
        ))
    for content, requirements in candidates:
        for part in _BULLETS.split(content):
            if re.search(r"\b(?:instead|or for every|whichever)\b", part, re.I):
                continue
            parsed = _bonus_clause(part, names, resource_units=units, spending=spend)
            if parsed is not None:
                yield parsed, requirements


def resource_references(text, dictionary, pattern, source_hash):
    return {row["mechanic_id"] for match in pattern.finditer(text)
            if (row := dictionary.resolve(match[0], source_hash)) and ("ammunition" in row["families"]
               or row.get("resource_profile", {}).get("scope") == "shared" or row["mechanic_id"] in FORM_RESOURCE_IDS)}


def _definition_resources(match, dictionary, source_hash):
    definition = dictionary.resolve(match, source_hash)
    if not definition:
        return None
    profile = definition.get("resource_profile", {})
    shared = profile.get("scope") == "shared"
    units = profile.get("units", ())
    if definition["mechanic_id"] in FORM_RESOURCE_IDS:
        units = tuple(profile.get("capacity_by_unit", ()))
    unit = units[0] if (shared or definition["mechanic_id"] in FORM_RESOURCE_IDS) and len(units) == 1 else profile.get("unit")
    return definition, {"resource_id": definition["mechanic_id"], "unit": unit,
                        "owner": "shared_battlefield" if shared else "source_unit", "current_stock": None}


def resource_instructions(text, dictionary, pattern, source_hash, coin_index, *, verified_scope=False):
    """Extend the existing resource semantics to explicit action lines and coin scopes."""
    clause = text.removeprefix("- ")
    label = _RESOURCE_EVENT.match(clause)
    trigger = (label["event"] or label["timing"]).lower().replace(" ", "_") if label else None
    body = clause[label.end():] if label else clause
    # Avoid admitting a prefix of a longer resource name or taking a mention as a spend.
    scope = "coin" if coin_index is not None else "skill" if verified_scope else None
    context = {"scope": scope, "coin_index": coin_index, "source_text": text, "trigger": trigger}
    names = pattern.pattern
    gate = re.match(rf"^(?:At |If this unit has )(?P<bound>max|\d+\+|\d+ or fewer|less than \d+)\s+"
                    rf"(?P<name>{names})\s*,\s*", body, re.I)
    if gate:
        body = body[gate.end():]
    spend = re.match(rf"^(?:Spend|Consume)\s+{_SPEND_AMOUNT}\s+(?P<name>{names})(?=\s|[.;,)]|$)", body, re.I)
    if spend and (resource := _definition_resources(spend["name"], dictionary, source_hash)) and resource[1]["unit"]:
        info = {**resource[1], **context, **_spend_fields(spend), "condition_type": "resource_spend"}
        if gate and (requirement := _definition_resources(gate["name"], dictionary, source_hash)):
            info["requirement"] = {**requirement[1], "bound": gate["bound"], "stock_bound": resource_bound(gate["bound"]),
                                   "source_text": gate[0].strip()}
        yield resource[0], "consume", info
    elif (implicit := re.match(rf"^Consume (?P<name>{names})\s+to gain", body, re.I)) and (
        resource := _definition_resources(implicit["name"], dictionary, source_hash)
    ) and resource[0]["mechanic_id"] in FORM_RESOURCE_IDS:
        yield resource[0], "consume", {**resource[1], **context, "condition_type": "resource_spend",
                                       "mode": "unknown", "requested_amount": None, "actual_spent": None}
    gain = re.match(rf"^Gain \+?(?P<amount>[1-9]\d*)\s+(?P<name>{names})(?=\s|[.;,)]|$)", body, re.I)
    if gain and (resource := _definition_resources(gain["name"], dictionary, source_hash)) and resource[1]["unit"]:
        yield resource[0], "gain", {**resource[1], **context, "condition_type": "resource_generation", "amount": int(gain["amount"])}
    if reload := re.match(rf"^Reload\s+(?P<name>{names})\s+to\s+(?P<amount>[1-9]\d*)\b", body, re.I):
        if resource := _definition_resources(reload["name"], dictionary, source_hash):
            yield resource[0], "resource_change", {**resource[1], **context, "condition_type": "resource_reload",
                                                   "target_stock": int(reload["amount"]), "requirement": gate[0].strip() if gate else None,
                                                   "stock_bound": resource_bound(gate["bound"]) if gate else None}
    elif (reload := pattern.match(body)) and body.casefold().startswith("reload"):
        if resource := _definition_resources(reload[0], dictionary, source_hash):
            rules = [rule for rule in resource[0]["rules"] if rule["action"] == "reload"]
            if rules:
                yield resource[0], "resource_change", {**context, "condition_type": "resource_reload", **rules[0],
                                                       "source_text": text,
                                                       "requirement": gate[0].strip() if gate else None}
    if gate and coin_index and re.match(r"Reuse this Coin\b", body, re.I):
        if resource := _definition_resources(gate["name"], dictionary, source_hash):
            yield resource[0], "conditional_benefit", {**resource[1], **context, "condition_type": "resource_stock_requirement",
                                                        "bound": gate["bound"], "stock_bound": resource_bound(gate["bound"]),
                                                        "outcome": "reuse_coin"}
    if refill := re.fullmatch(rf"Consume (?P<factor>\d+)\((?P<base>\d+) - (?P<name>{names}) on self\) SP "
                             rf"to gain up to max (?P<output>{names})", body, re.I):
        if refill["name"].casefold() == refill["output"].casefold() and (
            resource := _definition_resources(refill["name"], dictionary, source_hash)
        ):
            yield resource[0], "resource_change", {**resource[1], **context, "condition_type": "resource_refill",
                                                    "target_stock": "maximum", "cost_resource": "combat:sp",
                                                    "cost_formula": {"multiplier": int(refill["factor"]), "base": int(refill["base"]),
                                                                     "subtract": "current_stock"}}
    if re.fullmatch(r"Magic Bullet value determines the bullet to fire\.?", body, re.I):
        if resource := _definition_resources("Magic Bullet", dictionary, source_hash):
            yield resource[0], "conditional_benefit", {**context, "resource_id": resource[0]["mechanic_id"],
                                                        "condition_type": "resource_dependency", "measurement": "counter_value",
                                                        "outcome": "select_magic_bullet_variant"}
    if requirement := re.match(rf"^If this unit (?P<absent>does not have|has) (?P<name>{names})\s*,\s*"
                               r"(?P<outcome>cancel activation|activate ['\"].+?['\"] instead)", body, re.I):
        if resource := _definition_resources(requirement["name"], dictionary, source_hash):
            yield resource[0], "conditional_benefit", {**resource[1], **context, "condition_type": "resource_stock_requirement",
                                                        "presence_required": requirement["absent"].casefold() == "has",
                                                        "outcome": requirement["outcome"], "amount": None}
    for match in pattern.finditer(body):
        remainder = body[match.end():]
        before = body[:match.start()]
        if not (resource := _definition_resources(match[0], dictionary, source_hash)) or not resource[1]["unit"]:
            continue
        if before.casefold().rstrip().endswith("for every") and re.match(r"^\s+about to be spent\b", remainder, re.I):
            measurement = "planned_spend"
        elif (not spend and re.match(r"^\s+(?:spent|consumed)\b", remainder, re.I)
              and re.search(r"\b(?:deal|damage|inflict|gain|for every)\b", body, re.I)):
            measurement = "actual_spent"
        elif re.match(r"^\s+on self\b", remainder, re.I) and before.casefold().rstrip().endswith("for every"):
            measurement = "current_stock"
        else:
            continue
        yield resource[0], "conditional_benefit", {**resource[1], **context, "condition_type": "resource_dependency",
                                                    "measurement": measurement, "actual_spent": None}


def passive_ammunition_rules(text, dictionary, pattern, source_hash):
    start = re.search(r"\bbegin Encounters with (?P<body>.+)", text, re.I)
    if start:
        initial = re.match(rf"(?P<amount>[1-9]\d*)\s+(?P<split>of each of\s+)?(?P<name>{pattern.pattern})", start["body"], re.I)
        while initial:
            if resource := _definition_resources(initial["name"], dictionary, source_hash):
                yield resource[0], "gain", {**resource[1], "condition_type": "resource_initial_stock", "trigger": "encounter_start",
                                            "amount": int(initial["amount"]), "distribution": "each" if initial["split"] else None,
                                            "source_text": initial[0]}
            remainder = start["body"][initial.end():].strip()
            if not remainder.lower().startswith("and "):
                break
            start = {"body": remainder[4:]}
            initial = re.match(rf"(?P<amount>[1-9]\d*)\s+(?P<split>of each of\s+)?(?P<name>{pattern.pattern})", start["body"], re.I)
    if presence := re.search(r"This effect does not activate if the affected unit lacks the Ammo buff entirely\. "
                             r"However, it will activate if they have the Ammo buff, even if they have 0 rounds left", text, re.I):
        if resource := _definition_resources("Ammo", dictionary, source_hash):
            yield resource[0], "conditional_benefit", {**resource[1], "owner": "selected_ally",
                                                        "condition_type": "resource_stock_requirement", "scope": "passive",
                                                        "presence_required": True, "outcome": "passes_ammo_presence_gate",
                                                        "source_text": presence[0]}
    named_reload = re.search(rf"(?P<gate>If [^:]+): at the end of that turn, reload (?P<amount>\d+) "
                             rf"(?P<name>{pattern.pattern})", text, re.I)
    if named_reload and (resource := _definition_resources(named_reload["name"], dictionary, source_hash)):
        yield resource[0], "resource_change", {**resource[1], "condition_type": "resource_reload", "scope": "passive",
                                               "trigger": "turn_end", "operation": "reload_named_amount",
                                               "amount": int(named_reload["amount"]), "requirement": named_reload["gate"],
                                               "target_stock": None, "source_text": named_reload[0]}
    policy = re.search(r"When flipping a Coin that (?:consumes|spends) (.+?)(?=(?-i: When | If | Turn End:)|$)", text, re.I)
    if policy and re.search(r"(?:does not get canceled|does not cancel)\b", policy[0], re.I):
        subject = re.split(r"[:,]", policy[1], maxsplit=1)[0]
        resources = resource_references(subject, dictionary, pattern, source_hash)
        outcome = "continue_attack"
        if re.search(r"On Hit effects do not activate", policy[0], re.I):
            outcome = "continue_without_on_hit"
        elif re.search(r'On Hit "inflict Burn\s*" and "inflict Burn Count" effects do not activate', policy[0], re.I):
            outcome = "continue_without_burn_on_hit"
        for identifier in sorted(resources):
            yield dictionary.records[identifier], "conditional_benefit", {
                "condition_type": "resource_missing_policy", "resource_id": identifier, "resources": [identifier],
                "scope": "coin", "outcome": outcome, "trigger": "coin_flip", "source_text": policy[0].strip(),
            }
    exhausted = re.search(r"If this unit runs out of (.+?) mid(?:way through Skill use|-Skill), cancel all subsequent Coins and (Reload .+?)(?=(?-i: When )|$)", text, re.I)
    if exhausted:
        resources = resource_references(exhausted[1] + " " + exhausted[2], dictionary, pattern, source_hash)
        for identifier in sorted(resources):
            reload = next((rule for rule in dictionary.records[identifier]["rules"] if rule["action"] == "reload"), None)
            if reload:
                yield dictionary.records[identifier], "conditional_benefit", {
                    "condition_type": "resource_missing_policy", "resource_id": identifier, "resources": reload["resources"],
                    "scope": "subsequent_coins", "outcome": "cancel_subsequent_coins_and_reload", "event": "mid_skill_exhaustion",
                    "required_runtime_fact": "pool_exhaustion_confirmed",
                    "source_text": exhausted[0].strip(),
                }
    conversion = re.search(rf"Before Coin Use of a Coin that spends (?P<target>{pattern.pattern})\s*,\s*"
                           rf"if this unit does not have (?P<empty>{pattern.pattern})\s*,\s*consume (?P<sp>\d+) SP and "
                           rf"(?P<cost>\d+) (?P<source>{pattern.pattern})\s+to gain (?P<amount>\d+) (?P<output>{pattern.pattern})", text, re.I)
    if conversion and conversion["target"] == conversion["empty"] == conversion["output"]:
        output = _definition_resources(conversion["output"], dictionary, source_hash)
        source = _definition_resources(conversion["source"], dictionary, source_hash)
        if output and source and output[0]["mechanic_id"] != source[0]["mechanic_id"]:
            yield output[0], "convert", {**output[1], "condition_type": "resource_conversion", "trigger": "before_coin_use",
                                         "scope": "coin", "coin_index": None, "requirement": "output_resource_unavailable",
                                         "input": {**source[1], "amount": int(conversion["cost"])},
                                         "sp_cost": int(conversion["sp"]), "amount": int(conversion["amount"]),
                                         "source_text": conversion[0]}


def _refine_scaling(scale, units):
    operands = []
    for operand, status in zip(scale["operands"], scale["field_status"]["operands"], strict=True):
        refined = _refine_operand(operand, units)
        if refined.get("unit_evidence"):
            status["unit"] = "glossary_own_dimension"
        if refined["parameter"] == "status":
            refined = {**refined, "measurement": "current_stock", "current_stock": None}
        operands.append(refined)
    scale["operands"] = operands


def scoped_clause_scalings(body, trigger, names, units):
    """Parse complete component clauses after the caller has bound source scope."""
    if cracked := _CRACKED_COIN_PENALTY.fullmatch(body):
        operand = {"parameter": "cracked_coin_count", "unit": "coin", "recipient": "self"}
        scale = {"condition_type": "parameter_scaling", "operands": [operand], "step": 1,
                 "step_source": "per_unit_wording", "bonus_per_step": -int(cracked[1]), "min_bonus": -int(cracked[2]),
                 "max_bonus": None, "output_unit": "base_power", "scope": "this_skill", "source_excerpt": body,
                 "field_status": {"operands": [{"parameter": "source_stated", "unit": "source_stated",
                                                 "recipient": "implicit_skill_owner"}]}}
        yield "Base Power", "modify_power", "self", {"other_value_unit": "base_power"}, [scale]
        return
    for operation, unit, output, scale, conditions, _, selector, gates in (
        *clause_scalings(body, trigger, names), *_resource_clause_scalings(body, trigger, names, units, ()),
    ):
        _refine_scaling(scale, units)
        related = [operand.get("mechanic") for operand in scale["operands"]]
        name = output or (related[0] if len(related) == 1 and related[0] else None)
        name = name or ("Damage" if operation == "modify_damage" else unit.replace("_", " ").title()
                        if operation == "modify_power" else None)
        if name:
            recipient = "enemy" if operation == "apply" else "ally" if selector else "self"
            yield name, operation, recipient, {"recipient_selector": selector, "other_value_unit": unit}, [
                *gates, *conditions, scale,
            ]


def clause_scalings(body, trigger, names, gate=(), *, passive_summary=False):
    """Return only complete local clauses or explicitly delimited independent bonuses."""
    text = COIN_BOUNDARY.sub("", body.strip()).strip()
    text = _HEADER.sub("", text, count=1)
    context = list(gate)
    if random_target := re.match(r"^Targets randomly\s+", text, re.I):
        text = text[random_target.end():]
        context.append({"condition_type": "random_target"})
    text = text.rstrip().removesuffix(".").rstrip()
    if passive_summary:
        text = _PASSIVE_DAMAGE_LABEL.sub("", text)
    selector = _SELECTOR.match(text)
    if selector:
        text = text[selector.end():]
    if inline := _INLINE.match(text):
        event = _TRIGGER_LABELS[inline[1].lower()]
        if trigger is not None and trigger != event:
            return
        trigger, text = event, text[inline.end():]
    if threshold := _EXPLICIT_THRESHOLD.match(text):
        context.append({
            "condition_type": "target_status_at_least", "mechanic": names[threshold["status"].casefold()],
            "amount": int(threshold["amount"]), "unit": threshold["unit"].lower(),
        })
        text = text[threshold.end():]
    if speed := _SPEED.match(text):
        context.append({
            "condition_type": "owner_faster_than_target",
            "target_scope": speed["target"].lower().replace(" ", "_"),
            "minimum_difference": int(speed["gap"]) if speed["gap"] else None,
            "source_text": speed[0].strip().rstrip(","),
        })
        text = text[speed.end():]
        if wrapped := _SPEED_WRAPPER.fullmatch(text):
            text = wrapped["body"]
            if not text.casefold().startswith(wrapped["power"].casefold()):
                return
    listed = text.lower().startswith("apply the following effects: - ")
    if listed:
        parts = _BULLETS.split(text[len("Apply the following effects: - "):])
    else:
        # A complete capped gain followed by a separate next-turn gain in a bracketed effect.
        trailing = _FOLLOWING_GAIN.fullmatch(text) if trigger is not None and not gate and not context else None
        independent = trailing and trailing["effect"].lower().startswith("gain ") and trailing["new_status"].casefold() in names
        parts = [trailing["effect"] if independent else text]
    for part in parts:
        existing_poise = _coin_power_condition(part, trigger)
        if existing_poise and "step" in existing_poise:
            continue
        result = _bonus_clause(part, names)
        if result is not None:
            yield (*result, trigger, selector["selector"] if selector else None, context)


def _resource_clause_scalings(body, trigger, names, units, gate):
    text = COIN_BOUNDARY.sub("", body.strip()).strip()
    text = _HEADER.sub("", text, count=1).strip().removesuffix(".")
    context = list(gate)
    if random_target := re.match(r"^Targets randomly\s+", text, re.I):
        text = text[random_target.end():]
        context.append({"condition_type": "random_target"})
    if inline := _INLINE.match(text):
        event = _TRIGGER_LABELS[inline[1].lower()]
        if trigger is not None and trigger != event:
            return
        trigger, text = event, text[inline.end():]
    for parsed, conditions in _resource_scalings(text, names, units):
        yield (*parsed, trigger, None, [*context, *conditions])


def scaling_effects(slug, snapshot, components, *, group, entity_type, text_key, segments, passive_context,
                    named_statuses=(), resource_units=None):
    names = {name.casefold(): name for name in (*named_statuses, *CORE_STATUSES) if name}
    effects = []
    for index, component in enumerate(components):
        text = component.get(text_key) or ""
        if not _PER_STEP.search(text):
            continue
        key = f"{slug}:{group}:{index}"
        passive = entity_type in {"identity_passive", "ego_passive"}
        gate, remainder = passive_context(component, text) if passive else ([], text)
        for ordinal, trigger, body, original in segments(text):
            # In an unmarked passive prefix, the name and resource requirement are header metadata.
            if ordinal == 0 and body == text[:len(body)] and remainder != text:
                header_length = len(text) - len(remainder)
                body = body[header_length:].lstrip()
            base = clause_scalings(
                body, trigger, names, gate,
                passive_summary=passive and re.match(r"^\[\s*(?:Self|Ally|Enemy)\s*\]", original, re.I) is not None,
            )
            resource_trigger = trigger or ("coin_start" if original.startswith("[Coin Start]") else None)
            resource = (_resource_clause_scalings(body, resource_trigger, names, resource_units, gate)
                        if resource_units is not None else ())
            for number, (effect_type, unit, result, scale, extra, event, selector, conditions) in enumerate((*base, *resource)):
                relevant = [operand.get("mechanic") for operand in scale["operands"]]
                mechanic = result or (relevant[0] if len(relevant) == 1 and relevant[0] else scale["operands"][0]["parameter"])
                marker = hashlib.sha256(f"{key}\0{ordinal}\0{number}\0{original}".encode()).hexdigest()[:20]
                if resource_units is not None:
                    _refine_scaling(scale, resource_units)
                scale["field_status"].update(
                    trigger="source_stated" if event else "unknown",
                    recipient="source_stated" if selector else "unknown" if passive else "implicit_skill_owner",
                )
                effects.append(MechanicEffect(
                    effect_id=f"scaling-status-{marker}", source_component_key=key, source_entity_type=entity_type,
                    source_text=original, mechanic=mechanic, effect_type=effect_type,
                    recipient=("enemy" if effect_type == "apply" else "ally" if selector
                               else "unknown" if passive else "self"), recipient_selector=selector,
                    other_value_unit=unit, trigger=event, conditions=[*conditions, *extra, scale],
                    conditions_status="parsed_candidate", source_group=group, source_clause_index=ordinal,
                    source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=(snapshot.get("source_snapshot") or {}).get("sha256"),
                    source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                    ambiguity_notes="Text-derived scaling. Rounding, battle activation and target standard are unverified.",
                ))
    return effects
