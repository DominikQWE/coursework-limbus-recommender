"""Source metadata and roster projection for the existing MechanicEffect staging."""

from collections import defaultdict
from dataclasses import asdict, replace
import hashlib
import json
import re
from urllib.parse import unquote

from src.mechanics.effect_contract import MechanicEffect
from src.mechanics.poise_candidate_adapter import extract_activation_limit
from src.mechanics.resource_rules import evaluate_status_condition, project_dependent_operation, project_sin_gate
from src.mechanics.skill_execution import SkillRelation, project_skill_discard, project_skill_form, skill_form_instruction


_TIMING = re.compile(r"^\[([^\]]+)\]\s*")
_ACTION = re.compile(r"(?:\b(?:inflict|gain|apply|grant|give|deal|take|heal|restore|trigger|convert|consume|consume[ds]|spend|lose|reuse|replace|activate|use|recover|increase|decrease|reduce|nullify|remove)\b|[+-]\s*\d)", re.I)
_HEAL = re.compile(r"(?:Heal|Restore) (\d+) (HP|SP)(?: (?:to|for) (?P<target>this unit|self|\d+ allies with the least SP))?\.?$", re.I)
_TREMOR = re.compile(r"Trigger (?:(Amplitude Conversion) into (Tremor - [^.;]+)|(Tremor Burst))\.?$", re.I)
_STATUS_CHANGE = re.compile(r"(Inflict|Gain|Consume|Spend|Lose) \+?(\d+) (.+?)(?: (Count|Potency|Stack))?(?: (next turn))?\.?$", re.I)
_STAT_BONUS = re.compile(r"(Base Power|Coin Power|Clash Power|Final Power|(?:Atk|Attack) Weight)\s*([+−-])\s*(\d+)\.?$", re.I)
_DAMAGE_BONUS = re.compile(r"(?:(?:Deal|Deals|(?:The )?final Coin deals)\s*)?([+−-])\s*(\d+(?:\.\d+)?)% damage(?: on (Critical Hit))?\.?$", re.I)
_HEALTH_CHANGE = re.compile(r"(Heal|Restore|Lose|Consume)\s+(\d+)(%)?\s+(HP|SP)\s+(?:on|for)\s+(self|this unit|target)\.?$", re.I)
_BURST_AND_COUNT = re.compile(r"Trigger Tremor Burst;\s*then,\s*reduce (?:the )?target(?:'|’)s Tremor Count by (\d+)\.?$", re.I)
_TEXT_TIMING = re.compile(r"^(Turn Start|Turn End|Combat Start|Combat End|Attack End|Before Attack):\s*", re.I)
_SHIELD_PERCENT = re.compile(r"Gain Shield equal to (\d+)% of this unit(?:'|’)s max HP\.?$", re.I)
_FIRST_USE_DISCOUNT = re.compile(r"^When used for the first time in an Encounter, consume (.+?)(?:\s+E\.G\.O resources?)?\.?$", re.I)
COIN_TYPE_LABELS = {"normal coin": "ordinary", "unbreakable coin": "unbreakable", "excision coin": "excision",
                    "sever coin": "sever", "erasure coin": "erasure"}


def source_standard(kind, view, fields, issues):
    """Apply the approved full-card convention within the observed page template."""
    url, image = view.get("canonical_url") or "", view.get("image_url") or ""
    identity = kind == "identity"
    template = "/identities/full-uptied/" if identity else "/egos/full/"
    card = "/database/identities/" if identity else "/database/egos/"
    slug = unquote(url.rsplit("/", 1)[-1])
    same_slug = slug == unquote(image.rsplit("/", 1)[-1].rsplit(".", 1)[0])
    starter_view = identity and slug.startswith("lcb-sinner-") and "/identities/full/" in image
    full = card in url and (template in image or starter_view) and same_slug and not issues
    method = "owner_approved_limbusdeck_full_view_2026_12_02" if full else None
    if identity:
        target = {"identity_level": 65, "identity_uptie": 4}
        level = view.get("identity_level")
        source = {"identity_level": level, "identity_uptie": 4 if full else None,
                  "level_method": fields.get("level_method"), "upgrade_method": method}
    else:
        target = {"threadspin": 4}
        source = {"threadspin": 4 if full else None, "upgrade_method": method}
    return source, target, all(source[key] == value for key, value in target.items())


def passive_requirement(kind, item, text):
    from src.recommender.support_team_evidence import REQUIREMENT_HEADER, observe_passive_requirement

    role = item.get("type") if kind == "identity" else "ego"
    requirement = observe_passive_requirement(role.title(), item.get("name"), text) if role in {"combat", "support"} else None
    prefix = f"{role} {item.get('name')} "
    remainder = text[len(prefix):] if text.casefold().startswith(prefix.casefold()) else ""
    if requirement:
        return {"role": role, "mode": requirement["activation_type"], "requirements": [requirement], "operator": "single"}
    if remainder.casefold().startswith("always active:"):
        return {"role": role, "mode": "always_active", "requirements": [], "operator": None}
    # Only consecutive requirement badges before the explanatory text can be grouped here.
    badges = []
    while match := REQUIREMENT_HEADER.match(remainder):
        kind = match["kind"].lower()
        badges.append({"sin": match["sin"].capitalize(), "amount": int(match["amount"]),
                       "activation_type": "owned" if kind == "owned" else "absolute_res" if kind.startswith(("absolute", "a-")) else "res",
                       "source_text": match[0], "status": "candidate"})
        remainder = remainder[match.end():].lstrip(" ,&/")
    return {"role": role, "mode": "ego_used" if role == "ego" else None, "requirements": badges, "operator": None}


def passive_activation(gate, context, component_key):
    """Evaluate availability from supplied battle facts, separately from effect triggers."""
    mode = gate["mode"]
    context = context or {}
    if mode == "ego_used":
        value = (context.get("ego_passives_active") or {}).get(component_key)
    elif mode in {"always_active", "no_sin_requirement"}:
        value = True
    elif gate["operator"] in {"single", "and"} and gate["requirements"]:
        modes = {"owned": "owned", "res": "resonance", "absolute_res": "absolute_resonance"}
        results = [project_sin_gate(modes.get(req.get("activation_type", mode)), affinity=req["sin"], minimum=req["amount"],
                                    stock=context.get("sin_stock"), selected_skills=context.get("selected_skills"))
                   for req in gate["requirements"]]
        value = False if False in results else None if None in results else True
    else:
        value = None
    return {True: "active", False: "inactive", None: "unknown"}.get(value, "unknown")


def refine_passive_requirement(component, article, peer, peer_source, rule_source):
    from src.recommender.support_team_evidence import REQUIREMENT_HEADER, observe_passive_requirement

    gate = component["passive"]
    if not article or gate["mode"] or not component["target_standard_verified"]:
        return gate
    badges = article["badges"]
    source = {"source_url": component["source_url"], "sha256": component["source_snapshot_sha256"],
              "requirement_header": article["requirement_header"]}
    if not badges and not article["requirement_header"] and gate["role"] == "combat" and rule_source:
        return {**gate, "mode": "no_sin_requirement", "source_evidence": {**source, "rule": rule_source},
                "bearer_requirement": "active_identity"}
    if not badges or not all(REQUIREMENT_HEADER.match(badge) for badge in badges):
        return gate
    requirements = [observe_passive_requirement("Passive", "Source", f"Passive Source {badge}") for badge in badges]
    if not all(requirements):
        return gate
    proven = {"single"} if len(requirements) == 1 else set()
    peer_evidence = {}
    if peer:
        peer_id, record = peer
        condition = record.get("condition") or {}
        values = {(row["sin"].casefold(), row["amount"], row["activation_type"]) for row in requirements}
        expected = {(row["type"], row["value"], condition.get("type")) for row in condition.get("requirement", ())}
        if len(values) != len(expected) or values != expected:
            return {**gate, "requirement_conflict": {"primary": source, "requirements": requirements,
                                                       "supplementary": peer_source, "condition": condition}}
        if len(requirements) > 1 and len({term["sin"] for term in requirements}) == len(requirements):
            proven.add("and")
        peer_evidence = {"structured_card": peer_source, "passive_id": peer_id, "condition": condition}
    if not proven or len({term["activation_type"] for term in requirements}) != 1:
        return gate
    return {**gate, "mode": requirements[0]["activation_type"], "operator": proven.pop(), "requirements": requirements,
            "bearer_requirement": "active_identity" if gate["role"] == "combat" else "support_identity",
            "source_evidence": {**source, **peer_evidence}}


def normalized(text):
    return " ".join(text.split()).casefold().rstrip(".")


def paired_application_evidence(components):
    """Recognize the two axes where the source explicitly contrasts a bare amount and Count."""
    examples = defaultdict(list)
    pattern = re.compile(r"(?:Gain|Inflict|Apply) \d+ (Burn|Bleed|Tremor|Rupture|Sinking|Poise) "
                         r"and \+?\d+ \1 Count\b", re.I)
    for component in components:
        if not component["target_standard_verified"]:
            continue
        for fragment in component["fragments"]:
            if fragment["scope"] in {"coin", "skill"} and (match := pattern.search(fragment["source_text"])):
                examples[match[1].casefold()].append({"fragment_id": fragment["fragment_id"], "source_text": match[0],
                    "source_url": component["source_url"], "source_snapshot_sha256": component["source_snapshot_sha256"]})
    return {name: rows for name, rows in examples.items() if len({row["source_url"] for row in rows}) > 1}


def corroborated_passive_boundaries(body, peer, source, dictionary):
    if not peer or not body:
        return None
    paragraphs = re.split(r"\n\s*\n", peer[1].get("desc") or "")
    if len(paragraphs) < 2:
        return None

    def label(match):
        definition = dictionary.by_source_key(match[1])
        return definition["name"] if definition else match[0]

    parts = [re.sub(r"\[([\w-]+)\]", label, line).strip() for line in paragraphs]
    canonical = lambda text: re.sub(r"\s+([,;.)])", r"\1", " ".join(text.split()).casefold())
    if canonical(" ".join(parts)) == canonical(body):
        return {"paragraphs": parts, "source": source, "source_passive_id": peer[0]}
    return None


def locate_fragment(effect, fragments):
    from src.mechanics.skill_effect_candidates import COIN_BOUNDARY

    text = normalized(COIN_BOUNDARY.sub("", effect.source_text))
    exact = [item for item in fragments if normalized(item["source_text"]) == text]
    if not exact and text:
        exact = [item for item in fragments if text in normalized(item["source_text"])]
    if len(exact) > 1:
        instruction = next((cond for cond in effect.conditions if cond.get("coin_index") is not None
                            or cond.get("source_coin_index") is not None), {})
        coin = instruction.get("source_coin_index") or instruction.get("coin_index")
        if coin is not None:
            exact = [item for item in exact if item["coin_index"] == coin]
        elif effect.source_clause_index is not None and effect.source_text.startswith("["):
            offset = int(effect.effect_id.startswith(("candidate-", "quantified-status-")))
            exact = [item for item in exact if item.get("marker_index") == effect.source_clause_index + offset]
    return exact[0] if len(exact) == 1 and text else None


def source_fragments(key, component, rows):
    from src.mechanics.recommendation_evidence import _segments
    from src.mechanics.skill_effect_candidates import COIN_BOUNDARY, MARKER

    text = component["source_text"] or ""
    if rows:
        clauses = [("coin" if coin is not None else "skill", coin, line) for coin, lines in rows for line in lines]
    else:
        clauses = [("passive" if component.get("passive") else "unknown", None, COIN_BOUNDARY.sub("", original).strip())
                   for _, _, _, original in _segments(text) if original.strip()]
    fragments = []
    flattened = " ".join(text.split())
    markers = {match.start(): index for index, match in enumerate(MARKER.finditer(flattened), 1)}
    start = 0
    for index, (scope, coin, line) in enumerate(clauses):
        if not line:
            continue
        position = flattened.find(" ".join(line.split()), start)
        if position >= 0:
            start = position + len(" ".join(line.split()))
        fragments.append({"fragment_id": f"{key}#{index}", "source_text": line, "scope": scope,
                          "coin_index": coin, "marker_index": markers.get(position)})
    return fragments


def missing_effect_reason(fragment, component):
    text = fragment["source_text"]
    if fragment["coin_index"] is not None and normalized(text) in COIN_TYPE_LABELS:
        return "coin_metadata_only"
    if (component["group"] == "defense_skills" and re.fullmatch(
            r".*?\bBase Power\s+\d+\s+Coin\s*[×x]\s*\d+\s*[+-]\s*\d+\s+Max\s+\d+", text)):
        return "skill_header_only"
    if _ACTION.search(text):
        return "action_or_condition_not_parsed"
    return "no_atomic_action_identified"


def residual_fragment_reason(fragment, component, previous, represented):
    """Classify an exact source fragment using its scope and represented neighbours."""
    text = fragment["source_text"]
    normal = normalized(text)
    prior_reason = missing_effect_reason(fragment, component)
    if prior_reason in {"coin_metadata_only", "skill_header_only"} or re.fullmatch(
        r"\[?(?:Indiscriminate|Unclashable|Clashable (?:Guard|Counter)|Duality)\]?|(?:targets randomly|unbreakable coin)", text, re.I,
    ):
        return "header_or_execution_metadata"
    if not _ACTION.search(text) and re.fullmatch(r'(?:"[^"\n]+"|[—–-]\s*"[^"\n]+")', text.strip()):
        return "flavor_text"
    key = fragment["coin_index"], fragment["scope"], normal
    if key in previous and key in represented:
        return "duplicate_of_represented_fragment"
    if re.match(r"^\[?(?:if|when|unless|at|for every|once per)\b", normal) and any(
        f" {normal}" in clause or clause.startswith(f"{normal} ") for clause in represented.values()
    ):
        return "condition_or_modifier_of_represented_effect"
    if re.search(r"\b(?:reroll|reuse|cancel|redirect|intercept|substitute|discard|reorder|negate|delay|reset)\b", text, re.I):
        return "execution_operation_requires_component_support"
    if _ACTION.search(text):
        return "unresolved_action_or_mixed_condition"
    return "ambiguous_text_or_unbound_condition"


def coin_kinds(rows, count):
    if count is None:
        return None
    kinds = [None] * count
    for coin, lines in rows:
        if coin is not None and 1 <= coin <= count:
            matches = {COIN_TYPE_LABELS[normalized(line)] for line in lines if normalized(line) in COIN_TYPE_LABELS}
            if len(matches) == 1:
                kinds[coin - 1] = matches.pop()
    return kinds if any(kinds) else None


def ego_cost_adjustments(fragments):
    from src.data_import.limbusdeck_ego_parser import SINS

    operand = re.compile(rf"(\d+) (?:less|fewer) (SP|{'|'.join(SINS)})", re.I)
    for fragment in fragments:
        if not (match := _FIRST_USE_DISCOUNT.fullmatch(fragment["source_text"])):
            continue
        terms = [operand.fullmatch(text) for text in re.split(r",\s*(?:and\s+)?|\s+and\s+", match[1], flags=re.I)]
        if not terms or not all(terms):
            continue
        yield {"scope": "single_ego_use", "condition": "first_use_in_encounter", "activation": "unknown",
               "source_fragment_id": fragment["fragment_id"], "source_text": fragment["source_text"],
               "adjustments": {term[2].lower(): -int(term[1]) for term in terms}}


def refine_component_effect(effect, component, fragment, dictionary, reviewed_thresholds):
    conditions = list(effect.conditions)
    if component.get("random_target") and not any(item["condition_type"] == "random_target" for item in conditions):
        conditions.append({"condition_type": "random_target"})
    if gate := component.get("passive"):
        label = "ego_passive_active" if gate["role"] == "ego" else "identity_passive_active"
        if not any(item["condition_type"] == label for item in conditions):
            conditions.append({"condition_type": label, "passive_role": gate["role"]})
        if gate["operator"] == "single" and not any(item["condition_type"] == "sin_requirement" for item in conditions):
            conditions.append({"condition_type": "sin_requirement", **gate["requirements"][0]})
        if not any(item["condition_type"] == "activation_limit" for item in conditions):
            if limit := extract_activation_limit(effect.source_text):
                conditions.append(limit)
    if relation := component.get("conditional_skill"):
        conditions.append({"condition_type": "conditional_skill", **relation})
    if fragment and fragment["scope"] in {"coin", "skill"}:
        conditions.append({"condition_type": "source_scope", "scope": fragment["scope"],
                           "coin_index": fragment["coin_index"], "fragment_id": fragment["fragment_id"]})
    values = {}
    _timing, body = split_timing(fragment["source_text"] if fragment else effect.source_text)
    if effect.effect_type == "heal" and (heal := _HEAL.fullmatch(body)):
        target = heal["target"] or "self"
        ally = "allies" in target.casefold()
        values.update(other_value=int(heal[1]), other_value_unit=heal[2].casefold(), recipient="ally" if ally else "self")
        if ally and not any(item["condition_type"] == "recipient_selection" for item in conditions):
            from src.mechanics.resource_rules import source_ally_selection

            if selection := source_ally_selection(body):
                conditions.append({"condition_type": "recipient_selection", "selection": selection})
    elif component.get("readiness_enabled") and effect.effect_type in {"heal", "resource_change"}:
        for _, action, receiver, amounts, _ in _extra_catalog_actions(body, fragment["scope"] if fragment else "unknown"):
            if action == effect.effect_type and (receiver == effect.recipient or effect.recipient == "unknown"):
                values.update(amounts, recipient=receiver)
    threshold = re.match(r"If (?:the )?target has\s+\d+\+\s+([^,]+),", body, re.I)
    if effect.effect_id.startswith("candidate-") and threshold and not re.search(r"\b(?:Count|Potency|Stack)$", threshold[1], re.I):
        conditions = [{**item, "unit": None} if item["condition_type"] == "target_status_at_least" else item
                      for item in conditions]
    return dictionary.refine_effect(replace(
        effect, **values, conditions=conditions, conditions_status=("parsed_candidate" if conditions else effect.conditions_status),
        source_standard=component["source_standard"], target_standard=component["target_standard"],
        target_standard_verified=component["target_standard_verified"] or effect.target_standard_verified,
    ), reviewed_thresholds)


def interaction_role(effect):
    if effect.effect_type == "gain" and effect.recipient == "self":
        return "self_supply"
    if effect.effect_type == "apply" and effect.recipient in {"ally", "all_allies"}:
        return "ally_grant"
    if effect.effect_type == "apply" and effect.recipient in {"target", "enemy"}:
        return "status_application"
    if effect.effect_type == "resource_change":
        instruction = next((entry for entry in effect.conditions if entry.get("operation") or entry.get("action")), {})
        if instruction.get("operation", instruction.get("action")) in {"reload", "replenish", "gain"}:
            return "stock_replenishment"
        if instruction.get("operation") == "set_value":
            return "stock_initialization"
    return {"prevent_count_loss": "count_maintenance", "amplify_application": "application_amplification",
            "gain_amplification": "gain_amplification", "consume": "resource_consumer", "convert": "conversion",
            "conditional_benefit": "conditional_action", "trigger_other_skill": "conditional_skill_execution"}.get(effect.effect_type)


def split_timing(text):
    label = _TIMING.match(text)
    return (label[1], text[label.end():]) if label else (None, text)


def _extra_catalog_actions(body, scope, *, contextual=False):
    if re.fullmatch(r"(?:skill|coin)", scope) and (match := _STAT_BONUS.fullmatch(body)):
        stat, sign, count = match.groups()
        yield stat, "modify_power", "self", {"other_value": int(count) * (1 if sign == "+" else -1),
                                              "other_value_unit": "attack_weight" if stat.lower().endswith("weight")
                                              else stat.lower().replace(" ", "_")}, []
    elif scope in {"skill", "coin"} and (match := _DAMAGE_BONUS.fullmatch(body)):
        sign, count, crit = match.groups()
        value = float(count) if "." in count else int(count)
        conditions = [{"condition_type": "critical_hit"}] if crit else []
        if "final coin" in body.casefold():
            conditions.append({"condition_type": "skill_coin_selector", "selector": "final"})
        yield "Damage", "modify_damage", "self", {"other_value": value * (1 if sign == "+" else -1),
                                                  "other_value_unit": "damage_percent"}, conditions
    elif match := _HEALTH_CHANGE.fullmatch(body):
        verb, count, pct, metric, target = match.groups()
        if metric.casefold() == "sp" and pct:
            return
        kind = "heal" if verb.casefold() in {"heal", "restore"} else "resource_change"
        yield metric.upper(), kind, "target" if target.casefold() == "target" else "self", {
            "other_value": int(count) if kind == "heal" else -int(count),
            "other_value_unit": f"{metric.lower()}_percent" if pct else metric.lower(),
        }, []
    elif match := _BURST_AND_COUNT.fullmatch(body):
        yield "Tremor Burst", "conditional_benefit", "target", {}, [
            {"condition_type": "tremor_event", "operation": "trigger_tremor_burst", "mechanic": "Tremor"},
        ]
        dependency = [{"condition_type": "after_source_action", "operation": "trigger_tremor_burst", "mechanic": "Tremor"}]
        if contextual:
            yield "Tremor", "modify_count", "target", {"count_delta": -int(match[1])}, dependency
        else:
            yield "Tremor", "consume", "target", {"other_value": int(match[1]), "other_value_unit": "count"}, dependency
    elif match := _SHIELD_PERCENT.fullmatch(body):
        yield "Shield", "protect", "self", {"other_value": int(match[1]), "other_value_unit": "percent_max_hp"}, [
            {"condition_type": "runtime_operand", "parameter": "max_hp", "recipient": "self", "value": None},
        ]


