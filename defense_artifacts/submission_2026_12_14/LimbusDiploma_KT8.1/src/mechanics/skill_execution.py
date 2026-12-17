"""Source clauses that change the execution of a skill or an individual coin."""

import re
from dataclasses import dataclass
from itertools import groupby

from src.mechanics.resource_rules import assess_resource_instruction, evaluate_status_condition


EXECUTION_MENTION = re.compile(r"\b(?:Reuse (?:this|the final) (?:Coin|Skill)\b|Reuse -|activates? as\b|activate [^.;]+ instead|extra Coin\b|use ['\"][^'\"]+['\"] Skill\b)", re.I)
_ROW = re.compile(r"^\[([^\]]+)\]\s*(.+)$")
_COIN_REUSE = re.compile(r"(?:(?P<condition>(?:If|At|Consume|Spend) .+?)[, ]+)?Reuse (?P<selector>this|the final) Coin"
                         r"(?: (?P<once>once)| \((?P<limit>once|\d+ times) per Skill\))?\.?", re.I)
_SKILL_REUSE = re.compile(r"(?P<condition>If .+?),\s*Reuse this Skill once against a random target "
                          r"\(does not activate on Reuse\)\.?", re.I)
_REPLACE = re.compile(r'(?P<condition>At [^,]+?)\s*,?\s+activates? (?:as )?(?:"(?P<destination>[^\"]+)"|(?P<bare>[^",;.]+?)) instead'
                      r'(?: \((?P<limit>once) per turn\))?\.?', re.I)
_PREVENT_REPLACEMENT = re.compile(r"-?\s*(If this unit has [^,]+?)\s*,\s*the effect above does not activate\.?", re.I)
_ADD = re.compile(r"(?P<condition>At [^,]+)\s*,\s*this Skill gains an extra Coin (?P<index>[1-9]\d*) as an Unbreakable Coin\.?", re.I)
_EXPLICIT_THRESHOLD = re.compile(r"At (\d+)(\+)? ([^,()]+)", re.I)
_FOLLOWUP = re.compile(r"(?P<condition>After getting hit),\s*use ['\"](?P<destination>[^'\"]+)['\"] Skill\.?", re.I)
_ALLY_FOLLOWUP = re.compile(r'At Attack End of another ally that has (?P<status>[^,]+),\s*activate "(?P<skill>[^"]+)" '
                            r"against the said ally['’]s target \(once per turn\)\.?", re.I)
_FORM_CHANGE = re.compile(r'(?:replace this Skill with|(?:this Skill )?activates?(?: as)?)\s+'
                          r'(?P<name>"[^"]+"|\'.+?\'|[^";]+?)'
                          r'(?:\s+instead)?(?:\s*\((?P<limit>once|\d+ times) per (?P<period>turn|encounter)\))?\.?$', re.I)


@dataclass(frozen=True)
class SkillRelation:
    source_component_key: str
    target_component_key: str | None
    operation: str
    trigger: str | None
    evidence_effect_id: str | None
    condition: dict


def project_skill_discard(instruction, facts):
    """Project ranked removal from the selectable Dashboard entries of one owner."""
    unknown = {"state": "unknown", "groups": []}
    event = facts.get("event")
    if event is None:
        return unknown
    if event != instruction["trigger"]:
        return {"state": "ineligible", "groups": []}
    owner, dashboard = facts.get("owner_id"), facts.get("dashboard")
    if (not owner or not facts.get("source_entry_id") or facts.get("dashboard_complete") is not True
            or not isinstance(dashboard, list)):
        return unknown
    limit = instruction.get("limit")
    if instruction.get("repeat_limit"):
        repeats = facts.get("repeats_in_scope")
        if type(repeats) is not int or repeats < 0:
            return unknown
        if repeats >= instruction["repeat_limit"]:
            return {"state": "ineligible", "groups": []}
    same_slot = instruction["scope"] == "other_in_source_slot"
    if same_slot and (not facts.get("source_slot_id") or not facts.get("source_entry_id")
                      or not facts.get("source_component_key")):
        return unknown
    entries = {}
    for row in dashboard:
        if not isinstance(row, dict) or not row.get("owner_id"):
            return unknown
        if row["owner_id"] != owner or row.get("category") in {"defense", "ego"} or row.get("selectable") is False:
            continue
        entry_id, slot_id, component = row.get("entry_id"), row.get("slot_id"), row.get("component_key")
        if entry_id == facts.get("source_entry_id"):
            continue
        if same_slot and slot_id and slot_id != facts["source_slot_id"]:
            continue
        if (not isinstance(entry_id, str) or not entry_id or not slot_id or not component
                or row.get("category") != "base_attack" or row.get("selectable") is not True):
            return unknown
        if same_slot and instruction.get("different_component") and component == facts["source_component_key"]:
            continue
        if instruction.get("target_component_key") and component != instruction["target_component_key"]:
            continue
        rank = row.get("rank")
        if type(rank) is not int or rank < 1 or entry_id in entries:
            return unknown
        entries[entry_id] = rank
    if same_slot and len(entries) > 1:
        return unknown
    if limit is None:
        limit = len(entries)
    groups = []
    ordered = sorted(entries, key=entries.get, reverse=instruction.get("rank_order") == "desc")
    for rank, ranked in groupby(ordered, key=entries.get):
        candidates = sorted(ranked)
        take = min(limit, len(candidates))
        if not take:
            break
        groups.append({"rank": rank, "count": take, "candidate_entry_ids": candidates,
                       "certain_entry_ids": candidates if take == len(candidates) else []})
        limit -= take
    unresolved = any(group["count"] != len(group["candidate_entry_ids"]) for group in groups)
    return {"state": "conditional" if unresolved else "resolved", "groups": groups}


