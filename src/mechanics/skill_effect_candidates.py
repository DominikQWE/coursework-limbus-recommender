"""Extract attributable status actions from the pinned Skill and Coin text."""

import hashlib
import re

from src.mechanics.effect_contract import MechanicEffect


CORE_STATUSES = ("Bleed", "Burn", "Tremor", "Rupture", "Sinking", "Poise", "Charge")
TRIGGERS = {label: label.lower().replace(" ", "_") for label in (
    "On Use", "On Hit", "On Hit without Cracking", "Heads Hit", "Tails Hit", "Combat Start",
    "Before Attack", "Clash Win", "Clash Lose", "Attack End", "On Crit",
)}
MARKER = re.compile(r"\[([^\[\]]+)\]")
COIN_BOUNDARY = re.compile(r"\s+\d+\s*\.\s*$")

_EXPANSION_NAMES = {name.casefold(): name for name in CORE_STATUSES if name != "Poise"}
_STATUS = "|".join(_EXPANSION_NAMES)
_AMOUNT = rf"\+?(?P<amount>[1-9]\d*)\s+(?P<status>{_STATUS})(?:\s+(?P<unit>Count|Potency))?"
_ACTION_LIST = re.compile(
    rf"(?P<verb>Gain|Inflict|Consume)\s+(?P<items>{_AMOUNT}(?:\s+and\s+\+?[1-9]\d*\s+"
    rf"(?:{_STATUS})\s+(?:Count|Potency))*)"
    r"(?P<target>\s+(?:on|to) (?:self|target))?", re.I,
)
_ITEM = re.compile(_AMOUNT, re.I)
_ALLY_GRANT = re.compile(
    rf"(?P<selector>(?:1|one) ally(?: (?:with|that has) the (?:lowest|highest) (?:max HP|HP|SP|Charge Count))?"
    rf"|a random ally) gains?\s+{_AMOUNT}\s*(?P<event>at (?:Attack End|Turn Start|Turn End))?", re.I,
)
_ALLY_KILL_GRANT = re.compile(
    rf"When (?P<selector>1 ally that has the lowest Charge Count) kills an enemy, the ally gains\s+{_AMOUNT}"
    r"\s*\(once per turn,\s*(?P<priority>prioritizes allies that consume or gain Charge)\s*\)", re.I,
)
_DEPLOYED_HEADS = re.compile(
    rf"When the #(?P<slot>[1-9]\d*) Sinner to be Deployed Heads Hits, inflict\s+{_AMOUNT}", re.I,
)
_EXPLICIT_THRESHOLD = re.compile(
    rf"^If (?:the )?target has\s+(?P<amount>[1-9]\d*)\+\s+(?P<status>{_STATUS})\s+"
    r"(?P<unit>Count|Potency)\s*,\s*", re.I,
)
_PASSIVE_EVENT = re.compile(
    r"^(?:(?P<timed>Combat Start|Combat End|Encounter Start|Turn Start|Turn End|Attack End):"
    r"|(?P<event>Upon defeating an enemy|When attacked|After losing a clash),)\s+", re.I,
)
_PASSIVE_EVENT_IDS = {
    "upon defeating an enemy": "on_kill", "when attacked": "when_attacked", "after losing a clash": "clash_lose",
}
_PASSIVE_SUMMARY = re.compile(rf"^(?:{_STATUS})\s+(?:Count|Potency)\s+\+\d+\s+", re.I)
_LIMIT = re.compile(r"\s*\((once|twice|[1-9]\d* times?) per (turn|encounter|skill)\)$", re.I)
_MORE_TRIGGERS = {label: label.lower().replace(" ", "_") for label in (
    "Turn Start", "Turn End", "Encounter Start", "Combat End", "Before Use", "Skill End",
)}