def explicit_component_actions(component, fragments, dictionary, prior, *, critical_data=False, status_units=None):
    """Resolve independently delimited HTML clauses using the registered status semantics."""
    from src.mechanics.skill_effect_candidates import _FIXED_TRIGGERS, fixed_source_actions
    from src.mechanics.scaling_effect_candidates import _PER_STEP, _refine_scaling, _resource_clause_scalings, clause_scalings

    prior_keys = set()
    by_trigger = defaultdict(list)
    names = {name: dictionary.records[next(iter(ids))]["name"] for name, ids in dictionary.names.items() if len(ids) == 1} if critical_data else {}
    for effect in prior:
        if effect.effect_type != "unknown":
            by_trigger[effect.trigger].append(normalized(effect.source_text))
        if fragment := locate_fragment(effect, fragments):
            definition = dictionary.resolve(effect.mechanic, effect.source_snapshot_sha256)
            if effect.effect_type != "unknown":
                identifier = definition["mechanic_id"] if definition else effect.mechanic
                prior_keys.add((fragment["fragment_id"], identifier, effect.effect_type))
    for item in fragments:
        timing, body = split_timing(item["source_text"])
        trigger = _FIXED_TRIGGERS.get(timing)
        if critical_data and timing is None and (label := _TEXT_TIMING.match(body)):
            trigger, body = label[1].lower().replace(" ", "_"), body[label.end():]
        if not trigger and not (critical_data and timing is None and item["scope"] in {"coin", "skill"}):
            continue
        digest = component["source_snapshot_sha256"]
        values, conditions = {}, []
        if match := _TREMOR.fullmatch(body):
            name = match[1] or match[3]
            target = dictionary.resolve(match[2], digest) if match[2] else None
            if match[2] and target is None:
                continue
            operation, recipient = ("convert" if target else "conditional_benefit"), "target"
            conditions.append({"condition_type": "tremor_event", "mechanic": "Tremor",
                               "operation": "amplitude_conversion" if target else "trigger_tremor_burst",
                               "destination_mechanic_id": target["mechanic_id"] if target else None})
        elif (item["scope"] in {"skill", "coin"} or critical_data and item["scope"] == "passive" and trigger) and (
            match := _STATUS_CHANGE.fullmatch(body)
        ) and dictionary.resolve(match[3], digest):
            verb, amount, name, unit, duration = match.groups()
            operation = {"inflict": "apply", "gain": "gain", "consume": "consume", "spend": "consume", "lose": "consume"}[verb.lower()]
            if operation == "consume" and not unit:
                continue
            recipient = "target" if operation == "apply" else "self"
            axis = unit.lower() if unit else "source_value"
            field = {"potency": "potency_delta", "count": "count_delta"}.get(axis) if operation != "consume" else None
            values = {field: int(amount)} if field else {"other_value": int(amount), "other_value_unit": axis}
            if duration:
                conditions.append({"condition_type": "duration", "source_text": duration})
        else:
            extra = list(_extra_catalog_actions(body, item["scope"])) if critical_data else []
            for index, fields in enumerate(extra):
                yield from _direct_catalog_effect(component, item, dictionary, prior_keys, trigger, fields, str(index))
            if not extra and critical_data and item["scope"] in {"coin", "skill"}:
                clause = normalized(item["source_text"])
                if any(text.startswith(f"{clause} ") or text == clause for text in by_trigger[trigger]):
                    continue
                if result := fixed_source_actions(body, trigger, names, status_units or {}):
                    fixed_trigger, actions = result
                    for index, action in enumerate(actions):
                        name = action.pop("mechanic")
                        operation = action.pop("effect_type")
                        recipient = action.pop("recipient")
                        conditions = action.pop("conditions")
                        yield from _direct_catalog_effect(component, item, dictionary, prior_keys, fixed_trigger,
                                                          (name, operation, recipient, action, conditions), f"fixed:{index}")
                elif _PER_STEP.search(body) and not body.startswith(("-", "•")):
                    scaling = [*clause_scalings(body, trigger, names),
                               *_resource_clause_scalings(body, trigger, names, status_units or {}, ())]
                    for index, (action, unit, result, operand, extra_conditions, event, selector, gates) in enumerate(scaling):
                        _refine_scaling(operand, status_units or {})
                        operand["field_status"].update(trigger="source_stated" if event else "unknown",
                                                       recipient="source_stated" if selector else "implicit_skill_owner")
                        relevant = [term.get("mechanic") for term in operand["operands"]]
                        name = result or (relevant[0] if len(relevant) == 1 else "status")
                        if not name:
                            continue
                        recipient = "enemy" if action == "apply" else "ally" if selector else "self"
                        yield from _direct_catalog_effect(component, item, dictionary, prior_keys, event,
                            (name, action, recipient, {"recipient_selector": selector, "other_value_unit": unit},
                             [*gates, *extra_conditions, operand]), f"scaling:{index}")
            continue
        yield from _direct_catalog_effect(component, item, dictionary, prior_keys, trigger,
                                          (name, operation, recipient, values, conditions), "")


def _direct_catalog_effect(component, item, dictionary, prior_keys, trigger, fields, suffix):
    name, operation, recipient, values, conditions = fields
    digest = component["source_snapshot_sha256"]
    definition = dictionary.resolve(name, digest)
    if definition:
        identifier = definition["mechanic_id"]
        if (digest, identifier) in dictionary.conflicts:
            return
        name = definition["name"] if operation not in {"heal", "resource_change"} else name
    elif operation in {"heal", "resource_change", "modify_damage"} or name == "status" and any(
        "operands" in condition for condition in conditions
    ):
        identifier = name
    else:
        return
    if (item["fragment_id"], identifier, operation) in prior_keys:
        return
    stable = hashlib.sha256(f"{item['fragment_id']}\0{item['source_text']}{suffix}".encode()).hexdigest()[:20]
    prefix = "fixed-effect-" if suffix.startswith("fixed:") else "scaling-status-" if suffix.startswith("scaling:") else "catalog-direct-"
    yield MechanicEffect(
        f"{prefix}{stable}", component["source_component_key"], component["source_entity_type"], item["source_text"],
        mechanic=name, effect_type=operation, recipient=recipient, trigger=trigger, source_group=component["group"],
        source_url=component["source_url"], source_snapshot_sha256=digest,
        conditions=conditions, conditions_status="parsed_candidate" if conditions else "unparsed", **values,
    )


RESIDUAL_ACTION_REASONS = frozenset({
    "unresolved_action_or_mixed_condition", "ambiguous_text_or_unbound_condition",
    "execution_operation_requires_component_support", "only_recipient_or_unknown_operation",
})
_BULLET = re.compile(r"^(?:[-•])\s+")
_INLINE_ELSE = re.compile(r"[;.]\s*(?:otherwise|else)[:,]?\s+", re.I)
_SPACING = re.compile(r"\s+([,;.)])")
_REUSE_COIN = re.compile(r"Reuse (?:this )?Coin once(?: \(once per Skill\))?\.?$", re.I)
_HIT_THRESHOLD = re.compile(r"Raise (?:(?:the )?target['’]s )?Stagger Threshold by (\d+)% of damage dealt\.?$", re.I)
_CRITICAL_TIMING = re.compile(r"(?:Deal\s+)?[+]\s*\d+(?:\.\d+)?% damage on Critical Hit\.?$", re.I)
_LEADING_DURATION = re.compile(r"^(This turn|Next turn),\s+", re.I)
_PROSE_EVENT = re.compile(
    r"^(At the start of the combat phase|At the start of the turn|At the end of the turn|"
    r"When an enemy is defeated|Whenever an enemy is Staggered|On Crit|On Hit|On Evade|On Clash Win|"
    r"Upon defeating an enemy|After losing a clash|When attacked),\s+", re.I,
)
_PREFIX_EVENTS = {
    "at the start of the combat phase": "combat_start", "at the start of the turn": "turn_start",
    "at the end of the turn": "turn_end", "when an enemy is defeated": "on_enemy_defeated",
    "whenever an enemy is staggered": "on_enemy_staggered",
    "on crit": "on_crit", "on hit": "on_hit", "on evade": "on_evade", "on clash win": "clash_win",
    "upon defeating an enemy": "on_kill", "after losing a clash": "clash_lose", "when attacked": "when_attacked",
}
_SELF_HEAL = re.compile(r"Heal (\d+)(%)? (HP|SP)\.?$", re.I)
_RANKED_HEAL = re.compile(r"(?P<selector>.+?) heals (?P<amount>\d+)"
                          r"(?: (?P<metric>HP|SP)|(?P<max_hp>% of their Max HP))\.?$", re.I)
_RANKED_GRANT = re.compile(r"(?:Apply|Grant|Give)\s+(.+?)\s+(?:to|on)\s+(.+?)\.?$", re.I)
_SCHEDULED_SP_LOSS = re.compile(r"For (\d+) turns, lose (\d+) SP at (Turn End|Combat End)\.?$", re.I)
_EXPLICIT_SPEND = re.compile(r"(?:Consume|Spend) (\d+) (.+?)(?: on (?:self|this unit))?\.?$", re.I)
_UNSCOPED_LIMIT = re.compile(r"\s*\(max \d+ times?\)\.?$", re.I)
_ALLY_EVENT = re.compile(r"^When (.+?) (uses a Base (Attack )?Skill|wins a Clash|"
                         r"hits an enemy(?: that has (.+?)| with (.+?))?),\s+(.+)$", re.I)
_QUALIFIED_EVENT = re.compile(r"^(On (?:Clash Win|Hit|Heads Hit|Crit|Tails Hit)|Upon entering the Encounter for the first time)"
                              r"(?: (?:using|with) (a (?:Base (?:Attack )?Skill|(?:Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy) affinity Skill)))?"
                              r"[:,]\s*(.*)$", re.I)
_CONTEXT_QUALIFIED_EVENT = re.compile(r"On (Hit|Heads Hit|Tails Hit|Clash Win) (?:with|using) a "
                                      r"(?:(Slash|Pierce|Blunt) Skill|(Heads|Tails) coin)[:,]\s*(.*)", re.I)
_ALLY_AMPLIFICATION = re.compile(r"(.+?) (gains|inflicts) \+?(\d+) more (.+?) "
                                 r"(?:from (?:their |its own )?(Skills?)(?: and Coin effects?| effects?)|"
                                 r"with (?:their |its own )?(Skill and Coin effects))\.?$", re.I)
_REDUCE_STOCK = re.compile(r"Reduce (?:the )?(target|this unit|self)['’]s (.+?) by (\d+)\.?$", re.I)
_RANKED_GAIN = re.compile(r"(.+?) gains (.+)$", re.I)
_PER_ACTOR_LIMIT = re.compile(r"\s*\((?:max )?(\d+) times? per (enemy|target) per turn\)\.?$", re.I)
_SCOPED_DAMAGE = re.compile(r"(?:(?P<actor>.+?)\s+)?deals? (?P<modifier>[+-]\d+(?:\.\d+)?)% "
                           r"(?:(?P<type>Slash|Pierce|Blunt) )?damage(?P<scope>.*?)\.?$", re.I)
_DAMAGE_SCOPE = re.compile(r"(?:on (?P<crit>Critical Hit)\s*)?(?:using (?P<attack>Slash|Pierce|Blunt) "
                           r"(?P<base>Base )?Skills)?", re.I)
_DAMAGE_HP = re.compile(r"(?:to|against) (?:targets|enemies) (below|above) (\d+)% HP", re.I)
_DAMAGE_TARGET_COUNT = re.compile(r"when attacking (\d+) or more targets at once", re.I)
_ALLY_LAST_SKILL_POWER = re.compile(r"(.+?) gains? \+(\d+) (Coin|Clash|Base|Final) Power for (?:their|its) last skill\.?$", re.I)
_CONVERT_STOCK = re.compile(r"Convert (.+?) on (self|this unit|(?:the )?target) into (.+?)\.?$", re.I)
_TRAILING_EVENT = re.compile(r"^(.+?)\s+(at (?:the start of the combat phase|the start of the turn|the end of the turn|"
                            r"Combat Start|Turn Start|Turn End)|after winning a Clash)\.?$", re.I)
_SPEND_TO = re.compile(r"(?:Consume|Spend) (\d+) (.+?)(?: on (?:self|this unit))? to (.+)$", re.I)
_OWNER_ACTION = re.compile(r"^(?:(?:If|When|At|This turn|Next turn)[^,;]*,\s*)?"
                           r"(?P<verb>gain|heal|restore|consume|lose)\b\s+(?P<body>.+)$", re.I)
_ACTION_START = r"(?=(?:inflict|apply|gain|grant|give|consume|spend|trigger|reduce|heal|restore|deal)\b)"
_COORDINATED_ACTION = r"\s*(?:;\s*then,|,\s*then|\band)\s+" + _ACTION_START
_CONTEXT_COORDINATED_ACTION = r"\s*(?:;\s*(?:then,\s*)?|,\s*then\s+|\band\s+)" + _ACTION_START
_CONTEXT_BOUNDARY = (
    r"\s+(?=[-·•]\s|(?:Turn Start|Turn End|Combat Start|Combat End|Encounter Start|Skill End|Attack End):)"
    r"|(?<=[.!?)])\s+(?=(?-i:When|If|Upon|After|On|At|For every|This unit)\b)"
    r"|;\s*(?=(?:When|Upon|After|On)\b)"
)
_CONTEXT_BULLET = re.compile(r"^([-·•])\s+")
_CONTEXT_LIST = re.compile(r"(?:activate|apply|gain) the following effects(?: on self)?\s*:?$", re.I)
_REPLACEMENT_WORD = re.compile(r"\s+instead(?=\s*(?:\([^()]*\)|\.)?\s*$)", re.I)
_ELSE_START = re.compile(r"^(?:otherwise|else)[:,]?\s+", re.I)
_SPENT_GATE = re.compile(r"If this Skill consumed (?:(\d+)(\+)? )?(.+?) (?:on (Skill Use|use)|with the (\d+)(?:st|nd|rd|th) Coin)", re.I)
_FACTION_GATE = re.compile(r"(?:If |When )?there are (\d+)(?:\+| or more) (other )?(?:allied )?(.+?) "
                           r"(?:allies|Identities) (?:in|participating in) (?:the|this) Encounter", re.I)
_STATE_PREFIX = re.compile(r"(?:If|When|While) (?:this unit is )?in (?:the )?(.+?) state", re.I)
_BEARER_THRESHOLD = re.compile(r"At ((?:(?:less|fewer|more) than )?\d+[+-]?) (.+)", re.I)
_HIT_WHILE = re.compile(r"When (hit|attacked)(?: while (.+?))?[:,]\s*(.*)", re.I)
_ALLY_ATTACK = re.compile(r"When (.+?) attacks a target (that has .+?),\s*(.*)", re.I)
_RANKED_HIT = re.compile(r"When (.+?) hits (?:(Critically) )?using a (Slash|Pierce|Blunt) Skill,\s*(.*)", re.I)
_RANKED_EVENT = re.compile(r"(.+?):\s*((?:\[?(?:On|After|Before)\b).*)", re.I)
_ALLY_TIMED_GRANT = re.compile(r"(.+?),\s*On (Evade|Clash Win|Clash Lose),\s*gains (.+)", re.I)
_SKILL_STATUS_EVENT = re.compile(r"When this unit uses a Skill to trigger (.+?) on an enemy,\s*(.+)", re.I)
_AFTER_SKILL = re.compile(r"After using an Attack Skill,\s*(.+)", re.I)
_AFTER_STATUS_KILL = re.compile(r"(?:When (?:this unit )?defeats?|After defeating) an enemy (?:that has|with) (.+?),\s*(.+)", re.I)
_ON_STATUS_KILL = re.compile(r"(.+?) when defeating an enemy (?:that has|with) (.+)", re.I)
_AMPLITUDE = re.compile(r"Trigger (Amplitude (?:Conversion|Entanglement)) into (.+?)\.?", re.I)
_RUNTIME_COIN_KIND = re.compile(r"Convert (all Coins|the (?:last|final) Coin)(?: (?:of|in|on) this Skill)? (?:to|into) "
                                r"Unbreakable Coins?\.?", re.I)
_BARE_STAT = re.compile(r"(?:this unit['’]s skills have )?\+(\d+) (Base|Final|Coin|Clash) Power|"
                        r"(Skill|Base|Final|Coin|Clash) Power\s*\+(\d+)\.?", re.I)
_DAMAGE_HEAL = re.compile(r"Heal (?:by )?(\d+(?:\.\d+)?)% of damage dealt\.?", re.I)
_DAMAGE_STAGGER = re.compile(r"Raise (?:the )?(?:(first) )?Stagger Threshold by (\d+)% of damage dealt\.?", re.I)
_SP_DAMAGE = re.compile(r"Deal (\d+) SP damage\.?", re.I)
_CLASH_DAMAGE = re.compile(r"(?:Skills deal|Deal) ([+]\d+(?:\.\d+)?)% damage in a won clash\.?", re.I)
_TAKEN_DAMAGE = re.compile(r"(.+?) takes? (-\d+(?:\.\d+)?)% damage(?: from (attack skills))?\.?", re.I)
_CUMULATIVE_SPEND = re.compile(r"(Gain|Deal) (\+?\d+(?:\.\d+)?)(% damage| .+?) "
                              r"(?:for every (\d+) cumulative (.+?) this unit consumes|"
                              r"every time this unit consumes (\d+) cumulative (.+?)) in this Encounter\.?", re.I)
_SPEND_DAMAGE = re.compile(r"Deal (\+\d+(?:\.\d+)?)% damage for every (.+?) this unit consumed in this Encounter "
                           r"\(max (\d+)%\)\.?", re.I)
_STOCK_SPEND_REWARD = re.compile(r"(?:Consume|Spend) (\d+) (.+?) (?:on (self|this unit|(?:the )?target) )?"
                                 r"to (gain|inflict) (\+?\d+) (.+?)\.?", re.I)


def _component_condition(text, dictionary, digest, units, *, bearer=True):
    from src.mechanics.skill_effect_candidates import _fixed_status, source_condition_tree

    text = text.strip().rstrip(":,.")
    if tree := source_condition_tree(text, dictionary, digest, units):
        return tree
    if bearer and (stock := _BEARER_THRESHOLD.fullmatch(text)):
        operand = f"self has {stock[1]} {stock[2]}"
        if tree := source_condition_tree(operand, dictionary, digest, units):
            return tree
    if match := re.fullmatch(r"(?:If )?(?:this unit is )?targeted by (\d+) or more skills", text, re.I):
        return {"fact": "skills_targeting_self", "op": "ge", "value": int(match[1])}
    if re.fullmatch(r"(?:If )?this unit took no damage last turn", text, re.I):
        return {"fact": "self_took_damage_last_turn", "value": False}
    if re.fullmatch(r"(?:If )?(?:the )?target (?:is|was) killed", text, re.I):
        return {"fact": "target_defeated", "value": True}
    if match := re.fullmatch(r"(?:If )?(?:the )?target had (.+)", text, re.I):
        definition = dictionary.resolve(match[1], digest)
        if definition and (digest, definition["mechanic_id"]) not in dictionary.conflicts:
            return {"status_at_recipient": {"recipient": "target_before_event", "mechanic_id": definition["mechanic_id"]}}
    if match := _FACTION_GATE.fullmatch(text):
        return {"faction_count": {"faction": match[3].strip('"'), "exclude_bearer": bool(match[2]),
                                  "scope": "encounter", "minimum": int(match[1])}}
    if (state := _STATE_PREFIX.fullmatch(text)) and (definition := dictionary.resolve(state[1], digest)):
        if (digest, definition["mechanic_id"]) not in dictionary.conflicts:
            return {"status_at_recipient": {"recipient": "self", "mechanic_id": definition["mechanic_id"]}}
    if match := _SPENT_GATE.fullmatch(text):
        definition = dictionary.resolve(re.sub(r"\s+(?:Count|Potency|Stack)$", "", match[3], flags=re.I), digest)
        if definition and (digest, definition["mechanic_id"]) not in dictionary.conflicts:
            status = _fixed_status(match[3], {definition["name"].casefold(): definition["name"]}, units)
            if not status or not status[1]:
                return None
            receipt = {"fact": "skill_resource_spend", "execution_fact": "skill_execution_id", "owner_fact": "skill_owner_id",
                       "matches": {"resource_id": definition["mechanic_id"], "unit": status[1], "action": "consume"},
                       "minimum_amount": int(match[1]) if match[1] else 1}
            if match[1] and not match[2]:
                receipt["maximum_amount"] = int(match[1])
            if match[4]:
                receipt["matches"]["event"] = "on_use"
            else:
                receipt["matches"]["coin_index"] = int(match[5])
            return {"resolved_resource_change": receipt}
    return None