def skill_form_instruction(action, trigger, source, gate):
    """Represent a source-stated transition for the slot occupied by this skill."""
    if not trigger or not gate or not (match := _FORM_CHANGE.fullmatch(action)):
        return None
    name = match["name"].strip().strip('"\'')
    if not name or re.search(r"\b(?:and|or) (?:gain|apply|deal|activate)\b", name, re.I):
        return None
    limit = match["limit"]
    return {"condition_type": "skill_execution", "operation": "replace_skill", "trigger": trigger,
            "source_scope": "skill", "form_transition": True, "selector": "current_skill_slot",
            "replacement_name": name, "condition_tree": gate, "source_text": source,
            "repeat_limit": None if not limit else 1 if limit.casefold() == "once" else int(limit.split()[0]),
            "limit_scope": match["period"].lower() if match["period"] else None}


def _displaced_skill_form(relation, facts):
    """Recognize a reported, unused displacement of this relation's applied form."""
    receipt = (facts.get("displacement_receipts") or {}).get(relation["evidence_effect_id"])
    if not isinstance(receipt, dict):
        return False if facts.get("displacement_receipts_complete") is True else None
    previous, replacement = receipt.get("prior_slot_id"), receipt.get("displacing_component_key")
    if (not previous or not replacement or type(receipt.get("used")) is not bool
            or facts.get("identity_id") is None or facts.get("encounter_id") is None or receipt.get("encounter_id") is None):
        return None
    return (receipt.get("owner_id") == facts["identity_id"] and receipt["encounter_id"] == facts["encounter_id"] and not receipt["used"]
            and receipt.get("displaced_component_key") == relation["target_component_key"]
            and replacement != relation["target_component_key"] and receipt.get("reason") == "replaced_by_different_skill")


def project_skill_form(relations, current, facts):
    """Project one explicit event for one slot. A later transition needs a later event."""
    rows = [row for row in relations if row["source_component_key"] == current and row["condition"].get("form_transition")]
    if not rows:
        return {"state": "retained", "selected_component_key": current, "candidate_component_keys": [current]}
    event = facts.get("event")
    possible, eligible = set(), set()
    for row in rows:
        target = row["target_component_key"]
        if not target:
            continue
        condition = row["condition"]
        scheduled = None
        if condition.get("scheduled_at"):
            receipt = (facts.get("schedule_receipts") or {}).get(row["evidence_effect_id"])
            if isinstance(receipt, dict):
                matches = {"owner_id": facts.get("identity_id"), "slot_id": facts.get("slot_id"), "scheduled_at": condition["scheduled_at"],
                           "current_component_key": current}
                if all(value is not None for value in matches.values()) and all(name in receipt for name in matches):
                    if not all(receipt[field] == value for field, value in matches.items()):
                        scheduled = False
                    elif type(receipt.get("scheduled")) is bool:
                        scheduled = receipt["scheduled"]
            elif facts.get("schedule_receipts_complete") is True:
                scheduled = False
        repeats = (facts.get("repeats_in_scope") or {}).get(row["evidence_effect_id"])
        if condition.get("reapply_after_displacement") and condition.get("repeat_limit") is not None and (
            repeats is not None and repeats >= condition["repeat_limit"]
        ):
            displaced = _displaced_skill_form(row, facts)
            if displaced is True:
                repeats = 0
            elif displaced is None:
                repeats = None
        state = assess_execution(condition, event=event, conditions_met=scheduled, condition_facts=facts,
                                 repeats_in_scope=repeats)
        if state != "blocked":
            possible.add(target)
        if state == "eligible":
            eligible.add(target)
    if len(eligible) == 1 and eligible == possible:
        return {"state": "replaced", "selected_component_key": next(iter(eligible)), "candidate_component_keys": sorted(eligible)}
    if not possible:
        return {"state": "retained", "selected_component_key": current, "candidate_component_keys": [current]}
    return {"state": "unknown", "selected_component_key": None, "candidate_component_keys": sorted(possible | {current})}