FIXED_EFFECT_PREFIX = "fixed-effect-"
_FIXED_TRIGGERS = TRIGGERS | _MORE_TRIGGERS | {
    "On Ally Kill": "on_ally_kill", "Coin Start": "coin_start", "Current Coin Attack End": "current_coin_attack_end",
}
_AMOUNT_UNIT = re.compile(r"\s+(Count|Potency|Stack)$", re.I)
_STOCK_GATE = re.compile(
    r"^(?:If (?:(?:the )?(?P<target>main target|target)|(?P<owner>this unit|self)) has|(?P<at>At))\s+"
    r"(?P<amount>[1-9]\d*)\+\s+(?P<stock>[^,;:]+)\s*[:,]\s+", re.I,
)
_TARGET_STATE = re.compile(r"^If (?:the )?target is (?P<state>Staggered or defeated|Staggered|defeated),\s+", re.I)
_FIXED_POWER = r"(?:Coin|Clash|Final|Base) Power|Atk Weight|Attack Weight"
_FIXED_BONUS = re.compile(
    rf"(?:Gain\s+)?(?:additional\s+)?(?:(?P<power>{_FIXED_POWER})\s*\+(?P<power_amount>[1-9]\d*)"
    rf"|\+(?P<front_amount>[1-9]\d*)\s+(?P<front_power>{_FIXED_POWER}))"
    r"|(?:Deal\s+)?\+(?P<damage>\d+(?:\.\d+)?)%\s+damage(?P<crit> on Critical Hit)?", re.I,
)
_FIXED_SPEND = re.compile(r"^(?:Consume|Spend)\s+(?P<amount>[1-9]\d*)\s+(?P<stock>.+?)\s+to\s+", re.I)
_NEXT_GATE = re.compile(r"(?:;\s*|\s+)(?=(?:If (?:the )?(?:main target|target|this unit|self) has\b|At \d+\+ ))", re.I)
_FIXED_ACTION = re.compile(r"^(Gain|Inflict|Apply|Give|Grant)\s+(.+)$", re.I)
_ACTION_ITEM = re.compile(r"\+?(?P<amount>[1-9]\d*)\s+(?P<name>.+)", re.I)
_LIST_SEPARATOR = re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+(?=\+?\d+\s)", re.I)
_DURATION = re.compile(r"\b(this turn and next turn|next turn|this turn)$", re.I)
_DESTINATION = re.compile(r"\s+(?:on|to|against(?=\s+(?:the )?attacker\b))\s+(?!self\s*,)(?P<selector>.+)$", re.I)
_TARGET_SELECTOR = re.compile(r"(?:the )?(?P<target>main target|target|all targets)|all enemies|[1-9]\d* random enem(?:y|ies)|a random enemy", re.I)
_ALLY_SELECTOR = re.compile(
    r"(?:all (?:other )?allies|the (?:fastest|slowest) ally|(?:[1-9]\d*|one|a|the|an) (?:random )?(?:other )?(?:\"[^\"]+\" )?"
    r"(?:all(?:y|ies)|allied Identit(?:y|ies))(?: (?:with|that has|that have) the (?:lowest|least|highest|fastest|slowest) "
    r"(?:max HP|current HP|HP(?: percentage)?|SP|Speed|Charge Count))?|(?:[1-9]\d* )?allies adjacent to this unit on the Dashboard)", re.I,
)
_PASSIVE_GRANT = re.compile(r"(?P<selector>.+?)(?:,\s*on (?P<event>Clash Win|Evade),)?\s+gains?\s+(?P<items>.+)", re.I)
_PASSIVE_KILL = re.compile(r"^After an enemy is defeated,\s+", re.I)
_RESONANCE_GATE = re.compile(
    r"(?:(?P<highest>highest)(?:\s+|$))?(?P<sin>Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy)?\s*"
    r"(?P<mode>A-Reson\.?|Absolute Resonance|Reson\.?|Resonance)", re.I,
)
_SUBJECT_SCOPE = re.compile(r"\s+on\s+(self|this unit|(?:the )?main target|(?:the )?target)$", re.I)


def _fixed_status(text, names, units):
    text = text.strip()
    match = _AMOUNT_UNIT.search(text)
    name = names.get((text[:match.start()] if match else text).casefold())
    if name is None:
        return None
    evidence = units.get(name) if match is None else None
    unit = match[1].lower() if match else evidence["unit"] if evidence else None
    return name, unit, evidence


def _stock_threshold(text, names, units, passive):
    gate = _STOCK_GATE.match(text)
    if gate is None:
        return None
    stock = gate["stock"].strip()
    resonance = stock[1:-1] if stock.startswith("(") and stock.endswith(")") else stock
    if gate["at"] and (res := _RESONANCE_GATE.fullmatch(resonance)):
        if not (res["highest"] or res["sin"]):
            return None
        condition = {"condition_type": "sin_requirement", "mechanic": "Sin Resonance",
                     "activation_type": "absolute_res" if res["mode"].lower().startswith(("a-", "absolute")) else "res",
                     "amount": int(gate["amount"]), "sin": res["sin"].capitalize() if res["sin"] else None,
                     "selection": "highest" if res["highest"] else None, "status": "candidate",
                     "source_text": gate[0].strip().rstrip(",:")}
        return condition, text[gate.end():]
    scope = _SUBJECT_SCOPE.search(stock)
    if scope and not gate["at"]:
        return None
    target = (gate["target"] or (scope[1] if scope else "")).lower().removeprefix("the ")
    if scope:
        stock = stock[:scope.start()]
    if passive and gate["at"] and scope is None:
        return None
    status = _fixed_status(stock, names, units)
    if status is None:
        return None
    mechanic, unit, evidence = status
    same_target = target in {"target", "main target"}
    condition = {
        "condition_type": "target_status_at_least" if same_target else "self_status_at_least",
        "mechanic": mechanic, "amount": int(gate["amount"]), "unit": unit,
        "target_scope": target.replace(" ", "_") if same_target else "self",
        "source_text": gate[0].strip().rstrip(",:"),
    }
    if gate["at"] and not scope:
        condition["scope_basis"] = "implicit_skill_owner"
    if evidence:
        condition["unit_evidence"] = evidence
    return condition, text[gate.end():]