def _component_clause(text, dictionary, digest, units, *, bearer=True):
    from src.mechanics.skill_effect_candidates import _top_level_parts, source_condition_clause

    if standard := source_condition_clause(text, dictionary, digest, units):
        return standard
    pieces = _top_level_parts(text, r"[:,]")
    if len(pieces) > 1 and (tree := _component_condition(pieces[0], dictionary, digest, units, bearer=bearer)):
        delimiter = re.search(r"[:,]", text[len(pieces[0]):])
        return tree, text[len(pieces[0]) + delimiter.end():].strip(), pieces[0]
    return None


def _component_gate(tree, text, fragment):
    return {"condition_type": "source_condition_tree", "condition_tree": tree,
            "source_text": text, "fragment_ids": [fragment["fragment_id"]]}


def _whole_ally_selection(text):
    from src.mechanics.resource_rules import source_ally_selection

    selection = source_ally_selection(text)
    if selection and normalized(selection["source_fragment"]) == normalized(text):
        return selection
    if match := re.fullmatch(r"#(\d+) Deployed (?:ally|Identity)", text, re.I):
        return {"scope": "ally", "bearer": "include", "limit": 1,
                "eligibility": {"fact": "deployment_order", "value": int(match[1])}, "source_fragment": text}
    if match := re.fullmatch(r"(?:the |1 )?(fastest|slowest) ally", text, re.I):
        return {"scope": "ally", "bearer": "include", "limit": 1,
                "priorities": [{"field": "speed", "direction": "desc" if match[1].casefold() == "fastest" else "asc"}],
                "source_fragment": text}
    return None


def _deep_source_event(text, dictionary, digest, units):
    from src.mechanics.skill_effect_candidates import source_condition_tree

    if match := _ALLY_EVENT.fullmatch(text):
        selector, description, attack_only, has_status, with_status, action = match.groups()
        actor = _whole_ally_selection(selector)
        subject = re.match(r"(?:the said ally|that ally|the ally) gains?\s+(.+)$", action, re.I)
        if not actor or not (subject or re.match(r"Inflict\b", action, re.I)):
            return None
        trigger = "on_use" if "uses " in description.casefold() else "clash_win" if "clash" in description.casefold() else "on_hit"
        context = [{"condition_type": "actor_selection", "selection": actor, "source_text": selector}]
        if trigger == "on_use":
            context.append({"condition_type": "source_skill_filter", "skill_kind": "base_attack" if attack_only else "base_skill"})
        if status := has_status or with_status:
            if not (tree := source_condition_tree(f"target has {status}", dictionary, digest, units)):
                return None
            context.append({"condition_type": "source_condition_tree", "condition_tree": tree, "source_text": status})
        if subject:
            action = f"Apply {subject[1]} to {selector}"
        return trigger, action, context
    if match := _QUALIFIED_EVENT.fullmatch(text):
        label, skill, action = match.groups()
        trigger = {"on clash win": "clash_win", "on hit": "on_hit", "on heads hit": "heads_hit", "on crit": "on_crit",
                   "on tails hit": "tails_hit", "upon entering the encounter for the first time": "encounter_start"}[label.casefold()]
        conditions = []
        if skill:
            affinity = re.search(r"(\w+) affinity", skill)
            conditions.append({"condition_type": "source_skill_filter", "affinity": affinity[1].title()} if affinity else
                              {"condition_type": "source_skill_filter", "skill_kind": "base_attack" if "attack" in skill.casefold() else "base_skill"})
        return trigger, action, conditions
    if match := _TRAILING_EVENT.fullmatch(text):
        action, timing = match.groups()
        if _source_event(action)[0] or re.search(r"\b(?:when|if|whenever|unless|after|before)\b", action, re.I):
            return None
        trigger = {"at the start of the combat phase": "combat_start", "at the start of the turn": "turn_start",
                   "at the end of the turn": "turn_end", "at combat start": "combat_start", "at turn start": "turn_start",
                   "at turn end": "turn_end", "after winning a clash": "clash_win"}[timing.casefold()]
        if timing.casefold() == "after winning a clash":
            heal = _RANKED_HEAL.fullmatch(action)
            if not heal or not (selector := _whole_ally_selection(heal["selector"])):
                return None
            return trigger, action, [{"condition_type": "actor_selection", "selection": selector}]
        return trigger, action, []
    return None


def _deep_clause_actions(clean, trigger, names, units, *, support):
    from src.mechanics.skill_effect_candidates import _fixed_status, fixed_source_actions

    if not support and trigger and (spend := _SPEND_TO.fullmatch(clean)) and (stock := _fixed_status(spend[2], names, units)) and stock[1]:
        mechanic, unit, _ = stock
        amount = int(spend[1])
        receipt = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "fixed",
                   "mechanic": mechanic, "unit": unit, "recipient": "self", "spender": "source_unit",
                   "requested_amount": amount, "current_stock": None, "actual_spent": None,
                   "source_text": clean[:spend.end(2)]}
        if parsed := fixed_source_actions(spend[3], trigger, names, units, source_context=[receipt]):
            yield mechanic, "consume", "self", {"other_value": amount, "other_value_unit": unit}, [receipt]
            for row in parsed[1]:
                name, operation, recipient = (row.pop(key) for key in ("mechanic", "effect_type", "recipient"))
                yield name, operation, recipient, row, row.pop("conditions")
            return

    if match := _SCOPED_DAMAGE.fullmatch(clean):
        actor, modifier, attack_type, scope = match.groups()
        selector = _whole_ally_selection(actor) if actor else None
        if not selector and (support or actor and normalized(actor) not in {"this unit", "this unit's base attack skills"}):
            return
        conditions = [{"condition_type": "recipient_selection", "selection": selector}] if selector else []
        if actor and normalized(actor) == "this unit's base attack skills":
            conditions.append({"condition_type": "source_skill_filter", "skill_kind": "base_attack"})
        if attack_type:
            conditions.append({"condition_type": "damage_type", "attack_type": attack_type.title()})
        scope = scope.strip()
        if filters := _DAMAGE_SCOPE.fullmatch(scope):
            if filters["crit"]:
                conditions.append({"condition_type": "critical_hit"})
            if filters["attack"]:
                gate = {"condition_type": "source_skill_filter", "attack_type": filters["attack"].title()}
                if filters["base"]:
                    gate["skill_kind"] = "base_skill"
                conditions.append(gate)
        elif hp := _DAMAGE_HP.fullmatch(scope):
            conditions.append({"condition_type": "source_condition_tree", "source_text": scope,
                               "condition_tree": {"fact": "target_hp_percent", "op": "lt" if hp[1].casefold() == "below" else "gt",
                                                  "value": int(hp[2])}})
        elif count := _DAMAGE_TARGET_COUNT.fullmatch(scope):
            conditions.append({"condition_type": "source_condition_tree", "source_text": scope,
                               "condition_tree": {"fact": "selected_target_count", "op": "ge", "value": int(count[1])}})
        else:
            return
        number = float(modifier) if "." in modifier else int(modifier)
        yield "Damage", "modify_damage", "ally" if selector else "self", {"other_value": number, "other_value_unit": "damage_percent"}, conditions
        return
    if (match := _ALLY_LAST_SKILL_POWER.fullmatch(clean)) and (selector := _whole_ally_selection(match[1])):
        stat = f"{match[3].title()} Power"
        yield stat, "modify_power", "ally", {"other_value": int(match[2]), "other_value_unit": stat.lower().replace(" ", "_")}, [
            {"condition_type": "recipient_selection", "selection": selector},
            {"condition_type": "source_condition_tree", "condition_tree": {"fact": "is_last_selected_skill", "value": True}, "source_text": clean},
        ]
        return
    if trigger and (convert := _CONVERT_STOCK.fullmatch(clean)) and (old := _fixed_status(convert[1], names, units)) and (
        new := _fixed_status(convert[3], names, units)
    ):
        target = "target" if convert[2].casefold().endswith("target") else "self"
        yield old[0], "convert", target, {}, [{"condition_type": "status_conversion", "mechanic": new[0],
                    "from_mechanic": old[0], "from_unit": old[1], "to_unit": new[1], "amount": None, "source_text": clean}]
        return
    if trigger and (tremor := _TREMOR.fullmatch(clean)):
        operation = "convert" if tremor[1] else "conditional_benefit"
        name = tremor[2] if tremor[1] else "Tremor Burst"
        yield name, operation, "target", {}, [{"condition_type": "tremor_event", "mechanic": "Tremor",
                    "operation": "amplitude_conversion" if tremor[1] else "trigger_tremor_burst"}]
        return

    if (amp := _ALLY_AMPLIFICATION.fullmatch(clean)) and (selector := _whole_ally_selection(amp[1])):
        if (status := _fixed_status(amp[4], names, units)) and status[1]:
            mechanic, unit, _ = status
            operation = "gain_amplification" if amp[2].casefold() == "gains" else "amplify_application"
            yield (mechanic, operation, "ally", {"other_value": int(amp[3]), "other_value_unit": unit}, [
                {"condition_type": "recipient_selection", "selection": selector},
                {"condition_type": "modified_status_action", "operation": "gain" if amp[2].casefold() == "gains" else "apply",
                 "mechanic": mechanic, "unit": unit, "source_scope": "skill_and_coin" if amp[6] or "coin effects" in clean.casefold() else "skill"},
            ])
            return
    if trigger and (reduction := _REDUCE_STOCK.fullmatch(clean)) and (status := _fixed_status(reduction[2], names, units)) and status[1]:
        mechanic, unit, _ = status
        target = "target" if reduction[1].casefold() == "target" else "self"
        operation = "modify_count" if unit == "count" else "resource_change"
        yield mechanic, operation, target, {"count_delta": -int(reduction[3])} if unit == "count" else {
            "other_value": -int(reduction[3]), "other_value_unit": unit}, []
        return
    if (grant := _RANKED_GAIN.fullmatch(clean)) and (selection := _whole_ally_selection(grant[1])):
        source = [{"condition_type": "recipient_selection", "selection": selection}]
        if parsed := fixed_source_actions(f"Gain {grant[2]}", trigger, names, units, source_context=source):
            for row in parsed[1]:
                name = row.pop("mechanic")
                conditions = row.pop("conditions")
                row.pop("recipient")
                row.pop("effect_type")
                row["recipient_selector"] = grant[1]
                yield name, "apply", "ally", row, conditions


def _context_resource_actions(text, trigger, fragment, dictionary, digest, names, units):
    from src.mechanics.skill_effect_candidates import _fixed_status, _top_level_parts, fixed_source_actions

    if (match := _STOCK_SPEND_REWARD.fullmatch(text)) and (stock := _fixed_status(match[2], names, units)) and stock[1]:
        definition = dictionary.resolve(stock[0], digest)
        recipient = "target" if match[3] and match[3].lower().endswith("target") else "self"
        reward = fixed_source_actions(f"{match[4]} {match[5]} {match[6]}", trigger, names, units, implicit_targets=True)
        if definition and reward:
            amount = int(match[1])
            instruction = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "fixed",
                           "mechanic": stock[0], "unit": stock[1], "recipient": recipient, "requested_amount": amount,
                           "current_stock": None, "actual_spent": None, "source_text": text}
            dependency = {"resolved_resource_change": {"fact": "source_resource_spend", "execution_fact": "skill_execution_id",
                          "owner_fact": "skill_owner_id", "matches": {"resource_id": definition["mechanic_id"],
                          "unit": stock[1], "action": "consume", "recipient": recipient,
                          "source_fragment_id": fragment["fragment_id"],
                          **({"event": trigger} if trigger else {}),
                          **({"coin_index": fragment["coin_index"]} if fragment["coin_index"] is not None else {})}, "minimum_amount": amount,
                          "maximum_amount": amount}}
            yield stock[0], "consume", recipient, {"other_value": amount, "other_value_unit": stock[1]}, [instruction]
            for action in reward[1]:
                name, operation, target, conditions = (action.pop(key) for key in ("mechanic", "effect_type", "recipient", "conditions"))
                yield name, operation, target, action, [*conditions, {"condition_type": "source_condition_tree",
                    "condition_tree": dependency, "source_text": text}]
            return
    cumulative = _CUMULATIVE_SPEND.fullmatch(text)
    damage = _SPEND_DAMAGE.fullmatch(text)
    if not cumulative and not damage:
        return
    if damage:
        number, resources, maximum = damage.groups()
        name, output_unit, operation, step = "Damage", "damage_percent", "modify_damage", 1
        maximum = int(maximum)
    else:
        verb, number, output, step, resources, alternate_step, alternate_resources = cumulative.groups()
        if verb.casefold() != "gain" or not (stock := _fixed_status(output, names, units)) or not stock[1]:
            return
        name, output_unit, _ = stock
        operation, step, resources, maximum = "gain", int(step or alternate_step), resources or alternate_resources, None
    inputs = [_fixed_status(part, names, units) for part in _top_level_parts(resources, r"\s+and\s+")]
    if not inputs or any(stock is None or stock[1] is None for stock in inputs):
        return
    operands = []
    for resource, unit, _ in inputs:
        definition = dictionary.resolve(resource, digest)
        if not definition or (digest, definition["mechanic_id"]) in dictionary.conflicts:
            return
        operands.append({"parameter": "resource_spent", "measurement": "encounter_cumulative_spend", "actual_spent": None,
                         "mechanic": resource, "mechanic_id": definition["mechanic_id"], "unit": unit,
                         "recipient": "self", "linked_spend": False})
    scaling = {"condition_type": "parameter_scaling", "operands": operands, "step": step,
               "aggregation": "sum" if len(operands) > 1 else "single", "bonus_per_step": float(number) if "." in number else int(number),
               "max_bonus": maximum, "min_bonus": None, "output_unit": output_unit, "scope": "encounter",
               "source_excerpt": text}
    yield name, operation, "self", {"other_value_unit": output_unit}, [scaling]


def _passive_timed_clauses(text):
    """Split a passive only where the source starts another explicit top-level timed instruction."""
    from src.mechanics.skill_effect_candidates import _top_level_parts

    if not _source_event(text)[0] or re.search(r"\b(?:otherwise|instead|following effects)\b|\s[-·•]\s", text, re.I):
        return [text]
    parts = _top_level_parts(text, r"\s+(?=(?:Turn Start|Turn End|Combat Start|Combat End|Encounter Start|Attack End):\s)")
    return parts if parts and all(_source_event(part)[0] for part in parts) else [text]


def _source_event(text):
    from src.mechanics.skill_effect_candidates import _FIXED_TRIGGERS

    label, body = split_timing(text)
    events = {**_FIXED_TRIGGERS, "On Evade": "on_evade", "On Kill": "on_kill", "On Clash Win": "clash_win",
              "On Clash Lose": "clash_lose", "Hit after Clash Win": "hit_after_clash_win", "On Target Kill": "on_target_kill"}
    if label in events:
        return events[label], body
    if match := _TEXT_TIMING.match(body):
        return match[1].lower().replace(" ", "_"), body[match.end():]
    if match := _PROSE_EVENT.match(body):
        return _PREFIX_EVENTS[match[1].casefold()], body[match.end():]
    return None, text


def _ranked_source_action(body, trigger, names, units):
    from src.mechanics.resource_rules import source_ally_selection
    from src.mechanics.skill_effect_candidates import fixed_source_actions

    if not trigger:
        return None
    if heal := _RANKED_HEAL.fullmatch(body):
        selector = heal["selector"]
        selection = source_ally_selection(selector)
        if not selection or normalized(selection["source_fragment"]) != normalized(selector):
            return None
        metric = (heal["metric"] or "HP").lower()
        return metric.upper(), "heal", "ally", {
            "other_value": int(heal["amount"]), "other_value_unit": "percent_max_hp" if heal["max_hp"] else metric,
        }, [{"condition_type": "recipient_selection", "selection": selection}]
    if grant := _RANKED_GRANT.fullmatch(body):
        items, selector = grant.groups()
        selection = source_ally_selection(selector)
        if not selection or normalized(selection["source_fragment"]) != normalized(selector):
            return None
        parsed = fixed_source_actions(f"Gain {items}", trigger, names, units)
        if not parsed or len(parsed[1]) != 1:
            return None
        action, = parsed[1]
        mechanic = action.pop("mechanic")
        action.pop("recipient")
        action.pop("effect_type")
        conditions = action.pop("conditions")
        return mechanic, "apply", "ally", action, [*conditions, {"condition_type": "recipient_selection", "selection": selection}]
    return None