def execution_instruction(text, coin_index, *, next_line=None):
    """Interpret explicit source rows. The caller must obtain scope from pinned HTML."""
    row = _ROW.fullmatch(text)
    if row is None and (coin_index is not None or not _REPLACE.fullmatch(text)):
        return None
    label, body = row.groups() if row else (None, text)
    trigger = label.lower().replace(" - ", "_").replace(" ", "_") if label else None
    fields = {"condition_type": "skill_execution", "trigger": trigger, "source_label": label,
              "source_scope": "skill" if coin_index is None else "coin", "source_coin_index": coin_index,
              "condition_text": None, "selector": None, "coin_index": None, "repeat_count": None,
              "repeat_limit": None, "limit_scope": None, "additional_cost": None,
              "power_consequence": None, "damage_consequence": None, "effect_inheritance": None}
    if match := _COIN_REUSE.fullmatch(body):
        current = match["selector"].lower() == "this"
        if current and coin_index is None:
            return None
        limit = match["limit"]
        count = 1 if limit and limit.lower() == "once" else int(limit.split()[0]) if limit else None
        fields.update(operation="reuse_coin", condition_text=(match["condition"] or "").rstrip(" ,") or None,
                      selector="current_coin" if current else "final_coin", coin_index=coin_index if current else None,
                      repeat_count=1 if match["once"] else None, repeat_limit=count, limit_scope="skill" if limit else None)
    elif match := _SKILL_REUSE.fullmatch(body):
        fields.update(operation="reuse_skill", condition_text=match["condition"], selector="random_target", repeat_count=1,
                      source_coin_index=coin_index, exclude_reused_skill=True)
    elif coin_index is None and (match := _REPLACE.fullmatch(body)):
        fields.update(operation="replace_skill", condition_text=match["condition"].strip(),
                      replacement_name=(match["destination"] or match["bare"]).strip(), repeat_limit=1 if match["limit"] else None,
                      limit_scope="turn" if match["limit"] else None)
        exception = _PREVENT_REPLACEMENT.fullmatch(next_line or "")
        if exception:
            fields.update(blocking_condition_text=exception[1], blocking_source_text=next_line)
    elif coin_index is None and (match := _FOLLOWUP.fullmatch(body)):
        fields.update(operation="follow_up_skill", condition_text=match["condition"],
                      replacement_name=match["destination"], condition_tree={"fact": "was_hit_after_clash_loss", "value": True})
    elif coin_index is None and (match := _ALLY_FOLLOWUP.fullmatch(body)):
        fields.update(operation="follow_up_skill", trigger="ally_attack_end", replacement_name=match["skill"],
                      required_ally_status=match["status"].strip(), selector="same_target_as_trigger_actor",
                      repeat_limit=1, limit_scope="turn")
    elif coin_index is None and (match := _ADD.fullmatch(body)):
        fields.update(operation="add_coin", condition_text=match["condition"].strip(), coin_index=int(match["index"]),
                      coin_kind="unbreakable", amount=1)
    elif coin_index is not None and trigger and trigger.startswith("reuse_"):
        fields.update(operation="reuse_only_effect", selector="current_coin", coin_index=coin_index,
                      reuse_effect_text=body, effect_inheritance="explicit_reuse_only")
    else:
        return None
    if (threshold := _EXPLICIT_THRESHOLD.fullmatch(fields["condition_text"] or "")) and not re.search(
        r"\b(?:and|or|with|on|per|less|more)\b", threshold[3], re.I
    ):
        amount, plus, label = threshold.groups()
        fields["condition_tree"] = {"fact": "source_condition_value", "op": "ge" if plus else "eq", "value": int(amount)}
        fields["condition_fact_label"] = label.strip()
    return fields


def assess_execution(instruction, *, event, conditions_met=None, repeats_in_scope=None, is_reused_skill=None,
                     blocking_condition_met=None, resource_instruction=None, stock=None, condition_facts=None):
    """Check eligibility for one source clause. No damage, repeat or spend is performed."""
    if event is None:
        return "unknown"
    if event != instruction["trigger"] or conditions_met is False:
        return "blocked"
    if condition_facts is not None and instruction.get("condition_tree"):
        conditions_met = evaluate_status_condition(instruction["condition_tree"], condition_facts)
        if conditions_met is False:
            return "blocked"
    if instruction.get("blocking_condition_text"):
        if blocking_condition_met is None:
            return "unknown"
        if blocking_condition_met:
            return "blocked"
    if instruction.get("exclude_reused_skill"):
        if is_reused_skill is None:
            return "unknown"
        if is_reused_skill:
            return "blocked"
    limit = instruction.get("repeat_limit")
    if limit is not None:
        if repeats_in_scope is None:
            return "unknown"
        if repeats_in_scope >= limit:
            return "blocked"
    if instruction.get("resource_dependency_required"):
        if not resource_instruction or not instruction.get("resource_id") or any(
            instruction.get(name) != resource_instruction.get(name)
            for name in ("resource_id", "trigger", "coin_index", "source_text")
        ) or resource_instruction.get("outcome") != "reuse_coin":
            return "unknown"
        available = assess_resource_instruction(resource_instruction, stock or {})["available"]
        if available == "requirement_not_met":
            return "blocked"
        if available != "requirement_met":
            return "unknown"
    return "eligible" if conditions_met is True else "unknown"