def _fixed_bonuses(text, threshold, names, units):
    spend = None
    if instruction := _FIXED_SPEND.match(text):
        if threshold is not None and threshold["condition_type"] != "self_status_at_least":
            return None
        stock = re.sub(r"\s+on (?:self|this unit)$", "", instruction["stock"], flags=re.I)
        resource = _fixed_status(stock, names, units)
        if (resource is None or resource[1] is None or
                threshold is not None and resource[:2] != (threshold["mechanic"], threshold["unit"])):
            return None
        spend = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "fixed",
                 "mechanic": resource[0], "unit": resource[1], "recipient": "self", "spender": "source_unit",
                 "requested_amount": int(instruction["amount"]), "max_spend": None, "current_stock": None,
                 "actual_spent": None, "source_text": text[:instruction.end("stock")]}
        text = text[instruction.end():]
    if threshold is None and spend is None:
        return None
    bonuses = [_FIXED_BONUS.fullmatch(part) for part in re.split(r"\s+and\s+", text, flags=re.I)]
    if not all(bonuses):
        return None
    effects = []
    conditions = ([threshold] if threshold else []) + ([spend] if spend else [])
    if spend:
        effects.append(dict(mechanic=spend["mechanic"], effect_type="consume", recipient="self",
                            other_value=spend["requested_amount"], other_value_unit=spend["unit"],
                            conditions=conditions))
    for bonus in bonuses:
        power = (bonus["power"] or bonus["front_power"] or "").lower()
        unit = "attack_weight" if power == "atk weight" else power.replace(" ", "_") if power else "damage_percent"
        value = bonus["power_amount"] or bonus["front_amount"] or bonus["damage"]
        bonus_conditions = list(conditions)
        if bonus["crit"]:
            bonus_conditions.append({"condition_type": "critical_hit", "source_text": bonus["crit"].strip()})
        effects.append(dict(mechanic=(threshold or spend)["mechanic"], effect_type="conditional_benefit", recipient="self",
                            other_value=float(value) if "." in value else int(value), other_value_unit=unit,
                            conditions=bonus_conditions))
    return effects


def _fixed_destinations(selector, *, structured_selectors=False):
    if not selector:
        return None
    from src.mechanics.resource_rules import source_ally_selection

    destinations = []
    for part in re.split(r"(?<=self)\s+and\s+(?:to |on )?", selector, flags=re.I):
        part = part.strip()
        lower = part.lower()
        if lower == "self":
            destinations.append(("self", None))
        elif structured_selectors and lower in {"attacker", "the attacker"}:
            destinations.append(("enemy", "attacker"))
        elif structured_selectors and lower in {"said target", "the said target", "the enemy"}:
            destinations.append(("target", "target"))
        elif match := _TARGET_SELECTOR.fullmatch(part):
            destinations.append(("target", match["target"].lower().replace(" ", "_")) if match["target"] else ("enemy", part))
        elif structured_selectors and (selection := source_ally_selection(part)) and selection["source_fragment"] == part:
            destinations.append(("ally", part))
        elif _ALLY_SELECTOR.fullmatch(part):
            destinations.append(("all_allies" if lower.startswith("all ") else "ally", part))
        else:
            return None
    return destinations


def _directed_actions(text, conditions, trigger, names, units, *, allow_unknown_trigger=False, structured_selectors=False):
    action = _FIXED_ACTION.fullmatch(text)
    if action is None or trigger is None and not allow_unknown_trigger:
        return None
    verb, rest = action[1].lower(), action[2]
    conditions = list(conditions)
    destination = _DESTINATION.search(rest)
    if destination:
        rest, selector = rest[:destination.start()].strip(), destination["selector"].strip()
    else:
        selector = None
    for field in ("action", "selector"):
        content = rest if field == "action" else selector or ""
        if duration := _DURATION.search(content):
            if any(condition["condition_type"] == "application_timing" for condition in conditions):
                return None
            conditions.append({"condition_type": "application_timing", "source_text": duration[0]})
            if field == "action":
                rest = content[:duration.start()].strip()
            else:
                selector = content[:duration.start()].strip()
    if selector is None:
        if not conditions or verb not in {"gain", "inflict"}:
            return None
        destinations = [("self" if verb == "gain" else "enemy", None)]
    else:
        destinations = _fixed_destinations(selector, structured_selectors=structured_selectors)
    if not destinations or (verb == "gain" and destinations != [("self", None)]):
        return None
    effects = []
    for part in _LIST_SEPARATOR.split(rest):
        item = _ACTION_ITEM.fullmatch(part)
        status = _fixed_status(item["name"], names, units) if item else None
        if status is None:
            return None
        name, unit, evidence = status
        value = int(item["amount"])
        values = ({f"{unit}_delta": value} if unit in {"potency", "count"}
                  else {"other_value": value, "other_value_unit": unit or "source_value"})
        for recipient, target in destinations:
            context = list(conditions)
            if structured_selectors and target and recipient in {"ally", "all_allies"}:
                from src.mechanics.resource_rules import source_ally_selection

                if selection := source_ally_selection(target):
                    context.append({"condition_type": "recipient_selection", "selection": selection})
            if evidence:
                context.append({"condition_type": "source_unit_evidence", **evidence})
            effects.append(dict(mechanic=name, effect_type="gain" if verb == "gain" or (recipient == "self" and verb == "apply")
                                else "apply", recipient=recipient, recipient_selector=target,
                                conditions=context, **values))
    return effects