def _source_action_branches(
    body, trigger, fragment, component, dictionary, units, names, shared_context, *, deepen=False,
):
    from src.mechanics.skill_effect_candidates import _LIMIT, _fixed_bonuses, _fixed_status, _top_level_parts, fixed_source_actions, source_condition_clause
    from src.mechanics.scaling_effect_candidates import scoped_clause_scalings
    from src.mechanics.skill_execution import execution_instruction

    digest = component["source_snapshot_sha256"]
    parts = _INLINE_ELSE.split(body)
    contextual = any(item["condition_type"] == "source_action_span" for item in shared_context)
    passive_role = (component["passive"] or {}).get("role")
    gate = (_component_clause(parts[0], dictionary, digest, units, bearer=passive_role != "support") if contextual
            else source_condition_clause(parts[0], dictionary, digest, units))
    if len(parts) > 2 or len(parts) > 1 and not gate:
        return []
    branches = [(gate[1], gate[0], gate[2])] if gate else [(body, None, None)]
    if len(parts) == 2:
        branches.append((parts[1], {"not": gate[0]}, gate[2]))
    result = []
    for index, (action, condition, source) in enumerate(branches):
        context = list(shared_context)
        if contextual and len(branches) == 2:
            context.append({"condition_type": "source_alternative_choice", "choice": "base" if index == 0 else "alternative"})
        if condition:
            context.append({"condition_type": "source_condition_tree", "condition_tree": condition,
                            "source_text": source, "fragment_ids": [fragment["fragment_id"]]})
        if duration := _LEADING_DURATION.match(action):
            context.append({"condition_type": "duration", "source_text": duration[1]})
            action = action[duration.end():]
        if deepen and passive_role == "support" and (trigger or contextual) and re.match(r"(?:Gain|Heal|Restore|Lose)\b", action, re.I):
            return []
        parsed = fixed_source_actions(action, trigger, names, units, passive=bool(component["passive"]),
                                      source_context=context, implicit_targets=deepen and passive_role != "support",
                                      structured_selectors=deepen)
        if parsed:
            event, actions = parsed
            if not actions:
                return []
            for row in actions:
                name, operation, recipient = (row.pop(key) for key in ("mechanic", "effect_type", "recipient"))
                conditions = row.pop("conditions")
                result.append((event, (name, operation, recipient, row, conditions)))
            continue
        # Explicit limits also apply to atomic actions outside the fixed status grammar.
        action = re.sub(r"((?:per turn|per encounter|per skill))\.\)$", r"\1)", action, flags=re.I)
        limited = _LIMIT.search(action.rstrip("."))
        clean = action
        if limited:
            number, period = limited.groups()
            count = {"once": 1, "twice": 2}.get(number.lower())
            context.append({"condition_type": "activation_limit", "count": count or int(number.split()[0]),
                            "period": period.lower(), "source_text": limited[0].strip()})
            clean = action[:limited.start()].strip()
        elif deepen and (target_limit := _PER_ACTOR_LIMIT.search(clean)):
            context.append({"condition_type": "activation_limit", "count": int(target_limit[1]), "period": "turn",
                            "per_entity": "target", "source_text": target_limit[0].strip()})
            clean = clean[:target_limit.start()].strip()
            if local := fixed_source_actions(clean, trigger, names, units, source_context=context):
                for row in local[1]:
                    name, operation, recipient = (row.pop(key) for key in ("mechanic", "effect_type", "recipient"))
                    result.append((trigger, (name, operation, recipient, row, row.pop("conditions"))))
                continue
        elif limit := _UNSCOPED_LIMIT.search(clean):
            context.append(extract_activation_limit(limit[0]))
            clean = clean[:limit.start()].strip()
        if contextual and clean != action:
            local = fixed_source_actions(clean.rstrip("."), trigger, names, units, source_context=context,
                                         passive=bool(component["passive"]), implicit_targets=passive_role != "support",
                                         structured_selectors=True)
            if local and local[1]:
                for row in local[1]:
                    name, operation, recipient = (row.pop(key) for key in ("mechanic", "effect_type", "recipient"))
                    result.append((local[0], (name, operation, recipient, row, row.pop("conditions"))))
                continue
        if trigger and (spending_actions := _fixed_bonuses(clean.rstrip("."), None, names, units)):
            for row in spending_actions:
                name, operation, recipient = (row.pop(key) for key in ("mechanic", "effect_type", "recipient"))
                conditions = row.pop("conditions")
                result.append((trigger, (name, operation, recipient, row, [*context, *conditions])))
            continue
        extra = list(_extra_catalog_actions(clean, fragment["scope"], contextual=contextual))
        if contextual and not extra:
            extra = list(_context_rule_actions(clean, trigger, fragment, dictionary, digest, passive_role))
        if contextual and passive_role != "support" and not extra:
            extra = list(_context_resource_actions(clean, trigger, fragment, dictionary, digest, names, units))
        if deepen and not extra:
            extra = list(_deep_clause_actions(clean, trigger, names, units, support=passive_role == "support"))
        actor = next((item["selection"] for item in context if item["condition_type"] == "actor_selection"), None)
        if not extra and (fragment["scope"] in {"skill", "coin"} or contextual and (passive_role != "support" or actor)) and not (
            contextual and re.search(r"\b(?:instead|otherwise|then)\b", clean, re.I)
        ):
            extra = list(scoped_clause_scalings(clean, trigger, names, units))
            if contextual and actor:
                extra = [(name, operation, "ally", values, [*conditions, {"condition_type": "recipient_selection", "selection": actor}])
                         for name, operation, recipient, values, conditions in extra if
                         (operation == "modify_damage" and recipient == "self" or recipient != "self")]
        if extra:
            for fields in extra:
                timing = trigger
                if contextual and timing is None:
                    if fields[1] == "modify_damage":
                        timing = "damage_resolution"
                    elif any(item.get("scope") == "encounter" and item["condition_type"] == "parameter_scaling" for item in fields[4]):
                        timing = "resource_spent"
                result.append((timing, (*fields[:4], [*context, *fields[4]])))
        elif trigger == "on_hit" and (threshold := _HIT_THRESHOLD.fullmatch(clean)):
            result.append((trigger, ("Stagger Threshold", "conditional_benefit", "target", {
                "other_value": int(threshold[1]), "other_value_unit": "percent_damage_dealt",
            }, [*context, {"condition_type": "runtime_operand", "parameter": "damage_dealt", "recipient": "target",
                           "value": None, "operation": "raise_stagger_threshold"}])))
        elif (heal := _SELF_HEAL.fullmatch(clean)) and not (heal[2] and heal[3].casefold() == "sp"):
            result.append((trigger, (heal[3].upper(), "heal", "self", {
                "other_value": int(heal[1]), "other_value_unit": heal[3].casefold() + ("_percent" if heal[2] else ""),
            }, context)))
        elif ranked := _ranked_source_action(clean, trigger, names, units):
            result.append((trigger, (*ranked[:4], [*context, *ranked[4]])))
        elif trigger and (spend := _EXPLICIT_SPEND.fullmatch(clean)) and (stock := _fixed_status(spend[2], names, units)) and stock[1]:
            name, unit, evidence = stock
            amount = int(spend[1])
            spending = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "fixed",
                        "mechanic": name, "unit": unit, "recipient": "self", "spender": "source_unit",
                        "requested_amount": amount, "max_spend": None, "current_stock": None, "actual_spent": None,
                        "source_text": clean}
            result.append((trigger, (name, "consume", "self", {"other_value": amount, "other_value_unit": unit},
                                     [*context, spending, *([{"condition_type": "source_unit_evidence", **evidence}] if evidence else [])])))
        elif trigger and fragment["coin_index"] and _REUSE_COIN.fullmatch(action):
            event_label = trigger.replace("_", " ")
            source_action = re.sub(r"^Reuse Coin\b", "Reuse this Coin", action, flags=re.I)
            repeat_scope = bool(re.search(r"\(once per Skill\)", source_action, re.I))
            source_action = re.sub(r"\s*\(once per Skill\)\.?$", "", source_action, flags=re.I)
            instruction = execution_instruction(f"[{event_label}] {source_action}", fragment["coin_index"])
            if not instruction:
                return []
            instruction["source_text"] = fragment["source_text"]
            if condition:
                instruction.update(condition_text=source, condition_tree=condition)
            if repeat_scope:
                instruction.update(repeat_limit=1, limit_scope="skill")
            result.append((trigger, ("Coin Reuse", "conditional_benefit", "self", {}, [*context, instruction])))
        elif deepen and (parts := _top_level_parts(clean, _CONTEXT_COORDINATED_ACTION if contextual else _COORDINATED_ACTION)) and len(parts) > 1 and not re.search(
            r"\b(?:or|instead|otherwise)\b", clean, re.I
        ):
            groups = [_source_action_branches(part, trigger, fragment, component, dictionary, units, names,
                                              [*context, {"condition_type": "source_action_order", "position": index,
                                                          "source_text": clean}], deepen=True)
                      for index, part in enumerate(parts, 1)]
            if not all(groups):
                return []
            for group in groups:
                result.extend(group)
        elif deepen and fragment["scope"] in {"skill", "passive"}:
            instruction = execution_instruction(f"[{(trigger or 'source action').replace('_', ' ')}] {action}", None)
            if not instruction or instruction["operation"] not in {"replace_skill", "follow_up_skill", "reuse_skill"}:
                return []
            if status := instruction.get("required_ally_status"):
                definition = dictionary.resolve(status, digest)
                if not definition or (digest, definition["mechanic_id"]) in dictionary.conflicts:
                    return []
                instruction["condition_tree"] = {"status_at_recipient": {"recipient": "trigger_actor", "mechanic_id": definition["mechanic_id"]}}
                instruction["actor_scope"] = "other_ally"
            elif trigger is None:
                return []
            instruction.update(source_scope=fragment["scope"], source_text=fragment["source_text"])
            mechanic = "Skill Reuse" if instruction["operation"] == "reuse_skill" else "Skill Replacement"
            result.append((instruction["trigger"], (mechanic, "trigger_other_skill", "self", {}, [*context, instruction])))
        else:
            return []
    return result


def _context_rule_actions(text, trigger, fragment, dictionary, digest, passive_role):
    if (match := _AMPLITUDE.fullmatch(text)) and (operation := dictionary.resolve(match[1], digest)) and (
        destination := dictionary.resolve(match[2], digest)
    ) and not any((digest, definition["mechanic_id"]) in dictionary.conflicts for definition in (operation, destination)):
        yield operation["name"], "convert", "target", {}, [{"condition_type": "status_conversion",
              "mechanic": destination["name"], "target_mechanic_id": destination["mechanic_id"],
              "rule_mechanic_id": operation["mechanic_id"], "source_text": text}]
    elif trigger and fragment["scope"] in {"skill", "coin"} and (match := _RUNTIME_COIN_KIND.fullmatch(text)):
        yield "Unbreakable Coin", "conditional_benefit", "self", {}, [{"condition_type": "skill_execution",
              "operation": "convert_coin_kind", "trigger": trigger, "source_scope": fragment["scope"],
              "source_coin_index": fragment["coin_index"], "selector": "all_coins" if match[1].casefold() == "all coins" else "final_coin",
              "coin_kind": "unbreakable", "source_text": text}]
    elif passive_role != "support" and (match := _BARE_STAT.fullmatch(text)):
        stat = (match[2] or match[3]).title() + " Power"
        yield stat, "modify_power", "self", {"other_value": int(match[1] or match[4]),
                                            "other_value_unit": stat.lower().replace(" ", "_")}, []
    elif trigger and passive_role != "support" and (match := _DAMAGE_HEAL.fullmatch(text)):
        percent = float(match[1]) if "." in match[1] else int(match[1])
        yield "HP", "heal", "self", {"other_value": percent, "other_value_unit": "percent_damage_dealt"}, [
            {"condition_type": "runtime_operand", "parameter": "damage_dealt", "value": None, "operation": "heal_hp"}]
    elif trigger and (match := _DAMAGE_STAGGER.fullmatch(text)):
        yield "Stagger Threshold", "conditional_benefit", "target", {
            "other_value": int(match[2]), "other_value_unit": "percent_damage_dealt"}, [
            {"condition_type": "runtime_operand", "parameter": "damage_dealt", "value": None,
             "operation": "raise_stagger_threshold", "threshold_selection": "first" if match[1] else None}]
    elif trigger and (match := _SP_DAMAGE.fullmatch(text)):
        yield "SP", "resource_change", "target", {"other_value": -int(match[1]), "other_value_unit": "sp"}, []
    elif passive_role != "support" and (match := _CLASH_DAMAGE.fullmatch(text)):
        yield "Damage", "modify_damage", "self", {"other_value": float(match[1]), "other_value_unit": "damage_percent"}, [
            {"condition_type": "source_condition_tree", "condition_tree": {"fact": "clash_won", "value": True}, "source_text": text}]
    elif (match := _TAKEN_DAMAGE.fullmatch(text)) and (selection := _whole_ally_selection(match[1])):
        filters = [{"condition_type": "source_skill_filter", "skill_kind": "attack"}] if match[3] else []
        yield "Damage", "modify_damage", "ally", {"other_value": float(match[2]), "other_value_unit": "damage_percent"}, [
            *filters, {"condition_type": "recipient_selection", "selection": selection},
            {"condition_type": "damage_direction", "direction": "received"}]


def _context_rows(component, passive_body, passive_boundaries):
    from src.mechanics.skill_effect_candidates import _top_level_parts

    clean = lambda text: _SPACING.sub(r"\1", " ".join(text.split()))
    whole = clean(component["source_text"]) if component["source_text"] else ""
    body = clean(passive_body) if passive_body else ""
    body_start = len(whole) - len(body) if body and whole.endswith(body) else None
    cursor = 0
    for fragment in component["fragments"]:
        text = clean(fragment["source_text"])
        at = whole.find(text, cursor)
        if at >= 0:
            cursor = at + len(text)
        if at >= 0 and body_start is not None and at < body_start:
            text = text[body_start - at:].strip()
            if not text:
                yield fragment, None
                continue
        parts = (_top_level_parts(text, _CONTEXT_BOUNDARY) or [text]) if fragment["scope"] != "unknown" else [text]
        if passive_boundaries and text == body:
            parts = [part for paragraph in passive_boundaries["paragraphs"]
                     for part in (_top_level_parts(clean(paragraph), _CONTEXT_BOUNDARY) or [clean(paragraph)])]
        for part in parts:
            if part:
                # Flattened passive paragraphs can place a replacement immediately after its base action.
                alternatives = _top_level_parts(part, r"\s+(?=If\s.+\binstead\b)")
                if len(alternatives) == 2 and re.search(r"\w", alternatives[0]) and _REPLACEMENT_WORD.search(alternatives[1]):
                    for clause in alternatives:
                        yield fragment, clause
                else:
                    yield fragment, part


def _context_event(text, dictionary, digest, units):
    from src.mechanics.skill_effect_candidates import source_condition_tree

    if prose := _deep_source_event(text, dictionary, digest, units):
        return prose
    if match := _CONTEXT_QUALIFIED_EVENT.fullmatch(text):
        event = match[1].casefold().replace(" ", "_")
        if match[3]:
            return (f"{match[3].casefold()}_hit", match[4], []) if event == "hit" else None
        return ("on_hit" if event == "hit" else event, match[4],
                [{"condition_type": "source_skill_filter", "attack_type": match[2].title()}])
    if match := _HIT_WHILE.fullmatch(text):
        conditions = []
        if premise := match[2]:
            tree = ({"fact": "using_this_skill", "value": True} if premise.casefold() == "using this skill" else
                    {"fact": "self_has_shield", "value": True} if premise.casefold() == "shielded" else
                    source_condition_tree(premise, dictionary, digest, units))
            if not tree:
                return None
            conditions.append({"condition_type": "source_condition_tree", "condition_tree": tree, "source_text": premise})
        event = "when_hit" if match[1].casefold() == "hit" else "when_attacked"
        return event, match[3], conditions
    if (match := _ALLY_ATTACK.fullmatch(text)) and (selector := _whole_ally_selection(match[1])):
        if tree := source_condition_tree(f"target {match[2][5:]}", dictionary, digest, units):
            return "on_attack", match[3], [
                {"condition_type": "actor_selection", "selection": selector},
                {"condition_type": "source_condition_tree", "condition_tree": tree, "source_text": match[2]},
            ]
    if (match := _RANKED_HIT.fullmatch(text)) and (selector := _whole_ally_selection(match[1])):
        return "on_crit" if match[2] else "on_hit", match[4], [
            {"condition_type": "actor_selection", "selection": selector},
            {"condition_type": "source_skill_filter", "attack_type": match[3].title()},
        ]
    if (match := _ALLY_TIMED_GRANT.fullmatch(text)) and (selector := _whole_ally_selection(match[1])):
        trigger = "on_evade" if match[2].casefold() == "evade" else match[2].casefold().replace(" ", "_")
        return trigger, f"Apply {match[3]} to {match[1]}", [{"condition_type": "actor_selection", "selection": selector}]
    if (match := _SKILL_STATUS_EVENT.fullmatch(text)) and (definition := dictionary.resolve(match[1], digest)):
        if (digest, definition["mechanic_id"]) not in dictionary.conflicts:
            return definition["name"].casefold().replace(" ", "_"), match[2], [
                {"condition_type": "source_skill_filter", "skill_kind": "skill", "source_text": text[:match.start(2)]}]
    if match := _AFTER_SKILL.fullmatch(text):
        return "skill_end", match[1], [{"condition_type": "source_skill_filter", "skill_kind": "attack"}]
    if (kill := _AFTER_STATUS_KILL.fullmatch(text)) or (trailing_kill := _ON_STATUS_KILL.fullmatch(text)):
        status, action = kill.groups() if kill else tuple(reversed(trailing_kill.groups()))
        # An application cap at the end of a trailing event applies to the action.
        if limit := re.search(r"\s*\((?:once|twice|\d+ times?) per (?:turn|skill|encounter)\)\.?$", status, re.I):
            action = f"{action} {limit[0].strip()}"
            status = status[:limit.start()]
        if tree := source_condition_tree(f"target has {status.rstrip('.')}", dictionary, digest, units):
            return "on_kill", action, [{"condition_type": "source_condition_tree", "condition_tree": tree, "source_text": status}]
    if (match := _RANKED_EVENT.fullmatch(text)) and (selector := _whole_ally_selection(match[1])):
        event, body = _source_event(match[2])
        if event:
            return event, body, [{"condition_type": "actor_selection", "selection": selector}]
    return None


def _contextual_source_actions(component, existing, dictionary, units, names, passive_body, passive_boundaries, application_axes):
    if not any(f.get("unresolved_reason") in RESIDUAL_ACTION_REASONS or f.get("unparsed_source_clauses")
               or f.get("partial_rule_coverage") for f in component["fragments"]):
        return existing
    digest = component["source_snapshot_sha256"]
    frames, previous, plans = {}, {}, []
    unresolved, heading_links, headings = defaultdict(list), defaultdict(set), {}
    indexed = {row.effect_id: row for row in existing}
    originals = {f["fragment_id"]: [indexed[i] for i in f.get("effect_ids", ())] for f in component["fragments"]}
    metadata = set()
    scope = None
    for ordinal, (fragment, text) in enumerate(_context_rows(component, passive_body, passive_boundaries)):
        key = fragment["fragment_id"]
        if text is None:
            if not any(row.effect_type != "unknown" for row in originals[key]):
                metadata.add(key)
            continue
        current_scope = fragment["scope"], fragment["coin_index"]
        if current_scope != scope:
            frames.clear()
            previous.clear()
            scope = current_scope
        bullet = _CONTEXT_BULLET.match(text)
        depth = (2 if bullet[1] == "·" else 1) if bullet else 0
        action = text[bullet.end():] if bullet else text
        for level in tuple(frames):
            if level >= depth:
                del frames[level]
        for level in tuple(previous):
            if level > depth:
                del previous[level]
        parent_id, trigger, inherited = frames[max(frames)] if frames else (None, None, ())
        event, body = _source_event(action)
        context = list(inherited) if inherited is not None else []
        if inherited is None:
            unresolved[key].append(text)
            continue
        if prose := _context_event(body if event else action, dictionary, digest, units):
            if event and prose[0] != event:
                context.append({"condition_type": "source_event_dependency", "event": event, "fragment_id": key})
            event, body, conditions = prose
            context.extend(conditions)
        local_event = event
        event = event or trigger
        if body == "" or body.endswith(":") or _CONTEXT_LIST.search(body):
            premise = _CONTEXT_LIST.sub("", body).strip().rstrip(":,")
            condition = _component_condition(premise, dictionary, digest, units,
                                             bearer=(component["passive"] or {}).get("role") != "support") if premise else None
            if premise and condition is None:
                frames[depth] = (key, event, None)
                unresolved[key].append(text)
            else:
                if condition:
                    context.append(_component_gate(condition, premise, fragment))
                context.append({"condition_type": "source_action_heading", "fragment_id": key, "source_order": ordinal})
                frames[depth] = (ordinal, event, tuple(context))
                headings[ordinal] = (key, text)
            previous.pop(depth, None)
            continue
        if not body or current_scope[0] == "unknown" and event is None:
            unresolved[key].append(text)
            continue
        parent = previous.get(depth)
        explicit_else = _ELSE_START.match(body)
        instead = _REPLACEMENT_WORD.search(body)
        semantic = (body[explicit_else.end():] if explicit_else else
                    body[:instead.start()] + body[instead.end():] if instead else body)
        local_gate = _component_clause(semantic, dictionary, digest, units,
                                      bearer=(component["passive"] or {}).get("role") != "support")
        group = None
        if explicit_else or instead and local_gate and not re.match(r"(?:activate|replace)\b", local_gate[1], re.I):
            if parent is None and bullet and parent_id is None:
                parent = previous.get(depth - 1)
            compatible = parent and parent["parent"] == parent_id and parent["branch"] is None and (
                local_event is None or parent["source_event"] == event)
            if not compatible or explicit_else and not parent["gate"] or instead and parent["gate"]:
                unresolved[key].append(text)
                previous.pop(depth, None)
                continue
            group = f"{parent['key']}:{parent['ordinal']}"
            event = parent["source_event"]
            if explicit_else:
                base_gate = parent["gate"]
                context.append(_component_gate({"not": base_gate[0]}, base_gate[2], parent["fragment"]))
            else:
                context.append(_component_gate(local_gate[0], local_gate[2], fragment))
                semantic = local_gate[1]
            if re.match(r"deal\b", semantic, re.I) and (actor := re.match(r"(.+?) deals\b", parent["text"], re.I)):
                if _whole_ally_selection(actor[1]):
                    semantic = re.sub(r"^deal\b", f"{actor[1]} deals", semantic, flags=re.I)
        elif local_gate and not _INLINE_ELSE.search(semantic) and not instead:
            context.append(_component_gate(local_gate[0], local_gate[2], fragment))
            semantic = local_gate[1]
        elif instead:
            semantic = body
            if parent and parent["branch"] is None and parent["parent"] == parent_id and re.match(
                r"(?:If|When|At|Unless)\b.*\b(?:inflict|gain|deal|give|apply)\b", semantic, re.I
            ):
                unresolved[parent["key"]].append(parent["text"])
                parent["fragment"]["unresolved_exclusive_replacement"] = True
                parent["actions"] = []
        context.append({"condition_type": "source_action_span", "fragment_id": key, "source_text": text,
                        "source_order": ordinal, "scope": fragment["scope"], "coin_index": fragment["coin_index"]})
        local = _source_action_branches(semantic, event, fragment, component, dictionary, units, names, context, deepen=True)
        candidates = []
        for index, (timing, fields) in enumerate(local):
            source = {**fragment, "source_text": text}
            [candidate] = list(_direct_catalog_effect(component, source, dictionary, set(), timing, fields,
                                                     f"context:{ordinal}:{index}")) or [None]
            if candidate is not None:
                candidate = _refine_existing_source_fields(candidate, dictionary, units, application_axes)
                candidates.append(refine_component_effect(candidate, component, source, dictionary, {}))
        if not candidates or len(candidates) != len(local):
            unresolved[key].append(text)
            if group:
                unresolved[parent["key"]].append(parent["text"])
                parent["fragment"]["unresolved_exclusive_replacement"] = True
                parent["actions"] = []
            previous.pop(depth, None)
            continue
        if group:
            parent["branch"] = group
            if not explicit_else:
                negative = _component_gate({"not": local_gate[0]}, local_gate[2], fragment)
                parent["actions"] = [replace(row, conditions=[*row.conditions, negative]) for row in parent["actions"]]
        inline = bool(_INLINE_ELSE.search(semantic))
        plan = {"key": key, "ordinal": ordinal, "fragment": fragment, "text": text, "parent": parent_id,
                "gate": local_gate, "branch": group or (f"{key}:{ordinal}" if inline else None),
                "source_event": event, "actions": candidates, "replacement": bool(group), "inline": inline}
        plans.append(plan)
        previous[depth] = plan
    return _bind_contextual_actions(component, indexed, originals, plans, unresolved, heading_links, headings, metadata)