def _fixed_clause(body, trigger, names, units, *, passive, status_tag, source_context=(), implicit_targets=False,
                  structured_selectors=False):
    text = body.strip()
    # The trailing LimbusDeck labels do not carry amounts or act as additional actions.
    while tag := status_tag.search(text):
        text = text[:tag.start()].strip()
    text = COIN_BOUNDARY.sub("", text).strip().removesuffix(".").strip()
    conditions = []
    if limit := _LIMIT.search(text):
        number, period = limit.groups()
        words = {"once": 1, "twice": 2}
        count = words[number.lower()] if number.lower() in words else int(number.split()[0])
        conditions.append({"condition_type": "activation_limit", "count": count, "period": period.lower(),
                           "source_text": limit[0].strip()})
        text = text[:limit.start()].strip().removesuffix(".").strip()
    if passive:
        timing = None
        if event := _PASSIVE_EVENT.match(text):
            timing = (_PASSIVE_EVENT_IDS[event["event"].casefold()] if event["event"]
                      else event["timed"].lower().replace(" ", "_"))
        elif event := _PASSIVE_KILL.match(text):
            timing = "on_enemy_defeated"
        if timing:
            if trigger and trigger != timing:
                return None
            trigger, text = timing, text[event.end():]
        if (grant := _PASSIVE_GRANT.fullmatch(text)) and _ALLY_SELECTOR.fullmatch(grant["selector"]):
            event = grant["event"].lower().replace(" ", "_") if grant["event"] else None
            if event and trigger and event != trigger:
                return None
            trigger = trigger or event
            text = f"Apply {grant['items']} to {grant['selector']}"

    effects = []
    parts = _NEXT_GATE.split(text)
    if len(parts) > 1 and (conditions or not _STOCK_GATE.match(parts[0])):
        return None
    for part in parts:
        context = [*source_context, *conditions]
        if parsed := _stock_threshold(part, names, units, passive):
            threshold, part = parsed
            if bonuses := _fixed_bonuses(part, threshold, names, units):
                effects.extend({**row, "conditions": [*context, *row["conditions"]]} for row in bonuses)
                continue
            context.append(threshold)
        elif state := _TARGET_STATE.match(part):
            context.append({"condition_type": "target_state", "source_text": state[0].strip().rstrip(",")})
            part = part[state.end():]
        if implicit_targets and not context and trigger:
            context.append({"condition_type": "source_action_scope", "basis": "explicit_event_and_action_verb"})
        actions = _directed_actions(part, context, trigger, names, units, allow_unknown_trigger=bool(source_context),
                                    structured_selectors=structured_selectors)
        if actions is None:
            return None
        effects.extend(actions)
    return trigger, effects


def fixed_source_actions(body, trigger, names, units, *, passive=False, source_context=(), implicit_targets=False,
                         structured_selectors=False):
    """Reuse the fixed clause grammar on a separately scoped source row."""
    if body.startswith(("-", "•")):
        return None
    tag = re.compile(r"(?!)")  # Source rows exclude the catalogue badges.
    return _fixed_clause(body, trigger, names, units, passive=passive, status_tag=tag, source_context=source_context,
                         implicit_targets=implicit_targets, structured_selectors=structured_selectors)


_STATUS_GATE = re.compile(
    r"(?:the )?(?P<owner>this unit|self|main target|target|said ally|selected ally|attacker)\s+"
    r"(?P<verb>has|does not have|has no)\s+"
    r"(?:(?P<bound>at least|at most|less than|fewer than|more than|exactly)\s+)?"
    r"(?:(?P<amount>\d+)(?P<suffix>[+-]|\s+or\s+(?:more|less))?\s+)?"
    r"(?P<status>.+?)(?:\s+(?P<unit>Potency|Count|Stack))?", re.I,
)
_SPEED_GATE = re.compile(
    r"this unit['’]s Speed is faster than (?:the )?target['’]s"
    r"(?: by (\d+) or more)?", re.I,
)
_SPEED_THRESHOLD = re.compile(r"(?:at )?(\d+)\+ Speed", re.I)
_SP_THRESHOLD = re.compile(r"(?:at )?(-?\d+)(\+)? SP", re.I)
_STATE_GATE = re.compile(r"(?:the )?(this unit|self|main target|target) is (staggered|defeated)", re.I)
_HP_GATE = re.compile(r"(?:(?:the )?(target|main target|this unit|self)['’]s HP is|(?:the )?"
                      r"(target|main target|this unit|self) has)\s+"
                      r"(below|above|less than|more than|at least|at most)\s+(\d+)%\s*(?:HP)?", re.I)
_AT_STOCK = re.compile(r"At (.+) on (self|this unit|(?:the )?main target|(?:the )?target)", re.I)
_CONDITION_START = re.compile(r"^(If|Unless)\s+", re.I)


def _top_level_parts(text, separator):
    """Find delimiters outside explicit parentheses."""
    depth = 0
    parts = []
    start = 0
    for match in re.finditer(rf"\(|\)|{separator}", text, re.I):
        token = match[0]
        if token == "(":
            depth += 1
        elif token == ")":
            depth -= 1
            if depth < 0:
                return []
        elif depth == 0:
            parts.append(text[start:match.start()].strip())
            start = match.end()
    return [*parts, text[start:].strip()] if depth == 0 else []


def source_condition_tree(text, dictionary, digest, units):
    """Resolve only gates whose operands and recipients are identified by the source."""
    text = text.strip()
    if not text:
        return None
    if marker := _CONDITION_START.match(text):
        child = source_condition_tree(text[marker.end():], dictionary, digest, units)
        return {"not": child} if child and marker[1].lower() == "unless" else child
    if text.startswith("(") and text.endswith(")") and _top_level_parts(text[1:-1], r"(?!)"):
        return source_condition_tree(text[1:-1], dictionary, digest, units)
    operators = [(operation, _top_level_parts(text, rf"\s+{word}\s+(?!more\b|less\b)"))
                 for word, operation in (("or", "any"), ("and", "all"))]
    split = [(operation, parts) for operation, parts in operators if len(parts) > 1]
    if len(split) == 1:
        operation, parts = split[0]
        children = [source_condition_tree(part, dictionary, digest, units) for part in parts]
        if all(children):
            return {operation: children}
        subject = re.match(r"^((?:the )?(?:this unit|self|main target|target) (?:has|is))\s+", parts[0], re.I)
        if subject and children[0] and all(child is None for child in children[1:]):
            rest = [source_condition_tree(f"{subject[1]} {part}", dictionary, digest, units) for part in parts[1:]]
            if all(rest):
                return {operation: [children[0], *rest]}
    if text.casefold().startswith("not "):
        child = source_condition_tree(text[4:], dictionary, digest, units)
        return {"not": child} if child else None
    if speed := _SPEED_GATE.fullmatch(text):
        return {"difference_at_least": {"facts": ["self_speed", "target_speed"], "amount": int(speed[1] or 1)}}
    if speed := _SPEED_THRESHOLD.fullmatch(text):
        return {"fact": "self_speed", "op": "ge", "value": int(speed[1])}
    if sp := _SP_THRESHOLD.fullmatch(text):
        return {"fact": "self_sp", "op": "ge" if sp[2] else "eq", "value": int(sp[1])}
    if state := _STATE_GATE.fullmatch(text):
        scope = state[1].casefold().replace(" ", "_")
        scope = "self" if scope == "this_unit" else scope
        return {"fact": f"{scope}_{state[2].casefold()}", "value": True}
    if hp := _HP_GATE.fullmatch(text):
        scope = (hp[1] or hp[2]).casefold().replace(" ", "_")
        scope = "self" if scope == "this_unit" else scope
        operation = {"below": "lt", "less than": "lt", "above": "gt", "more than": "gt", "at least": "ge", "at most": "le"}
        return {"fact": f"{scope}_hp_percent", "op": operation[hp[3].casefold()], "value": int(hp[4])}
    if stock := _AT_STOCK.fullmatch(text):
        return source_condition_tree(f"{stock[2]} has {stock[1]}", dictionary, digest, units)
    if not (match := _STATUS_GATE.fullmatch(text)):
        return None
    name = match["status"].strip()
    definition = dictionary.resolve(name, digest)
    if not definition or (digest, definition["mechanic_id"]) in dictionary.conflicts:
        return None
    scope = match["owner"].casefold().replace(" ", "_")
    scope = {"this_unit": "self", "said_ally": "selected_ally"}.get(scope, scope)
    verb = match["verb"].casefold()
    if match["amount"] and verb != "has" or match["bound"] and (not match["amount"] or match["suffix"]):
        return None
    unit = match["unit"].lower() if match["unit"] else (units.get(definition["name"]) or {}).get("unit")
    if (match["amount"] and unit is None) or (match["unit"] and not match["amount"]):
        return None
    operand = {"recipient": scope, "mechanic_id": definition["mechanic_id"]}
    if match["amount"]:
        amount = int(match["amount"])
        bound = (match["bound"] or match["suffix"] or "exactly").strip().casefold()
        operand["unit"] = unit
        if bound in {"+", "or more", "at least", "exactly", "more than"}:
            operand["minimum"] = amount + (bound == "more than")
        if bound in {"-", "or less", "at most", "exactly", "less than", "fewer than"}:
            operand["maximum"] = amount - (bound in {"less than", "fewer than"})
    tree = {"status_at_recipient": operand}
    return tree if verb == "has" else {"not": tree}


def source_condition_clause(body, dictionary, digest, units):
    """Extract a gate at the beginning or the end without discarding an unsupported branch."""
    body = body.strip()
    parse = lambda text: source_condition_tree(text, dictionary, digest, units)
    parts = _top_level_parts(body, r"[:,]")
    if len(parts) >= 2 and (tree := parse(parts[0])):
        separator = re.search(r"[:,]", body[len(parts[0]):])
        return tree, body[len(parts[0]) + separator.end():].strip(), parts[0]
    for marker in re.finditer(r"\s+(?:if|unless)\s+", body, re.I):
        left = body[:marker.start()].strip()
        right = body[marker.start():].strip().rstrip(".")
        if left and (tree := parse(right)):
            return tree, left, right
    return None