_FORMULA_CONDITIONS = {"parameter_scaling", "status_sum_scaling"}
_FORMULA_FIELDS = ("operands", "step", "bonus_per_step", "max_bonus", "min_bonus", "output_unit", "output_sin",
                   "output_damage_type", "rounding", "scope", "evaluation_timing", "aggregation")


def _same_context_condition(first, second):
    kind = first["condition_type"]
    if kind != second["condition_type"]:
        return False
    if kind in _FORMULA_CONDITIONS:
        return all(first.get(field) == second.get(field) for field in _FORMULA_FIELDS)
    if kind in {"self_status_at_least", "target_status_at_least", "source_condition_tree"}:
        provenance = {"source_text", "source_excerpt", "fragment_ids"}
        if kind != "source_condition_tree" and first.get("unit") is None and second.get("unit_evidence"):
            # A new reading of an unlabeled threshold must preserve the existing reviewed axis.
            provenance.update({"unit", "unit_evidence"})
        return {k: v for k, v in first.items() if k not in provenance} == {k: v for k, v in second.items() if k not in provenance}
    return first == second


def _contextual_action_match(old, candidate):
    equivalent = old.recipient == candidate.recipient or old.recipient == "unknown" or {
        old.recipient, candidate.recipient} == {"target", "enemy"}
    values = ("potency_delta", "count_delta", "other_value", "other_value_unit")
    numbers_agree = all(getattr(old, field) in (None, getattr(candidate, field)) for field in values)
    prior_count_reduction = (old.effect_type == "consume" and candidate.effect_type == "modify_count" and old.mechanic == candidate.mechanic
                             and old.trigger == candidate.trigger and equivalent and old.other_value_unit == "count" and candidate.count_delta is not None
                             and old.other_value == -candidate.count_delta and any(
                                 item["condition_type"] == "after_source_action" and item.get("operation") == "trigger_tremor_burst"
                                 for item in old.conditions))
    if prior_count_reduction:
        return True
    if not (old.effect_type in {candidate.effect_type, "unknown"} and equivalent and old.trigger in (None, candidate.trigger)
            and numbers_agree):
        return False
    before = next((item for item in old.conditions if item["condition_type"] in _FORMULA_CONDITIONS), None)
    after = next((item for item in candidate.conditions if item["condition_type"] in _FORMULA_CONDITIONS), None)
    if before or after:
        return bool(before and after and _same_context_condition(before, after))
    return old.mechanic == candidate.mechanic


def _bind_contextual_actions(component, indexed, originals, plans, unresolved, heading_links, headings, metadata):
    # Reconcile an entire exclusive family before recording either member.
    groups = defaultdict(list)
    for plan in plans:
        groups[plan["branch"] or f"row:{plan['ordinal']}"].append(plan)
    used, resolved, covered, bound_headings = set(), defaultdict(list), set(), set()
    for group, family in groups.items():
        edits, local_used, conflict = [], set(), False
        for plan in family:
            for candidate in plan["actions"]:
                local = originals[plan["key"]]
                matches = [row for row in local if row.effect_id not in used | local_used and _contextual_action_match(row, candidate)]
                if len(matches) > 1 or matches and matches[0].mechanics_verified and plan["branch"]:
                    conflict = True
                    break
                if not matches and any(row.mechanic == candidate.mechanic and row.effect_type in {candidate.effect_type, "unknown"}
                                       and row.effect_id not in used | local_used for row in local):
                    conflict = True
                    break
                if matches:
                    [row] = matches
                    local_used.add(row.effect_id)
                    if row.mechanics_verified:
                        edits.append((plan, row))
                        continue
                    updates = {field: getattr(candidate, field) for field in (
                        "effect_type", "trigger", "potency_delta", "count_delta", "other_value", "other_value_unit")}
                    if candidate.other_value_unit == "source_value" and any(
                        item["condition_type"] == "resource_generation" and item.get("unit") for item in row.conditions
                    ):
                        updates.pop("other_value")
                        updates.pop("other_value_unit")
                    if row.recipient == "unknown":
                        updates["recipient"] = candidate.recipient
                    if candidate.recipient_selector:
                        updates["recipient_selector"] = candidate.recipient_selector
                    context = [item for item in candidate.conditions if not any(
                        _same_context_condition(item, existing) for existing in row.conditions)]
                    candidate = replace(row, **updates, conditions=[*row.conditions, *context], conditions_status="parsed_candidate")
                if plan["branch"]:
                    alternative = plan["replacement"] or any(
                        row["condition_type"] == "source_alternative_choice" and row["choice"] == "alternative"
                        for row in candidate.conditions)
                    branch = {"condition_type": "exclusive_branch", "group_id": group,
                              "choice": "alternative" if alternative else "base"}
                    candidate = replace(candidate, conditions=[*candidate.conditions, branch], conditions_status="parsed_candidate")
                edits.append((plan, candidate))
        if conflict or family[0]["branch"] and any(
            row.effect_type != "unknown" and row.effect_id not in used | local_used
            and any(row.mechanic == candidate.mechanic for member in family for candidate in member["actions"])
            for plan in family for row in originals[plan["key"]]
        ):
            for plan in family:
                unresolved[plan["key"]].append(plan["text"])
                if plan["branch"]:
                    plan["fragment"]["unresolved_exclusive_replacement"] = True
            continue
        used |= local_used
        for plan, row in edits:
            indexed[row.effect_id] = row
            key = plan["key"]
            resolved[key].append(row.effect_id)
            covered.add(key)
            for condition in row.conditions:
                if condition["condition_type"] == "source_action_heading":
                    bound_headings.add(condition["source_order"])
                for parent in condition.get("fragment_ids") or ([condition["fragment_id"]] if condition["condition_type"] == "source_action_heading" else []):
                    if parent != key:
                        heading_links[parent].add(row.effect_id)
    for ordinal in headings.keys() - bound_headings:
        key, source = headings[ordinal]
        unresolved[key].append(source)
    for fragment in component["fragments"]:
        key = fragment["fragment_id"]
        if key in metadata:
            fragment["passive_summary_evidence"] = {"method": "outside_pinned_passive_paragraph",
                                                    "source_snapshot_sha256": component["source_snapshot_sha256"]}
            fragment["unresolved_reason"] = "header_or_execution_metadata"
        if key in covered:
            fragment["effect_ids"] = list(dict.fromkeys([*fragment.get("effect_ids", ()), *resolved[key]]))
        if links := heading_links.get(key):
            if key not in covered and not unresolved.get(key):
                fragment["context_for_effect_ids"] = sorted(set(fragment.get("context_for_effect_ids", ())) | links)
        if key in covered or key in heading_links or key in metadata:
            if pending := unresolved.get(key):
                fragment["unparsed_source_clauses"] = list(dict.fromkeys(pending))
            elif not fragment.get("partial_rule_coverage") and not any(
                row.effect_type != "unknown" and row.effect_id not in used for row in originals[key]
            ):
                fragment.pop("unparsed_source_clauses", None)
        # A resolved span may coexist with a gap in its original, coarser source fragment.
        if key in covered and any(
            idx.effect_type != "unknown" and idx.effect_id not in used for idx in originals[key]
        ):
            fragment.setdefault("unparsed_source_clauses", [fragment["source_text"]])
    return list(indexed.values())


_ABOVE = r"(?:the )?(?:above|preceding|previous|said) effect"
_FOLLOW_TREMOR = re.compile(rf"If this unit consumed less than (\d+) (.+?),\s*trigger Tremor Burst on self after activating {_ABOVE}\.?$", re.I)
_REPEAT_ABOVE = re.compile(rf"When spending (.+?),\s*activate {_ABOVE} (\d+) more times\.?$", re.I)
_CONSUME_AFTER = re.compile(rf"If {_ABOVE} was triggered,\s*consume all (.+?) at (Attack End|Skill End)\.?$", re.I)
_REPLACE_ABOVE = re.compile(rf"(?:replace {_ABOVE} with )(.+?) instead\.?$", re.I)
_REPLACE_TWO = re.compile(r"instead of the two (?:above|preceding|previous) effects,\s*(.+)", re.I)
_DOUBLE_ABOVE = re.compile(rf"double the amount of (.+?) gained (?:from|by) {_ABOVE}\.?$", re.I)
_BOOST_ABOVE = re.compile(rf"boost the (.+?) gained (?:from|by) {_ABOVE} by (\d+)% \(rounded down\)\.?$", re.I)
_TRADE_EFFECT = re.compile(r"convert the said effect into (.+?) next turn\.?$", re.I)
_SCHEDULE_SLOT = re.compile(r'replace the Skill on the leftmost Skill Slot\'s (bottom|top) row with "([^"]+)" '
                            r'at the next Turn Start\.?$', re.I)


def _source_resource(text, dictionary, digest, names, units):
    from src.mechanics.skill_effect_candidates import _fixed_status

    stock = _fixed_status(text.strip(), names, units)
    definition = dictionary.resolve(stock[0] if stock else text.strip(), digest)
    if not definition:
        # Catalog text sometimes drops a colon from the label shown in its own tooltip.
        label = normalized(text).replace(":", "")
        scoped = dictionary.entity_keys.get(digest, {})
        matches = {identifier for key, ids in scoped.items() if normalized(key).replace(":", "") == label for identifier in ids}
        if len(matches) == 1:
            definition = dictionary.records[next(iter(matches))]
    if not definition or (digest, definition["mechanic_id"]) in dictionary.conflicts:
        return None
    axes = definition.get("units") or ()
    axis = stock[1] if stock else None
    return definition, axis or (axes[0] if len(axes) == 1 else None)


def _source_dependency(operation, previous, fragment, gates=(), **details):
    ids = [effect.effect_id for effect in previous]
    checks = [{"source_action_outcome": {"effect_id": identifier}} for identifier in ids]
    rule = {"condition_type": "dependent_action", "operation": operation, "source_effect_ids": ids,
            "fragment_id": fragment["fragment_id"], "source_text": fragment["source_text"],
            "condition_tree": {"all": [*checks, *gates]}, **details}
    if operation == "repeat":
        rule["inherited_limits"] = [{"effect_id": effect.effect_id, "rule": condition} for effect in previous
                                    for condition in effect.conditions if condition["condition_type"] == "activation_limit"]
    return rule


def _pending_fragment(fragment):
    return (fragment.get("unresolved_reason") in RESIDUAL_ACTION_REASONS or fragment.get("unparsed_source_clauses")
            or fragment.get("partial_rule_coverage"))


def _dependent_gate(body, component, dictionary, units):
    digest = component["source_snapshot_sha256"]
    if gate := _component_clause(body, dictionary, digest, units):
        return gate
    prefix, separator, action = body.partition(",")
    if not separator:
        return None
    if re.fullmatch(r"If (?:the said Reson\. includes|there was) an A-Reson\.(?: in the Reson\. chain)?", prefix, re.I):
        return {"fact": "source_resonance_has_absolute_chain", "value": True}, action.strip(), prefix
    if match := re.fullmatch(r"If the highest A-Reson is (Wrath|Lust|Sloth|Gluttony|Gloom|Pride|Envy) A-Reson\.", prefix, re.I):
        return {"fact": "source_highest_absolute_resonance_sin", "value": match[1].title()}, action.strip(), prefix
    if match := re.fullmatch(r"(?:If )?this unit is in (.+?)", prefix, re.I):
        definition = dictionary.resolve(match[1].removesuffix(" state"), digest)
        if definition and (digest, definition["mechanic_id"]) not in dictionary.conflicts:
            return {"status_at_recipient": {"recipient": "self", "mechanic_id": definition["mechanic_id"]}}, action.strip(), prefix
    if threshold := _BEARER_THRESHOLD.fullmatch(prefix):
        stock = _source_resource(threshold[2], dictionary, digest, {}, units)
        if stock and stock[1]:
            raw = threshold[1].casefold()
            amount = int(re.search(r"\d+", raw)[0])
            condition = {"recipient": "self", "mechanic_id": stock[0]["mechanic_id"], "unit": stock[1]}
            if raw.endswith("+"):
                condition["minimum"] = amount
            elif raw.startswith(("less than", "fewer than")):
                condition["maximum"] = amount - 1
            elif raw.startswith("more than"):
                condition["minimum"] = amount + 1
            elif raw.endswith("-"):
                condition["maximum"] = amount
            else:
                condition.update(minimum=amount, maximum=amount)
            return {"status_at_recipient": condition}, action.strip(), prefix
    return None


def _dependent_fragment_effect(component, fragment, dictionary, event, fields, suffix):
    if not any(condition["condition_type"] == "source_action_span" for condition in fields[4]):
        anchor = {"condition_type": "source_action_span", "fragment_id": fragment["fragment_id"],
                  "scope": fragment["scope"], "coin_index": fragment["coin_index"], "source_text": fragment["source_text"]}
        fields = (*fields[:4], [*fields[4], anchor])
    return next((refine_component_effect(effect, component, fragment, dictionary, {})
                 for effect in _direct_catalog_effect(component, fragment, dictionary, set(), event, fields,
                                                       f"dependent:{suffix}")), None)


def _complete_dependent_sources(component, existing, dictionary, units, names, skill_keys, passive_body, application_axes):
    """Resolve named, adjacent actions using the same fragment and effect contracts."""
    from src.data_import.limbusdeck_parser import catalog_name_key

    pending = [fragment for fragment in component["fragments"] if _pending_fragment(fragment)]
    if not pending and component["sufficiently_structured"]:
        return existing
    digest = component["source_snapshot_sha256"]
    rows = {effect.effect_id: effect for effect in existing}
    prior_fragment = None
    previous_two = []
    heading_event = None
    heading_fragment = None
    for fragment in component["fragments"]:
        previous = []
        if prior_fragment and all(prior_fragment[key] == fragment[key] for key in ("scope", "coin_index")):
            previous = [rows[key] for key in prior_fragment.get("effect_ids", ()) if rows[key].effect_type != "unknown"]
            previous_two = [*previous_two[-1:], previous]
        else:
            previous_two = []
            heading_event = None
            heading_fragment = None
        prior_fragment = fragment
        text = _SPACING.sub(r"\1", fragment["source_text"]).removeprefix("- ").strip()
        event, body = _source_event(text)
        inner_event, inner_body = _source_event(body)
        event, body = (inner_event, inner_body) if inner_event else (event, body)
        if event:
            heading_event = event if not body else None
            heading_fragment = fragment if heading_event else None
        if not _pending_fragment(fragment):
            continue
        gate = _dependent_gate(body, component, dictionary, units)
        action = gate[1] if gate else body
        conditions = [_component_gate(gate[0], gate[2], fragment)] if gate else []
        added = None
        if not component["passive"] and fragment["scope"] == "skill" and gate and (
            instruction := skill_form_instruction(action, event, fragment["source_text"], gate[0])
        ) and (target := skill_keys.get(catalog_name_key(instruction["replacement_name"]))) and target != component["source_component_key"]:
            instruction["replacement_component_key"] = target
            added = _dependent_fragment_effect(component, fragment, dictionary, event,
                                                ("Skill Replacement", "trigger_other_skill", "self", {}, [*conditions, instruction]), "transition")
        elif gate and len(previous_two) == 2 and all(len(group) == 1 for group in previous_two) and (match := _REPLACE_TWO.fullmatch(action)):
            added = _replace_dependent_pair(component, fragment, [group[0] for group in previous_two], rows, gate, match[1], dictionary)
        elif gate and (match := _TRADE_EFFECT.fullmatch(action)) and (
            source := gate[0].get("status_at_recipient")
        ) and (target := _source_resource(match[1], dictionary, digest, names, units)):
            if not event and fragment["source_text"].lstrip().startswith("-"):
                event = heading_event
            definition = dictionary.records[source["mechanic_id"]]
            conversion = {"condition_type": "status_conversion", "from_mechanic": definition["name"], "from_unit": source.get("unit"),
                          "mechanic": target[0]["name"], "to_unit": target[1], "amount": None,
                          "source_mechanic_id": source["mechanic_id"], "target_mechanic_id": target[0]["mechanic_id"],
                          "source_text": text, "value_transfer": None}
            added = event and _dependent_fragment_effect(component, fragment, dictionary, event, (definition["name"], "convert", "self", {},
                      [*conditions, conversion, {"condition_type": "application_timing", "source_text": "next turn"}]), "conversion")
            if added:
                fragment["partial_rule_coverage"] = True
                if heading_fragment:
                    heading_fragment.setdefault("context_for_effect_ids", []).append(added.effect_id)
        elif previous and _ABOVE_MENTION.search(body) and not fragment.get("effect_ids"):
            added = _resolve_above_action(component, fragment, previous, rows, body, event, gate, dictionary, units, names)
        if added:
            rows[added.effect_id] = added
            fragment["effect_ids"] = list(dict.fromkeys([*fragment.get("effect_ids", ()), added.effect_id]))
            fragment.pop("unresolved_reason", None)
            fragment.pop("unparsed_source_clauses", None)
    return _complete_nested_sources(component, list(rows.values()), dictionary, units, names, passive_body, application_axes, skill_keys)


_ABOVE_MENTION = re.compile(_ABOVE, re.I)


def _replace_dependent_pair(component, fragment, previous, rows, gate, action, dictionary):
    if any(effect.mechanics_verified or effect.effect_type != "modify_damage" or effect.recipient != "self"
           or any(c["condition_type"] in {"exclusive_branch", "source_condition_tree"} for c in effect.conditions)
           for effect in previous):
        return None
    bonuses = list(_extra_catalog_actions(action, fragment["scope"], contextual=True))
    if len(bonuses) != 1 or bonuses[0][1] != "modify_damage":
        return None
    name, operation, recipient, values, conditions = bonuses[0]
    base = {"condition_type": "exclusive_branch", "group_id": f"{fragment['fragment_id']}:replacement", "choice": "base"}
    anchor = {"condition_type": "source_action_replacement", "source_effect_ids": [effect.effect_id for effect in previous],
              "source_text": fragment["source_text"]}
    alternative = _dependent_fragment_effect(component, fragment, dictionary, "damage_resolution", (name, operation, recipient, values,
        [*conditions, _component_gate(gate[0], gate[2], fragment), {**base, "choice": "alternative"}, anchor]), "replace-two")
    if alternative:
        for effect in previous:
            rows[effect.effect_id] = replace(effect, trigger=effect.trigger or "damage_resolution", conditions=[
                *effect.conditions, _component_gate({"not": gate[0]}, gate[2], fragment), base], conditions_status="parsed_candidate")
    return alternative


def _resolve_above_action(component, fragment, previous, rows, body, event, gate, dictionary, units, names):
    digest = component["source_snapshot_sha256"]
    if any(not effect.trigger or effect.recipient == "unknown" for effect in previous):
        return None
    triggers = {effect.trigger for effect in previous}
    if len(triggers) != 1:
        return None
    timing = event or next(iter(triggers))
    action = gate[1] if gate else body
    if match := _FOLLOW_TREMOR.fullmatch(body):
        stock = _source_resource(match[2], dictionary, digest, names, units)
        if not stock or not stock[1] or not any(effect.mechanic == "Tremor Burst" for effect in previous):
            return None
        spend = {"resolved_resource_change": {"fact": "skill_resource_spend", "owner_fact": "skill_owner_id",
                 "execution_fact": "skill_execution_id", "minimum_amount": 1, "maximum_amount": int(match[1]) - 1,
                 "matches": {"resource_id": stock[0]["mechanic_id"], "unit": stock[1], "action": "consume", "event": "on_use"}}}
        dependency = _source_dependency("follow_up", previous, fragment, [spend])
        return _dependent_fragment_effect(component, fragment, dictionary, timing, ("Tremor Burst", "conditional_benefit", "self", {},
                    [dependency, {"condition_type": "tremor_event", "operation": "trigger_tremor_burst", "mechanic": "Tremor"}]), "follow-up")
    if (match := _REPEAT_ABOVE.fullmatch(body)) and fragment["coin_index"] is not None:
        stock = _source_resource(match[1], dictionary, digest, names, units)
        if not stock or not stock[1] or len({effect.recipient for effect in previous}) != 1:
            return None
        receipt = {"resolved_resource_change": {"fact": "skill_resource_spend", "owner_fact": "skill_owner_id",
                   "execution_fact": "skill_execution_id", "minimum_amount": 1,
                   "matches": {"resource_id": stock[0]["mechanic_id"], "unit": stock[1], "action": "consume",
                               "coin_index": fragment["coin_index"]}}}
        dependency = _source_dependency("repeat", previous, fragment, [receipt], additional_repeats=int(match[2]))
        return _dependent_fragment_effect(component, fragment, dictionary, timing, (previous[0].mechanic, "conditional_benefit",
                    previous[0].recipient, {}, [dependency]), "repeat")
    if (match := _CONSUME_AFTER.fullmatch(body)) and len(previous) == 1:
        stock = _source_resource(match[1], dictionary, digest, names, units)
        if not stock or not stock[1]:
            return None
        instruction = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "all",
                       "mechanic": stock[0]["name"], "unit": stock[1], "recipient": "self", "requested_amount": None,
                       "current_stock": None, "actual_spent": None, "source_text": body}
        timing = match[2].casefold().replace(" ", "_")
        return _dependent_fragment_effect(component, fragment, dictionary, timing, (stock[0]["name"], "consume", "self", {},
                    [_source_dependency("follow_up", previous, fragment), instruction]), "consume-all")
    if not gate or len(previous) != 1 or previous[0].mechanics_verified:
        return None
    parent, = previous
    if (match := _REPLACE_ABOVE.fullmatch(action)) and not any(c["condition_type"] == "exclusive_branch" for c in parent.conditions):
        bonuses = list(_extra_catalog_actions(match[1], fragment["scope"], contextual=True))
        if len(bonuses) != 1:
            return None
        name, operation, recipient, amounts, item_conditions = bonuses[0]
        if parent.effect_type != operation or parent.mechanic != name or parent.recipient != recipient:
            return None
        group = f"{parent.effect_id}:replacement"
        inherited = [c for c in parent.conditions if c["condition_type"] not in {"source_action_span", "source_scope"}]
        base = {"condition_type": "exclusive_branch", "group_id": group, "choice": "base"}
        alternative = {**base, "choice": "alternative"}
        anchor = {"condition_type": "source_action_replacement", "source_effect_id": parent.effect_id, "source_text": body}
        replacement = _dependent_fragment_effect(component, fragment, dictionary, timing, (name, operation, recipient, amounts,
                     [*inherited, *item_conditions, _component_gate(gate[0], gate[2], fragment), alternative, anchor]), "replacement")
        if replacement:
            rows[parent.effect_id] = replace(parent, conditions=[*parent.conditions,
                _component_gate({"not": gate[0]}, gate[2], fragment), base], conditions_status="parsed_candidate")
        return replacement
    match = _DOUBLE_ABOVE.fullmatch(action) or _BOOST_ABOVE.fullmatch(action)
    if match and normalized(match[1]) == normalized(parent.mechanic or ""):
        unit = parent.other_value_unit or ("potency" if parent.potency_delta is not None else "count" if parent.count_delta is not None else None)
        if unit:
            factor = [100 + int(match[2]), 100] if match.lastindex == 2 else [2, 1]
            rule = _source_dependency("scale_amount", previous, fragment, [gate[0]], factor=factor, unit=unit)
            rows[parent.effect_id] = replace(parent, conditions=[*parent.conditions, rule], conditions_status="parsed_candidate")
            fragment["context_for_effect_ids"] = [parent.effect_id]
            fragment.pop("unresolved_reason", None)
            fragment.pop("unparsed_source_clauses", None)
    return None


_FRONT_ALLY = re.compile(r"To (.+?),\s*((?:apply|give|grant|inflict) .+)", re.I)
_CONDITIONED_PROTECTION = re.compile(r"Gain (\+?\d+ .+?) if (?:this|the) unit is targeted by (\d+) or more skills\.?$", re.I)
_START_GAIN = re.compile(r"(.+?) at the start of the combat phase\.?$", re.I)
_NEGATIVE_DAMAGE = re.compile(r"Deal \+(\d+)% damage for every negative status effect on this unit\.?(?: \(Up to (\d+)%\))", re.I)
_RANKED_CLASH = re.compile(r"(.+?) gains? \+(\d+) Clash Power in a clash\.?$", re.I)
_CHARGE_BURST_ACTOR = re.compile(r"Among allies that have Charge or Unique Charge, when (.+?) triggers Tremor Burst "
                                 r"using its Base Skills, increase the Stagger Threshold raise by \+(\d+(?:\.\d+)?)%", re.I)
_FACTION_PRIORITY = re.compile(r'Prioriti[sz](?:e|es) "([^"]+)" (?:allies|Identities)(?:[; ,]+(?:selected in descending order of current HP|\(in Deployment Order\)))?\.?', re.I)
_ALLY_HP_RANK = re.compile(r"Selected in descending order of current HP among allies that have (\d+)\+% HP|"
                           r"Selected in descending order of current HP among allies that have (\d+)%\+ HP", re.I)
_ALLY_HP_SPEND = re.compile(r'Consume (\d+)% HP on (\d+) other allies|Consume HP on (all other "[^"]+" allies) '
                            r'equal to (\d+)% of their respective current HP(?: to apply (\d+ .+) on them)?', re.I)
_RESONANCE_LEVEL = re.compile(r"This Skill gains (?:1 Offense Level by )?\(highest (A-Reson\.|Reson\.)\s*/\s*(\d+)\)"
                               r"(?: Offense Level)? \(max (\d+)(, rounded down)?\)", re.I)
_STOCK_GAIN = re.compile(r"(?:At Combat Start, )?Gain (.+?) equal to (.+?) on self \(max (\d+)\)\.?$", re.I)
_BEARER_HP_GAIN = re.compile(r"At (less than|at least) (\d+)% HP,\s*(gain .+) at the start of the combat phase\.?$", re.I)
_DEFEAT_DAMAGE = re.compile(r"Deal and take \+(\d+)% damage for each enemy this unit defeated last turn\.?$", re.I)
_RECIPIENT_SPEND_HEAL = re.compile(r'(.+?) each heal HP equal to \(the sum of Charge Count and [\'"]Unique Charge\s*[\'"] '
                                  r'consumed by each of their own Attack Skills this turn, respectively\) \(max (\d+)\)\.?$', re.I)
_SPENT_DAMAGE = re.compile(r'(?:Consume|Spend) up to (\d+) (.+?)(?: on self)? and deal \+'
                           r'(\d+(?:\.\d+)?)% damage for every (.+?) consumed \(max (\d+)%\)\.?$', re.I)
_RANDOM_BUFF = re.compile(r"After winning a clash with the leftmost skill on the Dashboard,\s*"
                           r"apply (\d+) (.+?) or (.+?) to a random ally next turn\.?$", re.I)
_STOCK_GAIN_HEADING = re.compile(r"Gain (.+?) based on the following conditions \((\d+) per turn\):", re.I)
_MEMBER_STACKS = re.compile(r'Gain (\d+) Stacks? for every other "([^"]+)" allied Identit(?:y|ies) on the field\.?$', re.I)


def _pick_nested_actions(body, event, fragment, component, dictionary, units, names):
    from src.mechanics.resource_rules import restrict_recipient_selection, source_ally_selection

    context = []
    if (match := _FRONT_ALLY.fullmatch(body)) and (selector := _whole_ally_selection(match[1])):
        body = f"{match[2].rstrip('.')} to {selector['source_fragment']}"
    elif event is None and (match := _BEARER_HP_GAIN.fullmatch(body)) and (component["passive"] or {}).get("role") in {"combat", "ego"}:
        op = "lt" if match[1].casefold() == "less than" else "ge"
        context.append(_component_gate({"fact": "self_hp_percent", "op": op, "value": int(match[2])}, match[0], fragment))
        event, body = "combat_start", match[3]
    elif event and (match := _CONDITIONED_PROTECTION.fullmatch(body)):
        body = f"Gain {match[1]}"
        context.append(_component_gate({"fact": "skills_targeting_self", "op": "ge", "value": int(match[2])}, match[0], fragment))
    elif event is None and (match := _START_GAIN.fullmatch(body)):
        gate = _component_clause(match[1], dictionary, component["source_snapshot_sha256"], units)
        if not gate or not re.match(r"gain\b", gate[1], re.I):
            return []
        event, body = "combat_start", gate[1]
        context.append(_component_gate(gate[0], gate[2], fragment))
    elif (match := _RANKED_CLASH.fullmatch(body)) and (selector := _whole_ally_selection(match[1])):
        return [("clash", ("Clash Power", "modify_power", "ally", {"other_value": int(match[2]), "other_value_unit": "clash_power"},
                            [{"condition_type": "recipient_selection", "selection": selector}]))]
    elif match := _NEGATIVE_DAMAGE.fullmatch(body):
        scale = {"condition_type": "parameter_scaling", "step": 1, "bonus_per_step": int(match[1]), "max_bonus": int(match[2]),
                 "output_unit": "damage_percent", "source_excerpt": body,
                 "operands": [{"parameter": "negative_status_count", "unit": "status", "recipient": "self"}]}
        return [("damage_resolution", ("Damage", "modify_damage", "self", {"other_value_unit": "damage_percent"}, [scale]))]
    elif match := _DEFEAT_DAMAGE.fullmatch(body):
        scale = {"condition_type": "parameter_scaling", "step": 1, "bonus_per_step": int(match[1]),
                 "output_unit": "damage_percent", "source_excerpt": body,
                 "operands": [{"parameter": "enemies_defeated_last_turn", "unit": "enemy", "recipient": "self"}]}
        return [("damage_resolution", ("Damage", "modify_damage", "self", {"other_value_unit": "damage_percent"},
                 [scale, {"condition_type": "damage_direction", "direction": direction}])) for direction in ("dealt", "received")]
    elif event and (match := _RESONANCE_LEVEL.fullmatch(body)):
        scale = {"condition_type": "parameter_scaling", "step": int(match[2]), "bonus_per_step": 1, "max_bonus": int(match[3]),
                 "output_unit": "level", "source_excerpt": body, "scope": "this_skill", "rounding": "down" if match[4] else None,
                 "operands": [{"parameter": "resonance", "mode": "absolute_res" if match[1].lower().startswith("a-") else "res",
                               "selection": "highest", "unit": "skill", "recipient": "self"}]}
        return [(event, ("Offense Level", "modify_power", "self", {"other_value_unit": "level"}, [scale]))]
    elif (match := _STOCK_GAIN.fullmatch(body)) and (event or body.casefold().startswith("at combat start")):
        digest = component["source_snapshot_sha256"]
        output = _source_resource(match[1], dictionary, digest, names, units)
        stock = _source_resource(match[2], dictionary, digest, names, units)
        if not output or not stock or not output[1] or not stock[1]:
            return []
        scale = {"condition_type": "parameter_scaling", "step": 1, "bonus_per_step": 1, "max_bonus": int(match[3]),
                 "output_unit": output[1], "source_excerpt": body,
                 "operands": [{"parameter": "status", "mechanic": stock[0]["name"], "unit": stock[1], "recipient": "self"}]}
        return [(event or "combat_start", (output[0]["name"], "gain", "self", {"other_value_unit": output[1]}, [scale]))]
    elif (match := _CHARGE_BURST_ACTOR.fullmatch(body)) and (selector := _whole_ally_selection(match[1])):
        gate = {"any": [{"fact": "status_ids", "op": "contains", "value": "status:Charge"},
                        {"fact": "has_unique_charge", "value": True}]}
        actor = restrict_recipient_selection(selector, gate, match[0])
        return [("tremor_burst", ("Tremor Burst", "conditional_benefit", "target", {"other_value": float(match[2]),
                  "other_value_unit": "stagger_threshold_raise_percent"}, [
                  {"condition_type": "actor_selection", "selection": actor},
                  {"condition_type": "tremor_event", "mechanic": "Tremor", "operation": "scale_stagger_threshold_raise"},
                  {"condition_type": "source_skill_filter", "skill_kind": "base_skill"}]))]
    elif event == "turn_end" and (match := _RECIPIENT_SPEND_HEAL.fullmatch(body)) and (selector := _whole_ally_selection(match[1])):
        charge = dictionary.resolve("Charge")
        stacks = [[charge["mechanic_id"], "count"]] if charge else []
        digest = component["source_snapshot_sha256"]
        for definition in dictionary.records.values():
            if (digest, definition["mechanic_id"]) in dictionary.conflicts or not any(
                isinstance(link, dict) and link.get("relation") == "unique_variant" and link.get("mechanic_id") == "status:Charge"
                for link in definition.get("related", ())
            ):
                continue
            axes = definition["units"]
            if "count" in axes or len(axes) == 1 and axes[0] in {"stack", "value"}:
                stacks.append([definition["mechanic_id"], "count" if "count" in axes else axes[0]])
        rule = {"condition_type": "dependent_action", "operation": "sum_spend", "measurement": "actual_spent",
                "period": "turn", "skill_kind": "attack", "accepted_stocks": sorted(stacks), "maximum": int(match[2]),
                "output_unit": "hp", "source_text": body, "fragment_id": fragment["fragment_id"]}
        return [(event, ("HP", "heal", "ally", {"other_value_unit": "hp"},
                 [{"condition_type": "recipient_selection", "selection": selector}, rule]))]
    elif event and (match := _SPENT_DAMAGE.fullmatch(body)):
        digest = component["source_snapshot_sha256"]
        paid = _source_resource(match[2], dictionary, digest, names, units)
        operand = _source_resource(match[4], dictionary, digest, names, units)
        if not paid or not operand or paid != operand or not paid[1]:
            return []
        resource, axis = paid
        limit = int(match[1])
        spend = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "up_to", "max_spend": limit,
                 "requested_amount": None, "current_stock": None, "actual_spent": None, "mechanic": resource["name"],
                 "unit": axis, "recipient": "self", "source_text": body}
        gain = {"condition_type": "parameter_scaling", "operands": [
                    {"parameter": "resource_spent", "mechanic": resource["name"], "measurement": "actual_spent",
                     "unit": axis, "recipient": "self", "linked_spend": True, "actual_spent": None}],
                "step": 1, "bonus_per_step": float(match[3]), "max_bonus": int(match[5]), "output_unit": "damage_percent",
                "source_excerpt": body}
        receipt = {"resolved_resource_change": {"fact": "source_resource_spend", "execution_fact": "skill_execution_id",
                   "owner_fact": "skill_owner_id", "minimum_amount": 1, "maximum_amount": limit,
                   "matches": {"resource_id": resource["mechanic_id"], "unit": axis, "action": "consume", "event": event,
                               "source_fragment_id": fragment["fragment_id"],
                               **({"coin_index": fragment["coin_index"]} if fragment["coin_index"] is not None else {})}}}
        return [(event, (resource["name"], "consume", "self", {"other_value_unit": axis}, [spend])),
                (event, ("Damage", "modify_damage", "self", {"other_value_unit": "damage_percent"},
                 [gain, spend, _component_gate(receipt, body, fragment)]))]
    elif match := _RANDOM_BUFF.fullmatch(body):
        digest = component["source_snapshot_sha256"]
        options = [_source_resource(match[2], dictionary, digest, names, units),
                   _source_resource(match[3], dictionary, digest, names, units)]
        if not all(stock and stock[1] for stock in options) or options[0][0]["mechanic_id"] == options[1][0]["mechanic_id"]:
            return []
        effects = []
        for definition, axis in options:
            receiver = {"scope": "ally", "bearer": "include", "limit": 1, "random": True, "source_fragment": "a random ally"}
            group = {"condition_type": "exclusive_branch", "group_id": f"{fragment['fragment_id']}:random-buff",
                     "choice": definition["mechanic_id"]}
            gate = {"all": [{"fact": "is_leftmost_dashboard_skill", "value": True},
                            {"fact": "selected_mechanic_id", "value": definition["mechanic_id"]}]}
            values = {f"{axis}_delta": int(match[1])} if axis in {"count", "potency"} else {
                "other_value": int(match[1]), "other_value_unit": axis}
            effects.append(("clash_win", (definition["name"], "apply", "ally", values, [
                {"condition_type": "recipient_selection", "selection": receiver}, group, _component_gate(gate, body, fragment),
                {"condition_type": "application_timing", "source_text": "next turn"}])))
        return effects
    elif event and (match := _ALLY_HP_SPEND.fullmatch(body)):
        simple = bool(match[1])
        selector = {"scope": "ally", "bearer": "exclude", "limit": int(match[2]), "source_fragment": body} if simple else (
            source_ally_selection(match[3].replace(' allies', ' allied Identities')))
        if not selector:
            return []
        selection = {"condition_type": "recipient_selection", "selection": selector}
        amount = int(match[1] or match[4])
        instruction = {"condition_type": "resource_spend", "measurement": "spending_instruction", "mode": "percent",
                       "mechanic": "HP", "unit": "hp_percent" if simple else "percent_current_hp", "requested_amount": amount,
                       "recipient": "ally", "actual_spent": None, "current_stock": None, "source_text": body}
        if simple:
            return [(event, ("HP", "consume", "ally", {"other_value": amount, "other_value_unit": instruction["unit"]}, [selection, instruction]))]
        if not match[5]:
            return [(event, ("HP", "consume", "ally", {"other_value": amount, "other_value_unit": instruction["unit"]}, [selection, instruction]))]
        # A coupled grant needs the actual per-recipient HP payment, so leave it for receipt-based processing.
        return []
    else:
        return []
    span = {"condition_type": "source_action_span", "scope": fragment["scope"], "coin_index": fragment["coin_index"],
            "fragment_id": fragment["fragment_id"], "source_text": fragment["source_text"]}
    return _source_action_branches(body, event, fragment, component, dictionary, units, names, [*context, span], deepen=True)


def _scheduled_skill_entry(component, fragment, body, event, dictionary, units, skill_keys):
    from src.data_import.limbusdeck_parser import catalog_name_key

    if event != "turn_end" or not component["passive"]:
        return None
    before, separator, action = body.rpartition(", ")
    if not separator or not (match := _SCHEDULE_SLOT.fullmatch(action)):
        return None
    name = match[2]
    target = skill_keys.get(catalog_name_key(name))
    premises = re.split(r",\s*(?:and )?(?=if\b)", before, flags=re.I)
    gates = [_dependent_gate(f"{premise}, {action}", component, dictionary, units) for premise in premises]
    if not target or not all(gates):
        return None
    instruction = {"condition_type": "skill_execution", "operation": "replace_skill", "trigger": "turn_start",
                   "source_scope": "passive", "form_transition": True, "selector": f"leftmost_slot_{match[1].lower()}_row",
                   "replacement_name": name, "replacement_component_key": target, "scheduled_at": "turn_end",
                   "schedule_condition_tree": {"all": [gate[0] for gate in gates]}, "source_text": body}
    return _dependent_fragment_effect(component, fragment, dictionary, "turn_start",
                ("Skill Replacement", "trigger_other_skill", "self", {}, [instruction]), "scheduled-transition")