def fixed_status_effects(slug, snapshot, components, *, group, entity_type, text_key, segments, passive_context,
                         skill_header, named_statuses, resource_units, baseline):
    """Refine complete status clauses and leave unrecognized clauses with the existing parser."""
    names = {name.casefold(): name for name in (*named_statuses, *CORE_STATUSES) if name}
    names_pattern = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    status_tag = re.compile(rf"\s+(?:{names_pattern})\s*\((?:Inflict|Boost)\)$", re.I)
    prior_by_clause = {}
    for effect in baseline:
        shift = effect.source_text.startswith("[") and effect.effect_id.startswith(("candidate-", "quantified-status-"))
        prior_by_clause.setdefault((effect.source_component_key, effect.source_clause_index + shift), []).append(effect)
    superseded = set()
    additions = []
    passive = entity_type in {"identity_passive", "ego_passive"}
    for index, component in enumerate(components):
        text = component.get(text_key) or ""
        key = f"{slug}:{group}:{index}"
        gate, remainder = passive_context(component, text) if passive else ([], text)
        markers = list(MARKER.finditer(text))
        for ordinal, trigger, body, original in segments(text):
            if not original.strip():
                continue
            if ordinal:
                marker = markers[ordinal - 1]
                end = markers[ordinal].start() if ordinal < len(markers) else len(text)
                original = text[marker.start():end].strip()
                trigger = _FIXED_TRIGGERS.get(marker[1].strip())
                if passive and marker[1].strip().casefold() in {"self", "ally", "enemy"}:
                    # A single display label before a complete ally grant is not its recipient.
                    label, _, detail = body.partition(" ")
                    if label.casefold() not in names or _PASSIVE_GRANT.fullmatch(detail.strip()) is None:
                        continue
                    body = detail.strip()
                elif trigger is None:
                    continue
            elif ordinal == 0 and text.startswith(body):
                body = body[len(text) - len(remainder):].strip() if passive else skill_header.sub("", body, count=1)
            parsed = _fixed_clause(body, trigger, names, resource_units, passive=passive, status_tag=status_tag)
            if parsed is None:
                continue
            timing, actions = parsed
            existing = prior_by_clause.get((key, ordinal), [])
            for part, action in enumerate(actions):
                conditions = [*gate, *action.pop("conditions")]
                digest = hashlib.sha256(f"{key}\0{ordinal}\0{part}\0{original}".encode()).hexdigest()[:20]
                effect = MechanicEffect(
                    effect_id=f"{FIXED_EFFECT_PREFIX}{digest}", source_component_key=key, source_entity_type=entity_type,
                    source_text=original, trigger=timing, conditions=conditions,
                    conditions_status="parsed_candidate" if conditions else "unparsed",
                    source_group=group, source_clause_index=ordinal, source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=(snapshot.get("source_snapshot") or {}).get("sha256"),
                    source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                    ambiguity_notes="Text-derived candidate. Battle activation and target standard are unknown.",
                    **action,
                )
                types = {effect.effect_type}
                if effect.effect_type in {"apply", "gain"}:
                    types.update(("modify_power", "protect"))
                similar = [row for row in existing if row.mechanic == effect.mechanic and row.effect_type in types
                           and row.effect_id not in superseded and not row.effect_id.startswith("scaling-status-")]
                exact = next((row for row in similar if row.effect_type == effect.effect_type
                              and _fixed_semantics(row) == _fixed_semantics(effect)), None)
                if exact:
                    continue
                old = next((row for row in similar if row.recipient == effect.recipient or {row.recipient, effect.recipient}
                            == {"enemy", "target"}), None)
                if old is None and len(actions) == 1 and len(similar) == 1:
                    old = similar[0]
                if old:
                    superseded.add(old.effect_id)
                additions.append(effect)
    return [row for row in baseline if row.effect_id not in superseded] + additions


def _fixed_semantics(effect):
    conditions = []
    for condition in effect.conditions:
        fields = {key: value for key, value in condition.items() if key not in {"source_text", "unit_evidence", "scope_basis"}}
        if fields.get("target_scope") in {"self", "target"}:
            fields.pop("target_scope")
        conditions.append(fields)
    return (effect.trigger, effect.recipient, effect.recipient_selector, effect.potency_delta, effect.count_delta,
            effect.other_value, effect.other_value_unit, conditions)