def _complete_nested_sources(component, existing, dictionary, units, names, passive_body, application_axes, skill_keys):
    from src.mechanics.resource_rules import restrict_recipient_selection

    rows = {effect.effect_id: effect for effect in existing}
    previous = None
    last_actions = []
    accumulation = None
    original_ids = {fragment["fragment_id"]: tuple(fragment.get("effect_ids", ())) for fragment in component["fragments"]}
    handled, unhandled = defaultdict(set), defaultdict(list)
    for fragment, raw_text in _context_rows(component, passive_body, None):
        if raw_text is None:
            continue
        text = _CONTEXT_BULLET.sub("", raw_text)
        event, body = _source_event(text)
        key = fragment["fragment_id"]
        legacy = [rows[i] for i in original_ids[key] if rows[i].effect_type != "unknown"]
        adjacent = previous
        previous = fragment
        preceding, last_actions = last_actions, []
        if adjacent is not fragment:
            accumulation = None
        if component["sufficiently_structured"] and not _pending_fragment(fragment):
            continue
        if (heading := _STOCK_GAIN_HEADING.fullmatch(body)) and (
            stock := _source_resource(heading[1], dictionary, component["source_snapshot_sha256"], names, units)
        ) and stock[1] == "stack":
            accumulation = stock[0], int(heading[2]), body
            unhandled[key].append(raw_text)
            continue
        if accumulation and event and (clause := _MEMBER_STACKS.fullmatch(body)):
            definition, turn_cap, heading = accumulation
            scale = {"condition_type": "parameter_scaling", "step": 1, "bonus_per_step": int(clause[1]),
                     "output_unit": "stack", "source_excerpt": body, "operands": [{"parameter": "faction_count",
                     "faction": clause[2], "recipient": "ally", "exclude_bearer": True, "scope": "field", "unit": "unit"}]}
            cap = {"condition_type": "aggregate_resource_gain_limit", "amount": turn_cap, "period": "turn",
                   "resource_id": definition["mechanic_id"], "unit": "stack", "source_text": heading}
            candidate = _dependent_fragment_effect(component, {**fragment, "source_text": raw_text}, dictionary, event,
                        (definition["name"], "gain", "self", {"other_value_unit": "stack"}, [scale, cap]), "gain-by-ally-count")
            if candidate and candidate.effect_id not in rows:
                rows[candidate.effect_id] = candidate
                fragment["effect_ids"] = list(dict.fromkeys([*fragment.get("effect_ids", ()), candidate.effect_id]))
                handled[key].add(raw_text)
                last_actions = [candidate]
                continue
        if (scheduled := _scheduled_skill_entry(component, {**fragment, "source_text": raw_text}, body, event,
                                                dictionary, units, skill_keys)) and scheduled.effect_id not in rows:
            rows[scheduled.effect_id] = scheduled
            fragment["effect_ids"] = list(dict.fromkeys([*fragment.get("effect_ids", ()), scheduled.effect_id]))
            handled[key].add(raw_text)
            last_actions = [scheduled]
            continue
        if adjacent and adjacent["scope"] == fragment["scope"] and adjacent["coin_index"] == fragment["coin_index"] and (
            preceding and _ABOVE_MENTION.search(body) and not legacy
        ):
            gate = _dependent_gate(body, component, dictionary, units)
            if gate and (_DOUBLE_ABOVE.fullmatch(gate[1]) or _BOOST_ABOVE.fullmatch(gate[1])):
                candidate_fragment = {**fragment, "source_text": raw_text}
                _resolve_above_action(component, candidate_fragment, preceding, rows, body, event, gate, dictionary, units, names)
                if any(rule.get("fragment_id") == key and rule["condition_type"] == "dependent_action" and
                       rule.get("source_text") == raw_text for effect in preceding for rule in rows[effect.effect_id].conditions):
                    handled[key].add(raw_text)
                    continue
        faction = _FACTION_PRIORITY.fullmatch(body)
        hp = _ALLY_HP_RANK.fullmatch(body)
        if (faction or hp) and adjacent and adjacent is not fragment and (adjacent["scope"], adjacent["coin_index"]) == (
            fragment["scope"], fragment["coin_index"]
        ):
            updates = []
            for identifier in adjacent.get("effect_ids", ()):
                row = rows[identifier]
                selectors = [c for c in row.conditions if c["condition_type"] in {"recipient_selection", "actor_selection"}]
                if len(selectors) != 1 or row.mechanics_verified:
                    continue
                base, = selectors
                spec = base["selection"]
                if spec.get("scope") != "ally" or spec.get("include_selections"):
                    continue
                if faction:
                    priority = {"predicate": {"fact": "factions", "op": "contains", "value": faction[1]}, "direction": "desc"}
                    ranks = [{"field": "hp", "direction": "desc"}] if "descending" in body.casefold() else (
                        [{"field": "deployment_order", "direction": "asc"}] if "deployment order" in body.casefold() else spec.get("priorities", []))
                    spec = {**spec, "priorities": [priority, *ranks]}
                else:
                    spec = restrict_recipient_selection({**spec, "priorities": [{"field": "hp", "direction": "desc"}]},
                               {"recipient_hp_ratio": {"op": "ge", "percent": int(hp[1] or hp[2])}}, spec["source_fragment"])
                bound = {"condition_type": "source_selector_modifier", "source_text": raw_text, "fragment_id": key}
                conditions = [{**c, "selection": spec} if c is base else c for c in row.conditions]
                updates.append(replace(row, conditions=[*conditions, bound], conditions_status="parsed_candidate"))
            if updates and len(updates) == len(adjacent.get("effect_ids", ())):
                rows.update({row.effect_id: row for row in updates})
                fragment["context_for_effect_ids"] = [row.effect_id for row in updates]
                fragment.pop("unresolved_reason", None)
                fragment.pop("unparsed_source_clauses", None)
            continue
        if any(effect.mechanics_verified for effect in legacy):
            continue
        local = _pick_nested_actions(body, event, fragment, component, dictionary, units, names)
        candidates = [_dependent_fragment_effect(component, {**fragment, "source_text": raw_text}, dictionary, timing, fields,
                                                 f"nested:{index}") for index, (timing, fields) in enumerate(local)]
        if not candidates or not all(candidates):
            unhandled[key].append(raw_text)
            continue
        if legacy:
            if len(legacy) != 1:
                continue
            old, = legacy
            random_variants = len(candidates) > 1 and all(any(
                c["condition_type"] == "exclusive_branch" and c["group_id"].endswith(":random-buff") for c in candidate.conditions
            ) for candidate in candidates)
            if random_variants:
                same = [i for i, candidate in enumerate(candidates) if candidate.mechanic == old.mechanic]
                if len(same) != 1:
                    continue
                index, = same
                candidates[index] = replace(candidates[index], effect_id=old.effect_id, source_text=old.source_text)
            elif len(candidates) != 1:
                continue
        if legacy and len(candidates) == 1:
            candidate, = candidates
            old, = legacy
            protected = old.mechanic == candidate.mechanic == "Protection" and old.effect_type == "protect" and candidate.effect_type == "gain"
            status_count = old.mechanic == "negative_status_effects" and candidate.mechanic == "Damage" and old.effect_type == candidate.effect_type
            spend_heal = old.effect_type == candidate.effect_type == "heal" and any(
                condition["condition_type"] == "dependent_action" and condition["operation"] == "sum_spend"
                for condition in candidate.conditions)
            if not (protected or status_count or spend_heal or _contextual_action_match(old, candidate)):
                continue
            candidates = [replace(candidate, effect_id=old.effect_id, source_text=old.source_text)]
        for row in candidates:
            rows[row.effect_id] = _refine_existing_source_fields(row, dictionary, units, application_axes)
        last_actions = [rows[row.effect_id] for row in candidates]
        handled[key].add(raw_text)
        fragment["effect_ids"] = list(dict.fromkeys([*fragment.get("effect_ids", ()), *(row.effect_id for row in candidates)]))
        fragment.pop("unresolved_reason", None)
    for fragment in component["fragments"]:
        key = fragment["fragment_id"]
        if key in handled:
            if remaining := unhandled.get(key):
                fragment["unparsed_source_clauses"] = remaining
            else:
                fragment.pop("unparsed_source_clauses", None)
    return list(rows.values())


def complete_source_fragments(component, existing, dictionary, units, names, *, passive_body=None, deepen=False,
                              application_axes=None, passive_boundaries=None, contextual=False, dependent=False, skill_keys=None):
    """Refine the pinned rows and attach scoped actions to their original fragments."""
    from src.mechanics.skill_effect_candidates import source_condition_tree

    if dependent:
        return _complete_dependent_sources(component, existing, dictionary, units, names, skill_keys or {}, passive_body,
                                           application_axes)
    if contextual:
        return _contextual_source_actions(component, existing, dictionary, units, names, passive_body, passive_boundaries,
                                          application_axes)
    owner_context = deepen and (component["passive"] or {}).get("role") != "support"
    effects = {effect.effect_id: _refine_existing_source_fields(effect, dictionary, units, application_axes,
                                                                owner_context=owner_context) for effect in existing}
    attached = defaultdict(list)
    for fragment in component["fragments"]:
        for effect_id in fragment.get("effect_ids", ()):
            attached[fragment["fragment_id"]].append(effects[effect_id])
    parent_gate = parent_event = parent_scope = None
    linked_context = defaultdict(set)
    for fragment in component["fragments"]:
        raw_text = fragment["source_text"]
        if passive_body and normalized(raw_text).endswith(normalized(passive_body)):
            raw_text = passive_body
        text = _SPACING.sub(r"\1", raw_text).strip()
        scope = fragment["scope"], fragment["coin_index"]
        if scope != parent_scope:
            parent_gate = parent_event = None
        parent_scope = scope
        bullet = _BULLET.match(text)
        if not bullet:
            parent_gate = None
        action_text = text[bullet.end():] if bullet else text
        event, body = _source_event(action_text)
        local_context = []
        if deepen and (prose := _deep_source_event(action_text, dictionary, component["source_snapshot_sha256"], units)):
            event, body, local_context = prose
        if event:
            parent_event = None
        fragment_id = fragment["fragment_id"]
        original_effects = attached[fragment_id]
        if not event and component["passive"]:
            # The existing selector extractor has already isolated the text after the requirement badges.
            tails = {row.source_text for row in original_effects if row.effect_type == "unknown" and
                     normalized(text).endswith(normalized(row.source_text)) and _source_event(row.source_text)[0]}
            if len(tails) == 1:
                event, body = _source_event(tails.pop())
        eligible = fragment.get("unresolved_reason") in RESIDUAL_ACTION_REASONS
        if eligible and body.endswith(":") and (tree := source_condition_tree(
            body[:-1], dictionary, component["source_snapshot_sha256"], units,
        )):
            parent_gate = {"condition_type": "source_condition_tree", "condition_tree": tree,
                           "source_text": fragment["source_text"], "fragment_ids": [fragment_id]}
        if eligible and event and (not body or parent_gate):
            parent_event = event, fragment_id, not body
            continue
        if not body or fragment["scope"] == "unknown" and not (deepen and event):
            continue
        inherited_event = parent_event if not event and (bullet or parent_event and parent_event[2]) else None
        event = event or (inherited_event[0] if inherited_event else None)
        if not (eligible or original_effects):
            continue
        if not event and not original_effects and component["passive"] and raw_text != passive_body:
            # A passive's resource gate is separate from the action's event.
            continue
        shared_context = [*local_context, *([parent_gate] if parent_gate and bullet else [])]
        if inherited_event:
            shared_context.append({"condition_type": "source_timing", "fragment_id": inherited_event[1]})
        peer_boundaries = passive_boundaries if not bullet and raw_text == passive_body else None
        if peer_boundaries:
            clauses = [_SPACING.sub(r"\1", line) for line in peer_boundaries["paragraphs"]]
        else:
            clauses = _passive_timed_clauses(action_text) if deepen and component["passive"] and not local_context else [action_text]
        branches = []
        unparsed = []
        for clause in clauses:
            clause_trigger, action = _source_event(clause) if len(clauses) > 1 else (event, body)
            context = [] if peer_boundaries else list(shared_context)
            if len(clauses) > 1:
                digest = component["source_snapshot_sha256"]
                if prose := _deep_source_event(clause, dictionary, digest, units):
                    clause_trigger, action, scoped = prose
                    context.extend(scoped)
                context.append({"condition_type": "source_action_span", "source_text": clause, "fragment_id": fragment_id,
                                **({"boundary_source": peer_boundaries["source"], "source_passive_id": peer_boundaries["source_passive_id"]}
                                   if peer_boundaries else {})})
            local = _source_action_branches(action, clause_trigger, fragment, component, dictionary, units, names,
                                            context, deepen=deepen)
            if local:
                branches.extend(local)
            else:
                unparsed.append(clause)
        if not branches:
            if inherited_event:
                parent_event = None
            continue
        if _INLINE_ELSE.search(body) and original_effects:
            # Replacing a previously attributed action requires identifying its branch first.
            continue
        if unparsed:
            fragment["unparsed_source_clauses"] = unparsed
        for index, (trigger, fields) in enumerate(branches):
            candidate, = tuple(_direct_catalog_effect(
                component, fragment, dictionary, set(), trigger, fields, f"{'deep' if deepen else 'semantic'}:{index}",
            )) or (None,)
            if candidate is None:
                continue
            if deepen:
                candidate = _refine_existing_source_fields(candidate, dictionary, units, application_axes)
            separate_action = sum(row[1][:3] == fields[:3] for row in branches) == 1
            definition = dictionary.resolve(candidate.mechanic, candidate.source_snapshot_sha256)
            compatible_types = {candidate.effect_type, "unknown"}
            if deepen and candidate.effect_type in {"apply", "gain"}:
                compatible_types.update({"modify_power", "protect"})
            matches = [row for row in original_effects if (
                dictionary.resolve(row.mechanic, row.source_snapshot_sha256) or {}
            ).get("mechanic_id", row.mechanic) == (definition or {}).get("mechanic_id", candidate.mechanic)
                and row.effect_type in compatible_types]
            if deepen and len(matches) > 1:
                compatible = [row for row in matches if row.trigger in (candidate.trigger, None)
                              and row.recipient in (candidate.recipient, "unknown")]
                if compatible:
                    matches = compatible
            if not matches and candidate.effect_type == "conditional_benefit" and any(
                c["condition_type"] == "resource_spend" for c in candidate.conditions
            ):
                matches = [row for row in original_effects if row.effect_type in {"modify_power", "modify_damage", "conditional_benefit"}
                           and (row.other_value, row.other_value_unit) == (candidate.other_value, candidate.other_value_unit)]
            if not matches and len(branches) == 1:
                matches = [row for row in original_effects if row.effect_type == "unknown" and row.mechanic is None
                           and row.recipient == candidate.recipient and any(
                               old.get("condition_type") == "recipient_selection"
                               and new.get("condition_type") == "recipient_selection"
                               and old["selection"] == new["selection"] for old in row.conditions for new in candidate.conditions
                           )]
            if len(matches) > 1:
                exact = [row for row in matches if row.effect_type == candidate.effect_type and
                         (row.potency_delta, row.count_delta, row.other_value, row.other_value_unit) ==
                         (candidate.potency_delta, candidate.count_delta, candidate.other_value, candidate.other_value_unit)]
                matches = exact
            if len(matches) == 1:
                row = effects[matches[0].effect_id]
                if row.mechanics_verified or row.effect_id.startswith(("execution-", "resource-action-")):
                    continue
                updates = _merge_source_action(row, candidate, separate_action, deepen=deepen)
                if not updates:
                    continue
                effect = replace(row, **updates)
            elif not matches and eligible and not any(
                row.effect_type == candidate.effect_type and row.mechanic == candidate.mechanic
                and normalized(_SPACING.sub(r"\1", row.source_text)) == normalized(text)
                for row in existing
            ):
                effect = refine_component_effect(candidate, component, fragment, dictionary, {})
            else:
                continue
            effects[effect.effect_id] = effect
            if effect.effect_id not in fragment.setdefault("effect_ids", []):
                fragment["effect_ids"].append(effect.effect_id)
            for condition in candidate.conditions:
                if condition.get("condition_type") in {"source_condition_tree", "source_timing"}:
                    for parent in condition.get("fragment_ids") or [condition.get("fragment_id")]:
                        if parent and parent != fragment_id:
                            linked_context[parent].add(effect.effect_id)
    for fragment in component["fragments"]:
        if linked := linked_context.get(fragment["fragment_id"]):
            fragment["context_for_effect_ids"] = sorted(linked | set(fragment.get("context_for_effect_ids", ())))
    return list(effects.values())


def _refine_existing_source_fields(effect, dictionary, units, application_axes=None, *, owner_context=False):
    from src.mechanics.skill_effect_candidates import COIN_BOUNDARY

    if effect.mechanics_verified:
        return effect
    values, conditions = {}, list(effect.conditions)
    event, body = _source_event(COIN_BOUNDARY.sub("", _SPACING.sub(r"\1", effect.source_text)).strip())
    if effect.trigger is None:
        if event or _CRITICAL_TIMING.fullmatch(body):
            values["trigger"] = event or "on_crit"
    if effect.recipient == "unknown" and effect.effect_type == "resource_change" and effect.mechanic == "SP":
        if event and (scheduled := _SCHEDULED_SP_LOSS.fullmatch(body)):
            values.update(recipient="self", other_value=-int(scheduled[2]), other_value_unit="sp")
            conditions.append({"condition_type": "repeating_source_action", "duration_turns": int(scheduled[1]),
                               "tick_event": scheduled[3].lower().replace(" ", "_"), "source_text": body})
    if effect.recipient == "unknown" and effect.effect_type == "heal":
        local_heal = re.split(r",\s*(?=heal\b)", body, flags=re.I)[-1] if re.match(r"^(?:If|When|At)\b", body, re.I) else body
        if (heal := _SELF_HEAL.fullmatch(local_heal)) and effect.mechanic == heal[3].upper() and (
            not heal[2] or heal[3].casefold() == "hp"
        ) and effect.other_value in (None, int(heal[1])):
            values.update(recipient="self", other_value=int(heal[1]),
                          other_value_unit=heal[3].casefold() + ("_percent" if heal[2] else ""))
    if owner_context and event and effect.recipient == "unknown" and (owner := _OWNER_ACTION.fullmatch(body)):
        verb, instruction = owner["verb"].casefold(), owner["body"]
        prefix = re.match(r"(?:by\s+)?[+]?\d+(?:\.\d+)?%?\s+([^.;,:()]+)", instruction)
        effect_type_ok = (verb in {"heal", "restore"} and effect.effect_type == "heal" or
                          verb in {"consume", "lose"} and effect.effect_type in {"consume", "resource_change"} or
                          verb == "gain" and effect.effect_type in {"gain", "modify_power", "protect"})
        token = re.escape(effect.mechanic or "")
        if (effect_type_ok and token and prefix and re.match(rf"{token}\b", prefix[1], re.I)
                and not re.search(r"\b(?:all(?:y|ies)|target(?:s)?|enemy|enemies|unit(?:s)?|to|for)\b",
                                  prefix[1][len(effect.mechanic):], re.I)):
            values["recipient"] = "self"
            conditions.append({"condition_type": "source_recipient_evidence", "source_text": owner[0],
                               "basis": "source_bearer_imperative"})
    definition = dictionary.resolve(effect.mechanic, effect.source_snapshot_sha256)
    if not definition or (effect.source_snapshot_sha256, definition["mechanic_id"]) in dictionary.conflicts:
        if conditions != effect.conditions:
            values.update(conditions=conditions, conditions_status="parsed_candidate")
        return replace(effect, **values) if values else effect
    if effect.other_value_unit == "source_value" and effect.effect_type in {"gain", "apply"}:
        own_unit = units.get(definition["name"])
        if definition["mechanic_id"] == "status:Aggro" and "Aggro values" in (definition["source_text"] or ""):
            own_unit = {"unit": "value", "basis": "glossary_own_dimension", **definition["source"]}
        if own_unit:
            values["other_value_unit"] = own_unit["unit"]
            conditions.append({"condition_type": "source_unit_evidence", **own_unit})
        elif application_axes and (examples := application_axes.get(definition["name"].casefold())) and type(effect.other_value) is int:
            verb = "gain" if effect.effect_type == "gain" else "(?:inflict|apply)"
            label = re.escape(definition["name"])
            literal = re.findall(rf"\b{verb}\s+{effect.other_value}\s+{label}\b(?!\s+(?:Count|Potency|Stack)|\s*[-–—])", body, re.I)
            if len(literal) == 1 and effect.potency_delta is None and effect.count_delta is None:
                values.update(potency_delta=effect.other_value, other_value=None, other_value_unit=None)
                conditions.append({"condition_type": "source_unit_evidence", "unit": "potency",
                                   "basis": "paired_explicit_count_application", "control": examples[0]})
    if conditions != effect.conditions:
        values.update(conditions=conditions, conditions_status="parsed_candidate")
    return replace(effect, **values) if values else effect