def _fixed_status_change(body, trigger, passive):
    """Recognize a complete quantified action rather than a prefix of a different rule."""
    body = COIN_BOUNDARY.sub("", body).strip().rstrip(".").strip()
    conditions = []
    if limit := _LIMIT.search(body):
        number, period = limit.groups()
        count = {"once": 1, "twice": 2}.get(number.casefold())
        count = int(number.split()[0]) if count is None else count
        conditions.append({"condition_type": "activation_limit", "count": count, "period": period.lower()})
        body = body[:limit.start()].strip().rstrip(".").strip()
    if passive and trigger is None and (event := _PASSIVE_EVENT.match(body)):
        trigger = (_PASSIVE_EVENT_IDS[event["event"].casefold()] if event["event"]
                   else event["timed"].lower().replace(" ", "_"))
        body = body[event.end():]

    if passive and (grant := _ALLY_GRANT.fullmatch(body)) and grant["unit"]:
        if grant["event"]:
            if trigger is not None:
                return
            trigger = grant["event"][3:].lower().replace(" ", "_")
        yield grant, "apply", "ally", grant["selector"], trigger, conditions
        return
    if passive and trigger is None and (grant := _ALLY_KILL_GRANT.fullmatch(body)) and grant["unit"]:
        yield grant, "apply", "ally", grant["selector"], "on_ally_kill", [
            {"condition_type": "activation_limit", "count": 1, "period": "turn"},
            {"condition_type": "recipient_priority", "source_text": grant["priority"]},
        ]
        return
    if passive and trigger is None and (hit := _DEPLOYED_HEADS.fullmatch(body)) and hit["unit"]:
        yield hit, "apply", "enemy", None, "deployed_ally_heads_hit", [
            *conditions, {"condition_type": "trigger_actor_deployment_order", "slot": int(hit["slot"])},
        ]
        return

    has_limit = bool(conditions)
    if requirement := _EXPLICIT_THRESHOLD.match(body):
        conditions.append({"condition_type": "target_status_at_least",
                           "mechanic": _EXPANSION_NAMES[requirement["status"].casefold()],
                           "amount": int(requirement["amount"]), "unit": requirement["unit"].lower()})
        body = body[requirement.end():]

    action = _ACTION_LIST.fullmatch(body)
    if not action or trigger is None:
        return
    items = list(_ITEM.finditer(action["items"]))
    # A shared cap on coordinated actions needs its own reviewed scope.
    if len(items) > 1 and has_limit:
        return
    verb = action["verb"].lower()
    target = (action["target"] or "").lower()
    if verb in {"gain", "consume"} and target.endswith("target"):
        return
    if verb == "inflict":
        recipient = "self" if target.endswith("self") else "enemy"
        effect_type = "apply"
    else:
        recipient = "self"
        effect_type = verb
    for match in items:
        if match["unit"]:
            yield match, effect_type, recipient, None, trigger, conditions


def quantified_status_effects(slug, snapshot, components, *, group, entity_type, text_key, baseline, passive_gate):
    """Add explicit Count/Potency mutations missed by the existing component parser."""
    effects = []
    existing = {(row.source_component_key,
                 row.source_clause_index - 1 if row.effect_id.startswith("mechanic:") and row.source_text.startswith("[")
                 else row.source_clause_index, row.trigger, row.mechanic, row.effect_type,
                 row.recipient, row.potency_delta, row.count_delta, row.other_value_unit, row.other_value)
                for row in baseline}
    for index, item in enumerate(components):
        text = item.get(text_key) or ""
        key = f"{slug}:{group}:{index}"
        passive = entity_type in {"identity_passive", "ego_passive"}
        markers = list(MARKER.finditer(text))
        segments = []
        if not markers and passive:
            segments.append((0, None, text, text))
        for ordinal, marker in enumerate(markers):
            end = markers[ordinal + 1].start() if ordinal + 1 < len(markers) else len(text)
            body = text[marker.end():end].strip()
            original = text[marker.start():end].strip()
            trigger = TRIGGERS.get(marker[1]) or _MORE_TRIGGERS.get(marker[1])
            if trigger is not None:
                segments.append((ordinal, trigger, body, original))
            elif passive and marker[1].strip().lower() in {"self", "ally", "enemy"} and _PASSIVE_SUMMARY.match(body):
                segments.append((ordinal, None, _PASSIVE_SUMMARY.sub("", body), original))
        for ordinal, trigger, body, original in segments:
            for part, (match, effect_type, recipient, selector, timing, conditions) in enumerate(
                _fixed_status_change(body, trigger, passive)
            ):
                name = _EXPANSION_NAMES[match["status"].casefold()]
                unit, amount = match["unit"].lower(), int(match["amount"])
                potency = amount if unit == "potency" and effect_type != "consume" else None
                count = amount if unit == "count" and effect_type != "consume" else None
                spent_unit, spent = (unit, amount) if effect_type == "consume" else (None, None)
                signature = (key, ordinal, timing, name, effect_type, recipient, potency, count, spent_unit, spent)
                if signature in existing:
                    continue
                digest = hashlib.sha256(f"{key}\0{ordinal}\0{part}\0{original}".encode()).hexdigest()[:20]
                gate = passive_gate(item, text) if passive else []
                provenance = snapshot.get("source_snapshot") or {}
                effects.append(MechanicEffect(
                    effect_id=f"quantified-status-{digest}", source_component_key=key, source_entity_type=entity_type,
                    source_text=original, mechanic=name, effect_type=effect_type, recipient=recipient,
                    recipient_selector=selector, potency_delta=potency, count_delta=count, other_value=spent,
                    other_value_unit=spent_unit, trigger=timing, conditions=[*gate, *conditions],
                    conditions_status="parsed_candidate" if gate or conditions else "unparsed",
                    source_group=group, source_clause_index=ordinal, source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=provenance.get("sha256"), source_standard=snapshot.get("source_standard"),
                    target_standard=snapshot.get("target_standard"),
                    ambiguity_notes="Source-text candidate. Passive activation, coin timing and target standard need review.",
                ))
                existing.add(signature)
    return effects