def _merge_source_action(row, candidate, single, *, deepen=False):
    if not single or row.trigger not in (None, candidate.trigger) and candidate.trigger:
        return {}
    if row.recipient not in ("unknown", candidate.recipient):
        return {}
    if any(getattr(row, key) is not None and getattr(candidate, key) is not None
           and getattr(row, key) != getattr(candidate, key) for key in ("potency_delta", "count_delta", "other_value")):
        return {}
    updates = {}
    if row.effect_type == "unknown":
        if any(value is not None for value in (row.potency_delta, row.count_delta, row.other_value)):
            return {}
        updates.update(effect_type=candidate.effect_type, mechanic=candidate.mechanic)
    elif deepen and row.effect_type in {"modify_power", "protect"} and candidate.effect_type in {"gain", "apply"}:
        if (row.potency_delta, row.count_delta) != (None, None) or row.other_value not in (
            None, candidate.other_value, candidate.potency_delta, candidate.count_delta,
        ):
            return {}
        updates.update(effect_type=candidate.effect_type, mechanic=candidate.mechanic,
                       potency_delta=candidate.potency_delta, count_delta=candidate.count_delta,
                       other_value=candidate.other_value, other_value_unit=candidate.other_value_unit)
    if row.recipient == "unknown":
        updates["recipient"] = candidate.recipient
    if not row.trigger and candidate.trigger:
        updates["trigger"] = candidate.trigger
    if row.other_value_unit in (None, "source_value") and candidate.other_value_unit not in (None, "source_value"):
        if row.other_value in (None, candidate.other_value) and row.potency_delta is None and row.count_delta is None:
            updates.update(other_value=candidate.other_value, other_value_unit=candidate.other_value_unit)
    if row.other_value_unit in (None, "source_value") and row.potency_delta is None and row.count_delta is None:
        for field in ("potency_delta", "count_delta"):
            if (value := getattr(candidate, field)) is not None and row.other_value in (None, value):
                updates.update({field: value, "other_value": None, "other_value_unit": None})
    if candidate.recipient_selector and not row.recipient_selector:
        updates["recipient_selector"] = candidate.recipient_selector
    admissible = {"source_condition_tree", "source_timing", "activation_limit", "duration", "recipient_selection", "skill_execution",
                  "resource_spend", "source_skill_filter", "actor_selection", "source_action_span"}
    conditions = [condition for condition in candidate.conditions if condition not in row.conditions and (
        row.effect_type == "unknown" or condition["condition_type"] in admissible
    ) and (condition["condition_type"] != "resource_spend" or not any(
        old["condition_type"] == "resource_spend" for old in row.conditions
    ))]
    if conditions:
        updates.update(conditions=[*row.conditions, *conditions], conditions_status="parsed_candidate")
    return updates


def attach_component_rules(component, effects, dictionary):
    """Expose supported rules bound to this component and exact source snapshot."""
    effects = {row.effect_id: row for row in effects}
    digest = component["source_snapshot_sha256"]
    recipients = {"bearer": "self", "self": "self", "target": "target", "selected_allies": "ally", "all_allies": "all_allies"}
    operations = {"set_value": "resource_change", "generate": "gain", "grant_status": "apply", "apply": "apply",
                  "request_spend": "consume", "convert_status": "convert", "describe_conversion_stock": "convert",
                  "amplify_status_application": "amplify_application"}
    for definition_id in component["component_rule_ids"]:
        definition = dictionary.records[definition_id]
        for rule in definition["rules"]:
            source = rule.get("source", {})
            operation, recipient = operations.get(rule["action"]), recipients.get(rule.get("recipient"))
            if (not operation or not recipient or not rule.get("clause_complete") or not rule.get("implementation")
                    or source.get("source_component_key") != component["source_component_key"] or source.get("sha256") != digest):
                continue
            excerpt = normalized(rule["source_text"])
            fragments = [part for part in component["fragments"] if excerpt and excerpt in normalized(part["source_text"])]
            if len(fragments) != 1:
                continue
            [part] = fragments
            status_id = rule.get("mechanic_id", definition_id)
            if status_id not in dictionary.records or (digest, status_id) in dictionary.conflicts:
                continue
            label = dictionary.records[status_id]["name"]
            rule_condition = {"condition_type": "component_mechanic_rule", "operation": rule["action"], "mechanic": status_id,
                              "definition_id": definition_id, "event": rule.get("event"), "source": source,
                              "source_text": rule["source_text"], "runtime_inputs": rule.get("runtime_inputs", []),
                              "blocked_fields": rule.get("blocked_fields", []), "implementation": rule["implementation"]}
            conditions = [rule_condition]
            if tree := rule.get("condition_tree"):
                conditions.append({"condition_type": "source_condition_tree", "condition_tree": tree,
                                   "fragment_ids": [part["fragment_id"]], "source_text": rule["source_text"]})
            if selector := rule.get("recipient_selection"):
                conditions.append({"condition_type": "recipient_selection", "selection": selector})
            if limit := rule.get("limit"):
                conditions.append({"condition_type": "activation_limit", "count": limit, "period": rule.get("limit_period")})
            if output := rule.get("output_id"):
                rule_condition.update(output_id=output, conversion_stock=rule.get("conversion_stock"))
            amount, unit = rule.get("amount"), rule.get("unit")
            if unit in {"count", "potency"} and operation in {"gain", "apply"} and type(amount) is int:
                values = {f"{unit}_delta": amount}
            else:
                values = {"other_value": amount, "other_value_unit": unit}
            trigger = rule.get("event")
            compatible_recipients = {recipient, "unknown"}
            if recipient == "target":
                compatible_recipients.add("enemy")
            matching = [effects[key] for key in part.get("effect_ids", ()) if key in effects and
                        effects[key].mechanic == label and effects[key].effect_type in {operation, "unknown"} and
                        effects[key].recipient in compatible_recipients]
            if matching:
                if (len(matching) == 1 and (row := matching[0]).effect_type == operation and not row.mechanics_verified
                        and excerpt in normalized(row.source_text)):
                    number = row.potency_delta if unit == "potency" and row.potency_delta is not None else (
                        row.count_delta if unit == "count" and row.count_delta is not None else row.other_value)
                    if number == amount and (row.trigger is None or row.trigger == trigger) and rule_condition not in row.conditions:
                        effects[row.effect_id] = replace(row, conditions=[*row.conditions, rule_condition], conditions_status="parsed_candidate")
                continue
            scoped = {**part, "source_text": rule["source_text"]}
            candidates = _direct_catalog_effect(component, scoped, dictionary, set(), trigger,
                                                (status_id, operation, recipient, values, conditions), "registry-reuse")
            for candidate in candidates:
                effect = refine_component_effect(candidate, component, scoped, dictionary, {})
                if effect.effect_id not in effects:
                    effects[effect.effect_id] = effect
                    part.setdefault("effect_ids", []).append(effect.effect_id)
                    if excerpt != normalized(part["source_text"]) or rule.get("blocked_fields"):
                        part.setdefault("partial_rule_coverage", []).append(rule["source_text"])
    return list(effects.values())


def usable_component_number(component, field):
    conflict = component["numeric_conflicts"].get(field)
    return component["numbers"].get(field) is not None and (
        not conflict or bool(conflict.get("review"))
    )


def component_readiness(component, effects, entity, *, deepen=False):
    """Describe which downstream operations have the inputs they actually require."""
    profile = {}
    gate, numbers = component["passive"], component["numbers"]
    source_blockers = []
    if not component["source_text"]:
        source_blockers.append("source_text")
    if not component["target_standard_verified"]:
        source_blockers.append("target_standard")
    unresolved = component["readiness"]["uncovered_material_fragments"]

    def record(group, blockers=(), limits=(), runtime=()):
        blockers = sorted(set([*source_blockers, *blockers]))
        profile[group] = {"status": "blocked" if blockers else "conditional" if runtime or limits else "available",
                          "blockers": blockers, "precision_limits": list(limits), "runtime_inputs": list(runtime)}

    if not gate:
        level = component["numeric_applicability"]["level_kind"]
        fields = ("base_power", "coin_power", "coin_count", level)
        missing = [name for name in fields if not usable_component_number(component, name)]
        limits = []
        if not numbers["coin_kinds"] or None in numbers["coin_kinds"] or component["numeric_conflicts"].get("coin_kinds_by_ordinal"):
            limits.append("coin_kind_for_clash_loss")
        if component["numeric_applicability"]["attack_weight"] != "not_applicable" and (
            not usable_component_number(component, "attack_weight")
        ):
            limits.append("attack_weight_for_multiple_targets")
        if unresolved:
            limits.append("unresolved_conditional_modifiers")
        record("skill_power", missing, limits)
        if component["kind"] == "identity":
            record("sin_resources_and_ego", [] if numbers["sin"] else ["skill_sin_affinity"],
                   [], ["selected_skills"])
        else:
            fields = entity["fields"]
            mode = component["group"] if component["group"] in {"awakening", "corrosion"} else "awakening"
            blockers = [key for key in ("sin_resource_cost", f"{mode}_sp_cost") if fields.get(key) is None]
            limits = ["conditional_cost_adjustment"] if component.get("cost_adjustments") else []
            record("sin_resources_and_ego", blockers, limits, ["sin_stock", "current_sp", "selected_ego_mode"])
    elif gate["role"] in {"combat", "support"}:
        record(f"{gate['role']}_passive", [] if gate["mode"] else ["passive_activation_requirement"],
               ["unresolved_passive_actions"] if unresolved else [],
               {"owned": ["sin_stock"], "res": ["selected_skills"], "absolute_res": ["selected_skills"]}.get(gate["mode"], []))
    elif gate["role"] == "ego":
        record("sin_resources_and_ego", limits=["unresolved_passive_actions"] if unresolved else [],
               runtime=["ego_passives_active"])

    refs = component.get("effect_references", {})
    relevant = [effect for effect in effects if interaction_role(effect) in {
        "self_supply", "ally_grant", "status_application", "resource_consumer", "application_amplification",
        "stock_replenishment", "stock_initialization", "conversion", "count_maintenance",
    } or effect.effect_type in {"apply", "gain", "consume", "amplify_application", "gain_amplification", "modify_count"}
        or any(item.get("operation") == "scale_stagger_threshold_raise" and item["condition_type"] == "tremor_event"
               or item.get("operation") == "sum_spend" and item["condition_type"] == "dependent_action"
               for item in effect.conditions)]
    typed = [effect for effect in relevant if refs.get(effect.effect_id, {}).get("mechanic_definition_id")
             and refs[effect.effect_id]["definition_match_status"] != "definition_conflict"
             and effect.recipient != "unknown"]
    team_modifiers = [effect for effect in effects if deepen and effect.effect_type in {"modify_power", "modify_damage"}
                      and effect.recipient == "ally" and effect.other_value_unit and effect.other_value is not None
                      and refs.get(effect.effect_id, {}).get("mechanic_definition_id")
                      and any(c["condition_type"] == "recipient_selection" for c in effect.conditions)]
    if relevant or unresolved or team_modifiers:
        limits = ["unresolved_component_clauses"] if unresolved else []
        if any(row.other_value_unit == "source_value" or row.other_value is not None and not row.other_value_unit for row in typed):
            limits.append("unresolved_action_unit")
        if any(not row.trigger for row in typed):
            limits.append("unresolved_action_trigger")
        if any(any(c["condition_type"] == "source_recipient_evidence" for c in row.conditions) for row in typed):
            limits.append("partially_interpreted_action_context")
        if len(typed) < len(relevant):
            limits.append("unresolved_action_recipient_or_definition")
        if relevant or unresolved:
            record("status_resource_interactions", [] if typed else ["typed_action_with_mechanic_and_recipient"], limits,
                   ["applicable_event_and_state"] if typed else [])
        team_effects = [*typed, *team_modifiers]
        record("team_compatibility", [] if team_effects else ["attributable_mechanical_interaction"], limits,
               ["eligible_teammates_and_target_state"] if team_effects else [])
        for group in ("status_resource_interactions", "team_compatibility"):
            if group in profile:
                profile[group]["attributable_effect_ids"] = [row.effect_id for row in (team_effects if group == "team_compatibility" else typed)]
                profile[group]["unresolved_material_fragments"] = unresolved
    return profile


def critical_group_coverage(components):
    coverage = defaultdict(lambda: defaultdict(list))
    for component in components:
        for group, row in component.get("readiness", {}).get("critical_groups", {}).items():
            coverage[group][row["status"]].append(component["source_component_key"])
    return {group: dict(states) for group, states in coverage.items()}


def skill_relations(effects):
    for effect in effects:
        for condition in effect.conditions:
            if condition["condition_type"] != "skill_execution" or condition["operation"] not in {
                "replace_skill", "reuse_skill", "follow_up_skill",
            }:
                continue
            key = effect.source_component_key
            target = key if condition["operation"] == "reuse_skill" else condition.get("replacement_component_key")
            yield asdict(SkillRelation(key, target, condition["operation"], effect.trigger, effect.effect_id, condition))


def load_component_staging(path):
    """Read a pinned catalog run and refuse mismatched artifacts."""
    audit = json.loads((path / "audit.json").read_bytes())
    if audit.get("schema_version") != "catalog_components_v1":
        raise ValueError("Expected a complete component staging run")
    artifacts = {}
    for stem, filename, expected in (
        ("catalog", "catalog_components.json", audit["component_output_sha256"]),
        ("effects", "mechanic_effects.jsonl", audit["effect_output_sha256"]),
    ):
        raw = (path / filename).read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected:
            raise ValueError(f"Catalog staging provenance mismatch: {filename}")
        artifacts[stem] = json.loads(raw) if stem == "catalog" else [json.loads(line) for line in raw.splitlines()]
    return artifacts


def _staged_skill_forms(components, relations, context):
    pending = {key for key, component in components.items() if "alternative" in component["category"]}
    transitions = [row for row in relations if row["condition"].get("form_transition") and row["target_component_key"] in components]
    def passive_transition(row):
        return row["condition"].get("source_scope") == "passive" and (
            row["condition"].get("scheduled_at") or row["condition"].get("replace_owned_base_slot"))

    pending |= {row["target_component_key"] for row in transitions}
    pending |= {row["source_component_key"] for row in transitions if not passive_transition(row)}
    slots = {}
    selected, possible, excluded = set(), set(), set()
    for slot, facts in (context.get("skill_form_facts") or {}).items():
        current = facts.get("current_component_key")
        if current not in components or components[current].get("passive"):
            continue
        if facts.get("identity_id") != components[current]["identity_id"]:
            continue
        scoped = [row for row in transitions if not passive_transition(row)]
        scoped += [{**row, "source_component_key": current} for row in transitions if (
            components[row["source_component_key"]]["identity_id"] == facts["identity_id"]
            and passive_transition(row) and row["condition"]["selector"] == facts.get("slot_position")
            and (not row["condition"].get("replace_owned_base_slot") or components[current]["category"] == "skills")
            and components[row["source_component_key"]]["passive_activation"] != "inactive")]
        reachable = {current}
        while successors := {row["target_component_key"] for row in scoped if row["source_component_key"] in reachable} - reachable:
            reachable.update(successors)
        projection = project_skill_form(scoped, current, {**facts, "slot_id": slot})
        slots[slot] = {"current_component_key": current, **projection}
        if projection["selected_component_key"]:
            selected.add(projection["selected_component_key"])
        if projection["state"] == "unknown":
            possible.update(projection["candidate_component_keys"])
        excluded.update(reachable - set(projection["candidate_component_keys"]))
    states = {key: "available" if key in selected else "not_selected" if key in excluded and key not in possible else "unknown"
              for key in pending | selected}
    return states, slots


def staged_team_components(staging, roster, snapshots, assignments, context):
    owners = {("identity", slug): identity for slug, identity in roster.items()}
    digests = {("identity", slug): (snapshot.get("source_snapshot") or {}).get("sha256") for slug, snapshot in snapshots.items()}
    active = {member["sinner"].casefold(): member for member in roster.values() if member["role"] == "active"}
    for entry in assignments:
        record = entry["ego_record"]
        key = "ego", record["source_slug"]
        owners[key] = active[entry["sinner"].casefold()]
        digests[key] = record["parsed"]["source_html_sha256"]
    entities, components, included = [], {}, {}
    for entry in staging["catalog"]["entities"]:
        key = entry["kind"], entry["source_slug"]
        if key not in owners:
            continue
        if entry["source_snapshot_sha256"] != digests[key]:
            raise ValueError(f"Catalog staging source mismatch: {key[1]}")
        entities.append(entry)
    for entry in staging["catalog"]["components"]:
        key = entry["kind"], entry["source_slug"]
        owner = owners.get(key)
        if not owner:
            continue
        gate = entry.get("passive")
        if entry["kind"] == "identity" and (owner["role"] == "support" or gate):
            if not gate or gate["role"] != ("support" if owner["role"] == "support" else "combat"):
                continue
        component_key = entry["source_component_key"]
        included[component_key] = owner
        components[component_key] = {**entry, "identity_id": owner["id_code"],
                                     "passive_activation": passive_activation(gate, context, component_key) if gate else None}
    relations = [row for row in staging["catalog"]["skill_relations"] if row["source_component_key"] in included]
    forms_enabled = staging["catalog"].get("skill_transition_projection")
    forms, slots = _staged_skill_forms(components, relations, context or {}) if forms_enabled else ({}, {})
    for key, state in forms.items():
        components[key]["skill_form_status"] = state
    observations = []
    by_component = defaultdict(list)
    special_evidence = defaultdict(list)
    for row in staging["effects"]:
        key = row["source_component_key"]
        if key not in included:
            continue
        by_component[key].append(row["effect_id"])
        if any(item["condition_type"] == "source_duplicate_effect" for item in row["conditions"]):
            continue
        if not components[key]["eligible_for_target_interactions"] and not row["mechanics_verified"]:
            continue
        gates = [gate["condition_tree"] for gate in row["conditions"] if gate["condition_type"] == "source_condition_tree"]
        reference = components[key]["effect_references"][row["effect_id"]]
        unbound = any(fragment["fragment_id"] == reference["fragment_id"] and fragment.get("unresolved_exclusive_replacement")
                      for fragment in components[key]["fragments"])
        exclusive = unbound or any(item["condition_type"] == "exclusive_branch" for item in row["conditions"])
        branch_state = None
        facts = ((context or {}).get("source_condition_facts") or {}).get(key) or {}
        dependencies = [item for item in row["conditions"] if item["condition_type"] == "dependent_action"]
        dependent_state = None
        if dependencies:
            projections = [{"rule": rule, **project_dependent_operation(rule, facts)} for rule in dependencies]
            components[key].setdefault("dependent_action_projections", {})[row["effect_id"]] = projections
            gated = [item["state"] for item in projections if item["rule"]["operation"] not in {"scale_amount", "sum_spend"}]
            if gated:
                dependent_state = "not_met" if "not_met" in gated else "unknown" if "unknown" in gated else "met"
        if gates and not unbound:
            state = evaluate_status_condition({"all": gates}, facts)
            branch_state = {True: "met", False: "not_met", None: "unknown"}[state]
            components[key].setdefault("condition_projections", {})[row["effect_id"]] = {
                "state": branch_state, "condition_trees": gates,
                "effect_activation": "ineligible" if state is False else "unknown",
            }
        execution = row["effect_id"].startswith("execution-") or any(
            condition["condition_type"] == "skill_execution" for condition in row["conditions"]
        )
        if not execution and not row["effect_id"].startswith("resource-action-"):
            component = components[key]
            observations.append({"identity": included[key], "effect": MechanicEffect(**row),
                                 "component_name": component["name"],
                                 "passive_activation": component["passive_activation"],
                                 **({"source_condition_status": branch_state} if branch_state else {}),
                                 **({"branch_condition_status": branch_state or "unknown"} if exclusive else {}),
                                 **({"dependent_condition_status": dependent_state} if dependent_state else {}),
                                 **({"skill_form_status": forms[key]} if key in forms else {}),
                                 "interaction_role": reference["interaction_role"]})
        else:
            group = "resource_effects" if row["effect_id"].startswith("resource-action-") else "execution_effects"
            discard = [condition for condition in row["conditions"] if condition.get("operation") == "discard_skill"
                       and condition["condition_type"] == "skill_execution"]
            projections = [project_skill_discard(rule, {
                **facts, "owner_id": included[key]["id_code"], "source_component_key": key,
            }) for rule in discard]
            special_evidence[group].append({"effect": row, **components[key]["effect_references"][row["effect_id"]],
                                            "identity_id": included[key]["id_code"],
                                            "activation": "ineligible" if exclusive and branch_state == "not_met" else "unknown",
                                            **({"discard_projections": projections} if discard else {}),
                                            **({"branch_condition_status": branch_state or "unknown"} if exclusive else {})})
    readiness = critical_group_coverage(components.values())
    return observations, {"entities": entities, "components": [{**entry, "effect_ids": by_component[key]}
                                                               for key, entry in components.items()],
                          "skill_relations": relations, **special_evidence,
                          **({"skill_form_projections": slots} if forms_enabled else {}),
                          **({"critical_group_coverage": readiness} if readiness else {}),
                          **({"ego_costs": [{"source_slug": entry["source_slug"], "sin": entry["fields"].get("sin_resource_cost"),
                             "sp_by_mode": entry["field_reviews"].get("sp_cost_evidence"),
                             "overclock": entry["fields"].get("overclock_cost"), "payment_events_observed": None,
                             "conditional_adjustments": [{"source_component_key": part["source_component_key"], **rule}
                                 for part in components.values() if part["source_slug"] == entry["source_slug"]
                                 for rule in part.get("cost_adjustments", ())]}
                             for entry in entities if entry["kind"] == "ego"]}
                             if any("numerical_evidence" in entry for entry in entities) else {}),
                          "missing_entity_sources": [slug for kind, slug in sorted(owners) if not any(
                              row["source_slug"] == slug and row["kind"] == kind for row in entities)]}