def skill_effects(slug, snapshot, named_statuses=(), *, source_group="skills", entity_type="identity_skill"):
    names = {name.casefold(): name for name in (*named_statuses, *CORE_STATUSES) if name}
    names_pattern = "|".join(re.escape(name) for name in sorted(names, key=len, reverse=True))
    unit = r"(?:\s+(?P<unit>Count|Potency|Stack))?(?![\w-])"
    action = re.compile(
        rf"^(?P<verb>Inflict|Gain|Apply)\s*\+?(?P<amount>\d+)\s+(?P<status>{names_pattern}){unit}", re.I,
    )
    threshold = re.compile(
        rf"^If (?:the )?target has\s+(?P<threshold>\d+)\+\s+(?P<status>{names_pattern}){unit}\b\s*,\s*", re.I,
    )
    benefits = re.compile(r"^(?:Coin Power|Clash Power|Final Power|Base Power|deal\b)", re.I)
    effects = []
    for index, skill in enumerate(snapshot.get("skills") or []):
        text = skill.get("effects_text") or ""
        markers = list(MARKER.finditer(text))
        for clause_index, marker in enumerate(markers):
            trigger = TRIGGERS.get(marker[1])
            if not trigger:
                continue
            end = markers[clause_index + 1].start() if clause_index + 1 < len(markers) else len(text)
            body = COIN_BOUNDARY.sub("", text[marker.end():end].strip())
            condition = threshold.match(body)
            body_after_condition = body[condition.end():] if condition else body
            match = action.match(body_after_condition)
            if match is None and not (condition and benefits.match(body_after_condition)):
                continue
            name = names[(match or condition)["status"].casefold()]
            conditions = []
            if condition:
                conditions.append({"condition_type": "target_status_at_least", "mechanic": names[condition["status"].casefold()],
                                   "amount": int(condition["threshold"]), "unit": (condition["unit"] or "potency").lower()})
            values = {}
            if match:
                verb, kind, amount = match["verb"].casefold(), (match["unit"] or "").casefold(), int(match["amount"])
                if verb == "apply":
                    targets = body_after_condition[match.end():]
                    if not re.match(r"^\s+(?:on|to) self\b", targets, re.I):
                        continue
                    recipients = [("gain", "self", None)]
                    if re.search(r"\band \d+ other [^.]*\ballied Identit(?:y|ies)\b", targets, re.I):
                        recipients.append(("apply", "ally", targets.strip()))
                else:
                    recipients = [("apply", "enemy", None)] if verb == "inflict" else [("gain", "self", None)]
                if kind == "count":
                    values["count_delta"] = amount
                elif kind == "potency" or (name in CORE_STATUSES and name != "Charge" and not kind):
                    values["potency_delta"] = amount
                else:
                    values.update(other_value=amount, other_value_unit=kind or "source_value")
            else:
                recipients = [("conditional_benefit", "self", None)]
            component = f"{slug}:{source_group}:{index}"
            original = f"{marker[0]} {body}"
            for effect_type, recipient, selector in recipients:
                digest = hashlib.sha256(f"{component}\0{clause_index}\0{recipient}\0{original}".encode()).hexdigest()[:20]
                effects.append(MechanicEffect(
                    effect_id=f"candidate-{digest}", source_component_key=component, source_entity_type=entity_type,
                    source_text=original, mechanic=name, effect_type=effect_type, recipient=recipient, recipient_selector=selector,
                    trigger=trigger, conditions=conditions, conditions_status="parsed_candidate" if conditions else "unparsed",
                    source_group=source_group, source_clause_index=clause_index, source_url=snapshot.get("source_url"),
                    source_snapshot_sha256=(snapshot.get("source_snapshot") or {}).get("sha256"),
                    source_standard=snapshot.get("source_standard"), target_standard=snapshot.get("target_standard"),
                    ambiguity_notes="Candidate clause; shared target, timing, selectors and other effects may require review.",
                    **values,
                ))
    return effects


def status_links(effects_by_owner):
    """Join observed enemy-status sources to explicit enemy-status thresholds."""
    supplies = {}
    for owner, effects in effects_by_owner.items():
        for effect in effects:
            if effect.effect_type == "apply" and effect.recipient == "enemy":
                if effect.potency_delta is not None:
                    supplies.setdefault((effect.mechanic, "potency"), []).append((owner, effect))
                if effect.count_delta is not None:
                    supplies.setdefault((effect.mechanic, "count"), []).append((owner, effect))
    links = []
    for owner, effects in effects_by_owner.items():
        for effect in effects:
            for condition in effect.conditions:
                key = condition["mechanic"], condition["unit"]
                for supplier, source in supplies.get(key, []):
                    if supplier != owner:
                        links.append({"source_owner": supplier, "target_owner": owner, "mechanic": key[0], "unit": key[1],
                                      "source": source.to_dict(), "complement": effect.to_dict(), "status": "candidate",
                                      "requires_same_enemy": True, "activation": "unknown"})
    return links
