"""Source-scoped combat rules for the existing StatusDictionary."""

from copy import deepcopy
import re

from src.mechanics import combat_rules
from src.mechanics.resource_rules import assess_resource_instruction, project_sin_gate, project_status_rule, source_ally_selection
from src.mechanics.skill_execution import assess_execution


_CLASH = {"url": "https://limbusdeck.com/en/clash-calculator", "section": "How it's calculated",
          "basis": "source_calculator", "game_version": None}
_LEVEL = {"url": "https://store.steampowered.com/news/app/1973530/view/3665415235992824842",
          "transcription_url": "https://lcna.whosmalikx.com/notices/2023-06-23-notice-on-system-changes-to-offense-defense-levels/",
          "published_at": "2023-06-23", "basis": "official_update"}
_DAMAGE = {"url": "https://blog.limbus.wiki/docs/damage_formula/", "published_at": "2024-11-16",
           "basis": "original_reverse_engineering", "section": "BattleUnitModel::GiveAttackDamage", "game_version": None}
_DEFENSE = {"url": "https://www.youtube.com/watch?v=NsWMMp8P7sE", "published_at": "2023-02-03",
            "basis": "official_prerelease_video", "cross_check_url": "https://limbuscompany.wiki.gg/wiki/Skill"}


def _rule(action, event, *, source, executable=None, inputs=(), **fields):
    return {"action": action, "event": event, "source": source, "runtime_inputs": list(inputs),
            "implementation": f"{executable.__module__}.{executable.__name__}" if executable else None,
            "programmatic_support": "executable_scope" if executable or fields.get("implementation_reference") else "structured", **fields}


_POWER_INPUTS = ("base_power", "coins", "base_delta", "final_delta", "phase")
_DAMAGE_INPUTS = ("attack_power", "offense", "defense", "physical_resistance", "sin_resistance",
                  "critical_hit", "other_static", "dynamic", "staggered")
_COMBAT_MODELS = {
    "base_power": ("Base Power", "power", ("skill_or_event_specific_modifiers",), [
        _rule("add_base_once", "skill_roll", source=_CLASH, executable=combat_rules.skill_power, inputs=_POWER_INPUTS),
    ]),
    "coin_power": ("Coin Power", "power", ("override_priority",), [
        _rule("add_signed_power_on_heads", "coin_flip", source=_CLASH, executable=combat_rules.skill_power,
              inputs=_POWER_INPUTS, tails_contribution=0, applies_to_positive_and_negative=True),
    ]),
    "final_power": ("Final Power", "power", ("special_coins_and_modifiers", "floor_and_override_order"), [
        _rule("roll_power", "skill_roll", source=_CLASH, executable=combat_rules.skill_power, inputs=_POWER_INPUTS,
              expression="max(0, base_power + base_delta + sum(heads_coin_power) + final_delta)",
              order=["base_and_base_delta", "known_signed_heads_contributions", "final_delta_once", "floor"],
              scope="ordinary_roll_with_resolved_modifiers"),
    ]),
    "clash_power": ("Clash Power", "power", ("floor_order_at_negative_boundary", "special_clash_modes"), [
        _rule("adjust_roll_for_clash", "clash_round", source=_CLASH, executable=combat_rules.skill_power,
              inputs=(*_POWER_INPUTS, "clash_delta", "own_offense", "opposing_offense"), scope="ordinary_clash"),
        _rule("offense_level_bonus", "clash_round", source=_LEVEL, executable=combat_rules.clash_level_bonus,
              inputs=("own_offense", "opposing_offense"), expression="max(0, own_offense - opposing_offense) // 3"),
    ]),
    "attack_power": ("Attack Power", "power", ("skill_specific_modifiers",), [
        _rule("use_attack_roll_as_damage_input", "attack_coin", source=_DAMAGE, executable=combat_rules.skill_power,
              inputs=_POWER_INPUTS, phase="attack", scope="ordinary_hit", coin_sequence="through_current_coin"),
    ]),
    "coin_count": ("Coin Count", "coin", ("selection_of_lost_coin", "special_coin_addition_and_reuse"), [
        _rule("compare_remaining_coins", "clash_round", source=_CLASH, executable=combat_rules.clash_coin_outcome,
              inputs=("coin_kind", "round_outcome"), scope="ordinary_clash", tied_round="reroll_without_loss",
              losing_round="remove_one_selected_ordinary_coin", calculator_void_limit=99),
    ]),
    "offense_level": ("Offense Level", "level", ("resonance_and_skill_specific_modifiers",), [
        _rule("base_level_from_offset", "skill_level", source=_LEVEL, executable=combat_rules.skill_level,
              inputs=("unit_level", "offset"), expression="unit_level + skill_offset"),
    ]),
    "defense_level": ("Defense Level", "level", ("applicability_and_order_of_defense_overrides",), [
        _rule("base_level_from_offset", "unit_level", source=_LEVEL, executable=combat_rules.skill_level,
              inputs=("unit_level", "offset"), expression="unit_level + unit_defense_offset"),
        _rule("use_defense_skill_level", "using_defense_skill", source=_DAMAGE,
              inputs=("defense_skill_offense_level",), scope="reverse_engineered_model"),
    ]),
    "sp": ("Sanity", "sp", ("coin_chance_overrides", "unit_and_mode_specific_sanity_events"), [
        _rule("ordinary_heads_probability", "coin_flip", source=_CLASH, executable=combat_rules.heads_probability,
              inputs=("sp",), expression="(50 + sp)/100", domain=[-45, 45], scope="ordinary_sp_controlled_flip"),
    ]),
    "damage": ("Coin Damage", "hp", ("rounding_and_minimum", "staggered_targets", "extra_damage_adders", "shield_and_hp_resolution"), [
        _rule("unrounded_normal_coin_product", "attack_hit", source=_DAMAGE, executable=combat_rules.normal_coin_damage,
              inputs=_DAMAGE_INPUTS, expression="attack_power * max(1 + sum(static_terms), 0) * (1 + dynamic)",
              static_terms=["physical_resistance", "sin_resistance", "damage_level_difference", "critical_hit", "other_static"],
              scope="ordinary_hit_on_nonstaggered_target"),
        _rule("damage_level_difference", "attack_hit", source=_DAMAGE, executable=combat_rules.damage_level_term,
              inputs=("offense", "defense"), expression="(offense - defense) / (abs(offense - defense) + 25)"),
    ]),
    "physical_resistance": ("Physical Resistance", "ratio", ("stagger_overrides_and_other_special_cases",), [
        _rule("convert_resistance", "attack_hit", source=_DAMAGE, executable=combat_rules.resistance_term,
              inputs=("multiplier",), axis="physical_type", types=["slash", "pierce", "blunt"],
              expression="-0.5 for x < 0, (x - 1)/2 for 0 <= x < 1, x - 1 otherwise"),
    ]),
    "sin_resistance": ("Sin Resistance", "ratio", ("selection_of_effective_resistance_and_overrides",), [
        _rule("convert_resistance", "attack_hit", source=_DAMAGE, executable=combat_rules.resistance_term,
              inputs=("multiplier",), axis="sin_affinity", types=["wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy"],
              expression="-0.5 for x < 0, (x - 1)/2 for 0 <= x < 1, x - 1 otherwise"),
    ]),
    "critical_hit": ("Critical Hit", "ratio", ("poise_chance_conversion", "critical_damage_modifier_order"), [
        _rule("base_critical_damage_term", "attack_hit", source=_DAMAGE, executable=combat_rules.critical_damage_term,
              inputs=("critical_hit",), static_term="1/5", scope="base_critical_term"),
    ]),
    "bonus_damage": ("Bonus Damage", "hp", ("exact_adder_type_and_modifiers_for_each_effect",), [
        _rule("track_adders_separately", "attack_hit", source=_DAMAGE, adders=["attack_adder", "attack_hp_adder"],
              applicability="skill_specific"),
    ]),
    "guard": ("Guard", None, ("shield_amount_and_activation_order", "offset_and_clash_variants"), [
        _rule("grant_shield", "defense_skill_activation", source=_DEFENSE, scope="ordinary_guard"),
    ]),
    "evade": ("Evade", None, ("roll_comparison_and_tie_verification", "reuse_and_offset_rules"), [
        _rule("contest_incoming_hit", "incoming_attack_coin", source=_DEFENSE, scope="ordinary_evade"),
    ]),
    "counter": ("Counter", None, ("interruptions", "clashable_variants_and_reuse_limits"), [
        _rule("retaliate", "after_incoming_attack", source=_DEFENSE, scope="ordinary_counter"),
    ]),
    "stagger": ("Stagger", None, ("action_cancellation", "duration_and_recovery", "forced_stagger_exceptions"), [
        _rule("override_physical_resistance_term", "attack_hit", source=_DAMAGE, inputs=("stagger_tier",),
              parameters={"stagger": 1, "increment_per_additional_tier": 0.5}, scope="reverse_engineered_model"),
    ]),
}


_LIMITED_MODELS = {
    "hp": ("HP", "hp", "status:YesdragonNodie", "track_health", ("max_hp_by_unit_and_level", "shield_and_stagger_order")),
    "speed": ("Speed", "speed", "status:Agility", "modify_action_speed", ("speed_roll_distribution", "tie_and_redirection_rules")),
    "shield": ("Shield", "hp", "status:ChargeForceField", "track_shield_separately", ("remaining_shield", "damage_absorption_and_expiry_order")),
    "stagger_threshold": ("Stagger Threshold", "hp", "status:CanDuelGuard", "raise_stagger_threshold", ("threshold_caps", "base_thresholds_by_unit")),
    "attack_weight": ("Attack Weight", "target_weight", "status:ForwardToTheKing", "track_target_weight", ("slot_weights_and_target_selection",)),
    "fixed_damage": ("Fixed Damage", "hp", "status:Burst", "apply_fixed_damage", ("per_effect_shield_and_hp_resolution",)),
    "status_damage": ("Status Damage", "hp", "status:Sinking", "resolve_damage_by_status", ("unit_kind", "per_status_modifier_applicability")),
    "panic": ("Panic", None, "status:EchoOfMansion", "allow_status_specific_panic_type", ("unit_panic_type_and_trigger", "effect_order_relative_to_corrosion")),
    "corrosion": ("Corrosion", None, "status:RougeIshmaelCocoon", "allow_explicit_corrosion_prevention", ("sp_trigger_deferral", "target_selection", "voluntary_vs_involuntary_corrosion")),
    "coin_reuse": ("Coin Reuse", "coin", None, None, ("source_coin_and_reset_scope", "chained_effect_inheritance")),
    "coin_cancellation": ("Coin Cancellation", "coin", "status:Bullet", None, ("component_specific_scope_and_trigger",)),
    "coin_addition": ("Coin Addition", "coin", None, None, ("source_and_insertion_order", "clash_vs_attack_applicability")),
    "skill_replacement": ("Skill Replacement", None, "status:DawnGregor", None, ("source_rule_and_destination_skill", "replacement_order")),
    "skill_reuse": ("Skill Reuse", None, None, None, ("source_rule_and_trigger", "repeat_limit_and_stop_conditions")),
}

_TYPED_POWER = re.compile(r"(All |\w+ )?skills (gain|lose) final Power by the effect[’']s Count for one turn\.?", re.I)
_TYPED_FRAGILITY = re.compile(r"Take more damage from (\w+) skills based on the effect[’']s Count for one turn\. \(Max (\d+)\)", re.I)
_SPEED = re.compile(r"Min & Max Speed ([+-]\d+)", re.I)
_EXPIRES = re.compile(r"(?:Expires at (Turn End|Skill End)|((?:Turn|Skill) End): this effect expires)\.?", re.I)
_GENERATE = re.compile(r"(Turn Start|Turn End|Combat Start): gain \+?(\d+) ([\w -]+?)(?: (Count|Potency))?( next turn)?\.?", re.I)
_SCALED_GAIN = re.compile(r"(Turn Start|Turn End|Combat Start): gain \+?(\d+) ([\w -]+?)(?: (Count|Potency))?( next turn)? for every (?:(\d+) )?(Stack|Stacks)(?: \(max (\d+)\))?\.?", re.I)
_BLOCK_HEADER = re.compile(r"^gain the following\b|^(?:if|when)\b.*\b(?:following|these effects)\b", re.I)
_TYPES = {"slash", "pierce", "blunt"}
_SINS = {"wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy"}

_COUNT_MODIFIER = re.compile(r"(?:Speed|Offense Level|Defense Level) (?:increases|decreases) (?:based on|by) the effect[’']s (?:Count|Potency) for one turn\.", re.I)
_FLAT_STAT = re.compile(r"(?P<stat>Base Power|Coin Power|Final Power|Clash Power|Offense Level|Defense Level|Min & Max Speed)\s*(?P<delta>[+-]\s*\d+)\.?", re.I)
_TIMED_SP = re.compile(r"(Turn Start|Turn End|Combat Start|Combat End|Encounter Start|Encounter End): (Heal|Gain|Lose) (\d+) SP\.?", re.I)
_OUTGOING = re.compile(r"Deal (more|less) damage with (\w+) skills based on the effect[’']s Count for one turn\. \(Max (\d+)\)", re.I)
_CAP = re.compile(r"(?:Base|Max|Min) (?:Stack|Value|Count|Potency)\s*:\s*\d+", re.I)
_SCALED_LEVEL = re.compile(r"(Offense Level|Defense Level|Clash Power) ([+-]\d+) for every (?:(\d+) )?(Stack|Stacks|Count|Potency)(?: \(max (\d+)\))?\.?", re.I)
_CONVERSION = re.compile(r"(Turn Start|Turn End): At (\d+)\+? (Stack|Stacks|Count|Potency), replace this effect with (.+?) next turn\.?", re.I)
_SCOPED_RESOURCE = re.compile(r"(?:Resource used by certain skills for additional effects|Used for certain Skills|Consumed by certain Skills)\.?", re.I)
_PER_TURN_STACK = re.compile(r"Can (gain|lose|be gained up to) (?:up to )?(\d+) Stacks? per turn\.?", re.I)
_CANNOT_STACK = re.compile(r"(?:※\s*)?Cannot gain additional Stacks of this effect while it is already active\.?", re.I)
_EXPIRE_LIFECYCLE = re.compile(r"Expires upon (death|Retreat)(?: or (death|Retreat))?\.?", re.I)
_FIXED_DAMAGE_MOD = re.compile(r"(Take|Deal) ([+-]\d+(?:\.\d+)?)% damage (?:from|with) (\w+) Skills\.?", re.I)
_SCALED_DAMAGE = re.compile(r"(?:(Base|\w+) Skills deal|Deal|Take) ([+-]\d+(?:\.\d+)?)% damage(?: with (Base) Skills| from (\w+) Skills)? for every (?:(\d+) )?(Stack|Stacks|Count|Potency)(?: \(max (\d+(?:\.\d+)?)%\))?\.?", re.I)
_TREMOR_THRESHOLD = re.compile(r"When (?:hit|attacked) by (?:skills|attacks) that trigger Tremor Burst, raise (?:this unit's |the )?Stagger Threshold by (?:this effect|the effect)[’']s Potency\.?", re.I)
_UNIT_INTERACTION = re.compile(r"\(?Interacts the same way as normal (\w+) does to effects that rais(?:e|es) or reduc(?:e|es) (\w+) Potency(?: and |/)Count\.?\)?", re.I)
_CORE_DAMAGE_EVENTS = {"Laceration": "attack_coin_toss", "Combustion": "turn_end", "Burst": "hit_by_attack"}
_ALLY_DAMAGE_GAIN = re.compile(r"When an ally, including this unit, takes HP damage, gain (.+?) equal to damage taken\.?", re.I)
_STATUS_BOUNDARY = r"Turn Start|Turn End|Combat Start|Combat End|Encounter Start|Encounter End"
_STATUS_AXIS = r"Stacks?|Count|Potency|Value"
_TIMED_DELTA = re.compile(rf"(?P<event>{_STATUS_BOUNDARY}): (?P<verb>gain|lose) (?P<amount>[1-9]\d*) (?P<unit>{_STATUS_AXIS})\.?", re.I)
_TIMED_REDUCTION = re.compile(rf"(?P<event>{_STATUS_BOUNDARY}): reduce (?:the )?(?P<unit>{_STATUS_AXIS}) by (?P<amount>[1-9]\d*)\.?", re.I)
_TRAILING_TIMED_DELTA = re.compile(rf"(?P<verb>gain|lose) (?P<amount>[1-9]\d*) (?P<unit>{_STATUS_AXIS}) at (?P<event>{_STATUS_BOUNDARY})\.?", re.I)
_ON_STAT = re.compile(r"When hit, gain ([1-9]\d*) (Stacks?|Count|Value)\.?", re.I)
_RESET_AXIS = re.compile(r"(Turn Start|Turn End|Combat Start|Combat End|Encounter Start|Encounter End): reset (?:the )?(Stack|Count|Potency|Value) to (\d+)\.?", re.I)
_END_REDUCTION = re.compile(r"(?:Turn End: (?:reduced by|reduce by) (\d+)|(?:reduced by|reduce by) (\d+) at Turn End)\.?", re.I)
_GAIN_BY_AXIS = re.compile(r"(Turn Start|Turn End|Combat Start|Combat End): gain (.+?)(?: (Count|Potency))? equal to (?:this effect[’']s )?(Stack|Value|Count|Potency)( next turn)?\.?", re.I)
_SHIELD_GAIN = re.compile(r"(Turn Start|Turn End|Combat Start): gain (?:\((Stack|Value) x (\d+)\) Shield|([1-9]\d*) Shield for every (Stack|Value))( for the turn)?\.?", re.I)
_SKILL_SLOT_POWER = re.compile(r"Skill ([123]) gains Final Power by the effect[’']s Count for this turn\.?", re.I)
_COIN_TYPE = re.compile(r"This Coin deals (Slash|Pierce|Blunt) damage\.?", re.I)
_NO_CRACK_ACTION = re.compile(r"On Hit without Cracking, (gain|inflict) \+?(\d+) (.+?)( next turn| until next turn)?(?: \((\d+) times per turn\))?\.?", re.I)
_FACTION_DAMAGE = re.compile(r"Take ([+-]\d+(?:\.\d+)?)% damage from (.+?) units\.?", re.I)
_SLOT_DELTA = re.compile(r"Skill ([123]) (Base|Coin|Clash|Final) Power ([+-]\d+)\.?", re.I)
_TURN_THRESHOLD_ENTRY = re.compile(r"(\d+)(\+)? Stack: (\d+) (.+)")
_EVENT_BLOCK = re.compile(rf"(?:At )?({_STATUS_BOUNDARY})(?: at (\d+)\+ (Count|Stack|Value))?(?::(?: activate the following)?|:?)", re.I)
_BLOCK_GAIN = re.compile(rf"Gain \+?(\d+) (.+?)(?: (Count|Potency))?( next turn)?(?: for every (\d+) ({_STATUS_AXIS}))?(?: \(max (\d+)\))?", re.I)
_TIMED_THRESHOLD_GAIN = re.compile(rf"({_STATUS_BOUNDARY}): At (\d+)(\+)? ({_STATUS_AXIS}), (gain .+)", re.I)
_STACK_THRESHOLD_STAT = re.compile(r"At (\d+)\+ (Stack|Count|Potency|Value), (Base|Final|Clash|Coin) Power ([+-]\d+)", re.I)
_UNOPPOSED_MODIFIER = re.compile(r"Take ([+-]\d+(?:\.\d+)?)% damage from Unopposed Attacks\.?", re.I)
_COIN_SET = re.compile(r"(?:For this turn, this unit uses|Replace this unit's Base Skills with) (Plus|Minus) Coin (?:Base Attack )?Skills\.?", re.I)
_SKILL_SCOPED_DAMAGE = re.compile(r"(?:Deal ([+-]\d+(?:\.\d+)?)% damage (?:with|using) Base (?:Attack )?Skills|Base (?:Attack )?Skills deal ([+-]\d+(?:\.\d+)?)% damage)\.?", re.I)
_TWO_LEVELS = re.compile(r"Offense Level ([+-]\d+), Defense Level ([+-]\d+)(?: for every (\d+) Stacks?)?\.?", re.I)
_RANGE_PRESCRIPT = re.compile(r"Turn Start: At (\d+)(?:[~–](\d+))? Grace of the Prescript, gain this effect", re.I)
_UNLOCK_PRESCRIPT = re.compile(r"Turn Start: Gain this effect (?:when this unit has no Unlock|if this unit has Unlock - (I{1,3}))", re.I)
_PRESCRIPT_CAP = re.compile(r"Maximum stackable Grace of the Prescript with this Prescript is limited to (\d+)", re.I)
_ASSIST = re.compile(
    r"If unit A applies this effect to unit B: Unit B follows up with an Unopposed Attack with "
    r"(?:its (?P<base>Base )?Skill (?P<slot>[123])|the '(?P<skill>[^']+)' Skill) against the same enemy "
    r"(?P<target>unit A attacked with its Skill|that attacked Unit A)\. Activates at unit A's "
    r"(?P<event>Attack End|Skill Attack End|Skill End)\.(?P<empowered> \(Does not activate as Empowered Skills\))?", re.I,
)
_DUEL = re.compile(
    r"In a Clash between the unit that inflicted Declared Duel and the unit (?:with|that has) the status, "
    r"the declarer has \+(\d+) Clash Power\. On Hit, the declarer gains (\d+) Haste next turn\. \((\d+) times per turn\)"
)
_NAMED_TARGET_BONUS = re.compile(r"If (?:the )?(?P<main>main )?target has (.+?), (?:deal ([+-]\d+(?:\.\d+)?)% damage|(Base|Coin|Clash|Final) Power ([+-]\d+))\.?", re.I)
_RULE_EXPIRES = re.compile(rf"({_STATUS_BOUNDARY}): If (allied )?(.+?) is not on the field, (?:this effect )?expires\.?", re.I)
_LACK_STATUS_EXPIRY = re.compile(r'Expires if this unit does not have "([^"]+)"\.?', re.I)
_JUST_DAMAGE = re.compile(r"(Take|Deal) ([+-]\d+(?:\.\d+)?)% damage\.?", re.I)
_BASE_POWER_CHANGE = re.compile(r"Base (?:Attack )?Skill(?:s)? (Base|Coin|Clash|Final) Power ([+-]\d+)\.?", re.I)
_TIMED_GRANT_EVENT = re.compile(r"(On Skill Use|On Hit|On Critical Hit|When hit), gain \+?(\d+) (.+?)( next turn)? \((\d+) times? per (turn|skill|encounter)\)\.?", re.I)
_EXACT_CONVERSION = re.compile(r'At (\d+)(\+)? (Stacks?|Count|Potency|Value), convert(?:s)? (?:into|to) "([^"]+)"\.?', re.I)
_RESISTANCE_STACK = re.compile(r"Increase (\w+) Resistance based on Stack\.", re.I)
_DECAY_FACTION_DEFEAT = re.compile(r"Lose (\d+) Stacks? when an allied (.+?) Identity is defeated\.?", re.I)
_TIMED_BURN = re.compile(r"For 1 turn, inflict (\d+) Burn (with Heads Hit|On Hit)\.?", re.I)


def _fact(name, value, op="eq"):
    return {"fact": name, "op": op, "value": value}


def _project_steps(source, event, lines, operations, **fields):
    return _rule("project_sequence", event, source=source, source_text="\n".join(lines),
                 executable=project_status_rule, covered_clauses=list(lines), operations=operations, **fields)


def _glossary_gain(dictionary, text):
    if not (match := _BLOCK_GAIN.fullmatch(text.rstrip("."))):
        return None
    amount, label, axis, next_turn, grouping, basis, maximum = match.groups()
    target = dictionary.resolve(label)
    if not target or target["kind"] != "status":
        return None
    unit = axis.lower() if axis else target["units"][0] if len(target["units"]) == 1 else None
    operation = {"action": "generate", "mechanic_id": target["mechanic_id"], "unit": unit, "recipient": "bearer"}
    if next_turn:
        operation["at"] = "next_turn"
    gaps = [] if unit else ["generated_status_axis"]
    inputs = []
    if grouping:
        basis = basis.lower().rstrip("s")
        operation.update(based_on=basis, arithmetic={"exact_group_size": int(grouping), "group_amount": int(amount)})
        if int(grouping) > 1:
            gaps.append("non_multiple_group_rounding")
        if maximum:
            operation["maximum_amount"] = int(maximum)
        inputs.append(basis)
    else:
        operation["amount"] = int(amount)
    return operation, gaps, inputs


def _gated_glossary_rules(record, dictionary):
    """Process explicit event blocks and self-contained rows, preserving their scopes."""
    lines = record.get("clauses", ())
    source = record["source"]
    for index, line in enumerate(lines):
        if re.fullmatch(r"\[.+\]|<.+>", line) or ((line.endswith(":") or _BLOCK_HEADER.match(line)) and not _EVENT_BLOCK.fullmatch(line)):
            break
        if header := _EVENT_BLOCK.fullmatch(line):
            event = _event_label(header[1])
            axis = header[3].lower() if header[3] else None
            for child in lines[index + 1:]:
                if not (parsed := _glossary_gain(dictionary, child)):
                    break
                operation, gaps, inputs = parsed
                fields = {"condition_tree": _fact(axis, int(header[2]), "ge")} if axis else {}
                yield _project_steps(source, event, [line, child], [operation], blocked_fields=gaps,
                                     inputs=(*inputs, *((axis,) if axis else ())), **fields)
        elif match := _TIMED_THRESHOLD_GAIN.fullmatch(line):
            if parsed := _glossary_gain(dictionary, match[5]):
                operation, gaps, inputs = parsed
                axis = match[4].lower().rstrip("s")
                yield _project_steps(source, _event_label(match[1]), [line], [operation],
                                     condition_tree=_fact(axis, int(match[2]), "ge" if match[3] else "eq"),
                                     inputs=(axis, *inputs), blocked_fields=gaps)
        elif match := _STACK_THRESHOLD_STAT.fullmatch(line):
            axis = match[2].lower()
            yield _supported_clause("modify_stat", "skill_roll", source, line, amount=int(match[4]), recipient="bearer",
                                    parameter=f"{match[3].lower()}_power", condition_tree=_fact(axis, int(match[1]), "ge"), inputs=(axis,))
        elif match := _UNOPPOSED_MODIFIER.fullmatch(line):
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=float(match[1]), unit="percent",
                                    condition_tree=_fact("unopposed_attack", True), inputs=("unopposed_attack",),
                                    recipient="bearer", delivery_scope="incoming", blocked_fields=["damage_modifier_layer"])
        elif match := _COIN_SET.fullmatch(line):
            yield _supported_clause("set_base_skill_coin_set", "base_skill_selection", source, line,
                                    recipient="bearer", selector=f"{match[1].lower()}_coin_base_skills",
                                    duration="one_turn" if line.lower().startswith("for this turn") else None)
        elif match := _SKILL_SCOPED_DAMAGE.fullmatch(line):
            axis = "is_base_attack_skill" if "base attack skills" in line.lower() else "is_base_skill"
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=float(match[1] or match[2]), unit="percent",
                                    skill_filter={"axis": axis, "value": True}, inputs=("skill",),
                                    recipient="bearer", delivery_scope="outgoing", blocked_fields=["damage_modifier_layer"])
        elif match := _NAMED_TARGET_BONUS.fullmatch(line):
            target = dictionary.resolve(match[2].strip('"'))
            if target and target["kind"] == "status":
                fact = "main_target_status_ids" if match["main"] else "target_status_ids"
                gate = _fact(fact, target["mechanic_id"], "contains")
                if match[3]:
                    yield _supported_clause("modify_damage", "attack_hit", source, line, amount=float(match[3]), unit="percent",
                                            recipient="bearer", condition_tree=gate, inputs=(fact,),
                                            delivery_scope="outgoing", blocked_fields=["damage_modifier_layer"])
                else:
                    yield _supported_clause("modify_stat", "skill_roll", source, line, amount=int(match[5]),
                                            parameter=f"{match[4].lower()}_power", recipient="bearer", condition_tree=gate, inputs=(fact,))
        elif match := _JUST_DAMAGE.fullmatch(line):
            direction = "incoming" if match[1].lower() == "take" else "outgoing"
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=float(match[2]), unit="percent",
                                    recipient="bearer", delivery_scope=direction, blocked_fields=["damage_modifier_layer"])
        elif match := _BASE_POWER_CHANGE.fullmatch(line):
            yield _supported_clause("modify_stat", "skill_roll", source, line, amount=int(match[2]),
                                    parameter=f"{match[1].lower()}_power", recipient="bearer",
                                    skill_filter={"axis": "is_base_skill", "value": True}, inputs=("skill",))
        elif match := _RULE_EXPIRES.fullmatch(line):
            fact = "allied_fielded_identity_names" if match[2] else "fielded_identity_names"
            yield _supported_clause("expire", _event_label(match[1]), source, line, recipient="bearer",
                                    condition_tree={"not": _fact(fact, match[3], "contains")}, inputs=(fact,))
        elif match := _LACK_STATUS_EXPIRY.fullmatch(line):
            target = dictionary.resolve(match[1])
            if target and target["kind"] == "status":
                yield _supported_clause("expire", "status_presence_check", source, line, recipient="bearer",
                                        condition_tree={"not": _fact("bearer_status_ids", target["mechanic_id"], "contains")},
                                        inputs=("bearer_status_ids",), blocked_fields=["expiry_check_timing"])
        elif match := _TIMED_GRANT_EVENT.fullmatch(line):
            target = dictionary.resolve(match[3])
            if target and target["kind"] == "status":
                event = {"on skill use": "on_use", "on hit": "on_hit", "on critical hit": "on_crit", "when hit": "hit_received"}[match[1].lower()]
                unit = target["units"][0] if len(target["units"]) == 1 else None
                period, cap = match[6].lower(), int(match[5])
                yield _supported_clause("generate", event, source, line, amount=int(match[2]), unit=unit,
                                        mechanic_id=target["mechanic_id"], recipient="bearer", at="next_turn" if match[4] else None,
                                        limit=cap, limit_period=period, condition_tree=_fact("source_activations_in_period", cap, "lt"),
                                        inputs=("source_activations_in_period",), blocked_fields=[] if unit else ["generated_status_axis"],
                                        catalog_projection_only=True)
        elif match := _EXACT_CONVERSION.fullmatch(line):
            target = dictionary.resolve(match[4])
            if target and target["kind"] == "status":
                axis = match[3].lower().rstrip("s")
                yield _supported_clause("convert_status", "status_threshold_check", source, line, output_id=target["mechanic_id"],
                                        condition_tree=_fact(axis, int(match[1]), "ge" if match[2] else "eq"), inputs=(axis,),
                                        recipient="bearer", blocked_fields=["converted_axis_values_and_check_timing"])
        elif match := _TWO_LEVELS.fullmatch(line):
            operations = [{"action": "modify_stat", "parameter": stat, "recipient": "bearer", "amount": int(delta)}
                          for stat, delta in zip(("offense_level", "defense_level"), match.groups()[:2], strict=True)]
            if match[3]:
                group = int(match[3])
                for operation in operations:
                    operation.update(based_on="stack", arithmetic={"exact_group_size": group, "group_amount": operation.pop("amount")})
                yield _project_steps(source, "stat_check", [line], operations, inputs=("stack",),
                                     blocked_fields=["non_multiple_group_rounding"] if group > 1 else [])
            else:
                yield _project_steps(source, "stat_check", [line], operations)
        elif match := _DECAY_FACTION_DEFEAT.fullmatch(line):
            yield _supported_clause("decrease", "ally_defeated", source, line, amount=int(match[1]), unit="stack",
                                    recipient="bearer", condition_tree=_fact("defeated_ally_factions", match[2], "contains"),
                                    inputs=("defeated_ally_factions",))
        elif match := _TIMED_BURN.fullmatch(line):
            event = "on_heads_hit" if match[2].lower() == "with heads hit" else "on_hit"
            yield _supported_clause("apply", event, source, line, amount=int(match[1]), mechanic_id="status:Combustion",
                                    duration=1, duration_unit="turn", recipient="target",
                                    blocked_fields=["burn_application_axis"])
        elif line == "Expires when Staggered." or line == "Expires when Staggered":
            yield _supported_clause("expire", "stagger_applied", source, line, recipient="bearer")


def _prescript_rules(record):
    tag, source = record["source_key"], record["source"]
    if not tag or not re.fullmatch(r"IndexPrescript(?:Yi|Faust|Don)_[0-3]", tag):
        return
    for line in record["clauses"]:
        if match := _RANGE_PRESCRIPT.fullmatch(line):
            low, high = match.groups()
            gate = {"all": [_fact("grace_stack", int(low), "ge"), _fact("grace_stack", int(high), "le")]} if high else _fact("grace_stack", int(low))
            yield _supported_clause("enable_prescript", "turn_start", source, line, recipient="bearer",
                                    condition_tree=gate, inputs=("grace_stack",))
        elif match := _UNLOCK_PRESCRIPT.fullmatch(line):
            stage = len(match[1]) if match[1] else 0
            yield _supported_clause("enable_prescript", "turn_start", source, line, recipient="bearer",
                                    condition_tree=_fact("unlock_stage", stage), inputs=("unlock_stage",))
        elif match := _PRESCRIPT_CAP.fullmatch(line):
            yield _supported_clause("set_status_cap", "prescript_cap_check", source, line, unit="stack",
                                    mechanic_id="status:BlessingOfIndexPrescriptAlly", maximum=int(match[1]), recipient="bearer")
        elif line == "Use a Skill marked with Mark of the Prescript or hit a target with a marked Skill.":
            gate = {"all": [_fact("marked_skill", True), {"any": [_fact("skill_used", True), _fact("target_hit", True)]}]}
            yield _supported_clause("qualify_prescript_goal", "prescript_goal_check", source, line, recipient="bearer",
                                    condition_tree=gate, inputs=("marked_skill", "skill_used", "target_hit"))
        elif line == "Hit a target with a Skill marked with Mark of the Prescript.":
            gate = {"all": [_fact("marked_skill", True), _fact("target_hit", True)]}
            yield _supported_clause("qualify_prescript_goal", "prescript_goal_check", source, line, recipient="bearer",
                                    condition_tree=gate, inputs=("marked_skill", "target_hit"))
        elif line == "Eliminate all enemies before the next Prescript arrives.":
            gate = {"all": [_fact("enemies_eliminated", True), {"not": _fact("next_prescript_arrived", True)}]}
            yield _supported_clause("qualify_prescript_goal", "prescript_goal_check", source, line, recipient="bearer",
                                    condition_tree=gate, inputs=("enemies_eliminated", "next_prescript_arrived"))
        elif line == "Gain Procuration [Hermes]. Repeat this Prescript until Procuration [Hermes] reaches 9 Stacks.":
            for operator, action in (("lt", "repeat_prescript"), ("ge", "qualify_prescript_goal")):
                gate = {"all": [_fact("procuration_gained", True), _fact("procuration_stack", 9, operator)]}
                yield _supported_clause(action, "prescript_goal_check", source, line, recipient="bearer",
                                        condition_tree=gate, inputs=("procuration_gained", "procuration_stack"))
        elif line.startswith("Hit a target with E.G.O Awakening Skill"):
            skill_three = [_fact("base_skill_slot", 3), _fact("marked_skill", True)]
            if ", in Effloresced E.G.O::Procuration state," in line:
                skill_three.append(_fact("effloresced_procuration", True))
                awakening = _fact("ego_awakening", True)
                gaps = []
            else:
                awakening_mark = {"any": [_fact("marked_skill", True), _fact("unmarked_awakening_qualifies", True)]}
                awakening = {"all": [_fact("ego_awakening", True), awakening_mark]}
                gaps = ["awakening_mark_requirement_scope"]
            gate = {"all": [_fact("target_hit", True), {"any": [awakening, {"all": skill_three}]}]}
            inputs = ("target_hit", "ego_awakening", "base_skill_slot", "marked_skill")
            yield _supported_clause("qualify_prescript_goal", "prescript_goal_check", source, line, recipient="bearer",
                                    condition_tree=gate, blocked_fields=gaps,
                                    inputs=(*inputs, "unmarked_awakening_qualifies" if gaps else "effloresced_procuration"))


def _linked_skill_rules(record):
    source, lines = record["source"], record.get("clauses", ())
    if len(lines) < 2:
        return
    if (match := _ASSIST.fullmatch(lines[0])) and "does not affect Unit B's upcoming Skills list" in lines[1]:
        event = f"source_{_event_label(match['event'])}"
        selector = "attacker_of_applier" if match["target"].lower().startswith("that") else "last_target_of_applier_skill"
        fields = {"skill_slot": int(match["slot"])} if match["slot"] else {"corresponding_skill": match["skill"]}
        if match["base"]:
            fields["skill_kind"] = "base_attack"
        if match["empowered"]:
            fields["empowered"] = False
        covered = list(lines[:2])
        if len(lines) > 2 and lines[2] == "Does not activate if affected ally's Skill 3 is not unlocked." and match["slot"] == "3":
            fields.update(condition_tree=_fact("affected_ally_skill_3_unlocked", True), inputs=("affected_ally_skill_3_unlocked",))
            covered.append(lines[2])
        yield _supported_clause("trigger_follow_up", event, source, lines[0], covered_clauses=covered,
                                recipient="marked_ally", selector=selector, changes_upcoming_skills=False,
                                unopposed=True, **fields)
    if match := _DUEL.fullmatch(lines[0]):
        yield _supported_clause("modify_stat", "clash_start", source, lines[0], amount=int(match[1]),
                                parameter="clash_power", recipient="declarer",
                                condition_tree=_fact("declarer_clashes_with_marked_target", True),
                                inputs=("declarer_clashes_with_marked_target",), blocked_fields=["duel_haste_hit_scope"])
        yield _supported_clause("generate", "on_hit", source, lines[0], amount=int(match[2]), unit="count",
                                mechanic_id="status:Agility", recipient="declarer", at="next_turn",
                                condition_tree={"all": [_fact("declarer_hit_is_eligible", True), _fact("duel_haste_triggers_this_turn", int(match[3]), "lt")]},
                                inputs=("declarer_hit_is_eligible", "duel_haste_triggers_this_turn"),
                                limit=int(match[3]), limit_period="turn", catalog_projection_only=True)
        if re.fullmatch(r"Expires when the unit inflicts Declared Duel on a different target\. Replaced when (?:an)?other unit inflicts Declared Duel on the same target\.", lines[1]):
            yield _supported_clause("expire", "declarer_marks_another_target", source, lines[1], recipient="marked_target")
            yield _supported_clause("replace_mark", "another_declarer_marks_same_target", source, lines[1], recipient="marked_target")


def _ordered_resource_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "Talisman" and len(lines) == 4 and "if Rupture Count was consumed; rounded down" in lines[1]:
        rupture = {"mechanic_id": "status:Burst", "arithmetic": {"floor_divisor": 2}, "minimum_amount": 1, "based_on": "stack"}
        yield _project_steps(source, "on_hit", [lines[1]], [
            {"action": "check_spend_requirement", "mechanic_id": "status:Burst", "unit": "count", "amount": 1,
             "recipient": "target", "condition_tree": _fact("target_rupture_count_before_spend", 1, "ge")},
            {**rupture, "action": "apply", "unit": None, "recipient": "target", "after": 0,
             "condition_tree": _fact("target_rupture_count_actually_spent", 1)},
        ], inputs=("target_rupture_count_before_spend", "target_rupture_count_actually_spent", "stack"), blocked_fields=["rupture_application_axis"])
        if lines[2].startswith("When hit, gain (Stack / 2) Rupture and lose 1 Stack") and "rounded down" in lines[2]:
            yield _project_steps(source, "hit_received", [lines[2]], [
                {**rupture, "action": "generate", "unit": None, "recipient": "bearer"},
                {"action": "decrease", "unit": "stack", "amount": 1, "recipient": "bearer"},
            ], inputs=("stack",), blocked_fields=["rupture_gain_axis", "gain_and_stack_loss_order"])
        if lines[3] == "Turn End: at 6+ Stack, remove all Talisman on self and take fixed damage by Stack":
            yield _project_steps(source, "turn_end", [lines[3]], [
                {"action": "expire", "mechanic_id": record["mechanic_id"], "recipient": "bearer"},
                {"action": "fixed_damage", "unit": "hp", "based_on": "stack", "recipient": "bearer"},
            ], condition_tree=_fact("stack", 6, "ge"), inputs=("stack",), blocked_fields=["expiry_and_damage_resolution_order"])

    if tag == "TimeSuspend" and len(lines) == 4 and "(100 + (Stack x 15))% of stored damage" in lines[1]:
        if lines[0] == "Does not take any damage as long as this effect is active; store all damage received instead":
            yield _supported_clause("store_damage_instead", "damage_received", source, lines[0], based_on="incoming_damage",
                                    unit="hp", recipient="bearer", inputs=("incoming_damage",),
                                    blocked_fields=["stored_damage_stage_relative_to_other_damage_modifiers"])
        release = [
            {"action": "status_damage", "affinity": "sloth", "unit": "hp", "based_on": "stored_damage", "recipient": "bearer",
             "amount_basis": "unrounded_formula", "arithmetic": {"multiplier_formula": {"based_on": "stack", "multiplier": 15, "offset": 100}, "divisor": 100}},
            {"action": "trigger_burst", "unit": "activation", "based_on": "stack", "mechanic_id": "status:VibrationExplosion",
             "recipient": "bearer", "after": 0},
        ]
        yield _project_steps(source, "combat_end", [lines[1]], release, condition_tree=_fact("count", 1),
                             inputs=("count", "stack", "stored_damage"), blocked_fields=["sloth_damage_rounding"])
        if lines[2] == "Turn End: Gain 1 Stack and lose 1 Count":
            yield _project_steps(source, "turn_end", [lines[2]], [
                {"action": "increase", "unit": "stack", "amount": 1, "recipient": "bearer"},
                {"action": "decrease", "unit": "count", "amount": 1, "recipient": "bearer"},
            ])
        if "expire after triggering the Tremor Burst and the Sloth damage effect" in lines[3]:
            yield _project_steps(source, "active_time_moratorium_reapplied", [lines[3]], [
                release[0], {key: value for key, value in release[1].items() if key != "after"},
                {"action": "expire", "mechanic_id": record["mechanic_id"], "recipient": "bearer", "after": [0, 1]},
            ], inputs=("stack", "stored_damage"),
                                 blocked_fields=["reapplied_instance_stock_and_counter_initialization", "reapplication_release_order", "sloth_damage_rounding"])

    if tag in {"FirePunchFuel", "FirePunchFuelOverheated"} and lines:
        normal = tag == "FirePunchFuel"
        rule_text = "At 50- Stack, become Overheated Fuel" if normal else "At over 50 Stack, become District 12 Fuel"
        if rule_text in lines:
            destination = "status:FirePunchFuelOverheated" if normal else "status:FirePunchFuel"
            yield _supported_clause("convert_status", "status_threshold_check", source, rule_text, output_id=destination,
                                    condition_tree=_fact("stack", 50, "le" if normal else "gt"), inputs=("stack",),
                                    recipient="bearer", blocked_fields=["converted_stack_carryover", "threshold_check_timing"])
        if not normal and "Consuming Overheated Fuel counts as consuming District 12 Fuel" in lines:
            yield _supported_clause("substitute_spend_resource", "district_12_fuel_spend_in_overheated_state", source, lines[1],
                                    output_id=record["mechanic_id"], recipient="bearer")
            yield _supported_clause("credit_resource_spend", "overheated_fuel_spent", source, lines[2],
                                    resource_id="status:FirePunchFuel", based_on="actual_spent", unit="stack",
                                    recipient="bearer", inputs=("actual_spent",))
        if normal:
            workshop = _identity_sample("firefist-office-survivor-gregor", "passives:0",
                                        "b4411ccb498a201392fd9c3bbe0e5bfb76911a86ae834fb5d4548324c28e98e8")
            owner = _fact("firefist_workshop_passive_active", True)
            yield _supported_clause("set_value", "encounter_start", workshop, "Begin Encounters with 100 District 12 Fuel",
                                    mechanic_id=record["mechanic_id"], amount=100, unit="stack", recipient="bearer",
                                    inputs=("firefist_workshop_passive_active",), condition_tree=owner)
            yield _supported_clause("describe_conversion_stock", "status_threshold_check", workshop,
                                    "At 50 or less Stack, any District 12 Fuel becomes Overheated Fuel",
                                    recipient="bearer", output_id="status:FirePunchFuelOverheated",
                                    conversion_stock={"unit": "stack", "source_quantity": "all", "destination_quantity": None},
                                    condition_tree={"all": [owner, _fact("stack", 50, "le")]},
                                    inputs=("firefist_workshop_passive_active", "stack"),
                                    blocked_fields=["destination_pool_quantity_if_preexisting"])


def _conditional_status_interactions(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "FaustFlameMothEmber" and len(lines) == 8 and lines[4:] == [
        "At 0 Embers Count, activate the following effects:",
        "Activate Burn on self once and lose 1 Burn Count",
        "Lose 1 Embers Potency",
        "If this unit has 1+ remaining Embers Potency, reset Embers Count to 6",
    ]:
        hit_facts = ("bearer_has_burn", "hitting_skill_inflicts_burn")
        yield _supported_clause("decrease", "hit_received", source, lines[2], amount=1, unit="count",
                                recipient="bearer", inputs=hit_facts, condition_tree={"all": [_fact(name, True) for name in hit_facts]})
        yield _supported_clause("set_value", "hit_received", source, lines[3], amount=6, unit="count", recipient="bearer",
                                inputs=("bearer_has_burn",), condition_tree=_fact("bearer_has_burn", False))
        yield _project_steps(source, "embers_count_after_change", lines[4:], [
            {"action": "activate_burn", "unit": "activation", "mechanic_id": "status:Combustion", "recipient": "bearer", "amount": 1,
             "count_decrement": 1},
            {"action": "decrease", "unit": "potency", "amount": 1, "recipient": "bearer"},
            {"action": "set_value", "unit": "count", "amount": 6, "recipient": "bearer", "after": 1,
             "condition_tree": _fact("embers_potency_after_decrease", 1, "ge")},
        ], condition_tree=_fact("count", 0), inputs=("count", "embers_potency_after_decrease"),
                             blocked_fields=["burn_activation_and_embers_potency_resolution_order"])
    if tag == "HoldingBreath" and len(lines) == 2 and lines[1] == (
        "On Crit, at 15+ Poise Potency and 5+ Poise Count, consume (Poise Potency on self / 5) Poise Potency "
        "to deal +(Poise Potency consumed x 4)% damage on Critical Hit and lose 1 Stack"
    ):
        axes = ("bearer_poise_potency", "bearer_poise_count")
        spent = _fact("actual_poise_potency_spent", 0, "gt")
        yield _project_steps(source, "on_crit", [lines[1]], [
            {"action": "request_spend", "mechanic_id": "status:Breath", "unit": "potency", "recipient": "bearer",
             "based_on": axes[0], "amount_basis": "unrounded_formula", "arithmetic": {"divisor": 5}},
            {"action": "modify_damage", "delivery_scope": "outgoing", "unit": "percent", "recipient": "bearer", "after": 0,
             "based_on": "actual_poise_potency_spent", "arithmetic": {"multiplier": 4}, "condition_tree": spent},
            {"action": "decrease", "unit": "stack", "amount": 1, "recipient": "bearer", "after": 0, "condition_tree": spent},
        ], condition_tree={"all": [_fact(axes[0], 15, "ge"), _fact(axes[1], 5, "ge")]},
                             inputs=(*axes, "actual_poise_potency_spent"), blocked_fields=["spend_rounding", "damage_modifier_layer"])
    if tag == "OneOnOneDuel" and lines == [
        "Established when the attacked Slot is targeted by a single unit, and only by that single unit. "
        "This condition is established only between the attacking unit and the attacked Slot. (Does not apply to reused Skills)",
    ]:
        yield _supported_clause("establish_duel", "attack_targeting_check", source, lines[0], recipient="attacking_unit_and_attacked_slot",
                                inputs=("attacked_slot_targeting_unit_count", "reused_skill"),
                                condition_tree={"all": [_fact("attacked_slot_targeting_unit_count", 1), _fact("reused_skill", False)]})
    if tag == "EmpathicDistressAlly" and len(lines) == 4 and lines[1:3] == [
        "When other allies are hit, gain +1 Tremor Count, and lose 1 Stack (once per Skill)",
        "If there are no other allies on the field, gain 2 Tremor Potency when hit, and lose 1 Stack (once per Skill)",
    ]:
        cap = _fact("source_activations_this_skill", 1, "lt")
        for event, line, amount, unit in (("other_ally_hit", lines[1], 1, "count"), ("hit_received", lines[2], 2, "potency")):
            fact = _fact("other_allies_on_field", unit == "count")
            yield _project_steps(source, event, [line], [
                {"action": "generate", "mechanic_id": "status:Vibration", "unit": unit, "amount": amount, "recipient": "bearer"},
                {"action": "decrease", "unit": "stack", "amount": 1, "recipient": "bearer"},
            ], limit=1, limit_period="skill", condition_tree={"all": [cap, fact]},
                                 inputs=("source_activations_this_skill", "other_allies_on_field"),
                                 blocked_fields=["generation_and_loss_resolution_order"])


def _recipient_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "NebulizerInhale" and len(lines) == 3 and lines[1:] == [
        "This effect persists throughout the Encounter",
        "When activating Pride A-Reson.: on Combat Start, apply 3 Poise and +3 Poise Count on self and (Stack) allies "
        "(prioritizes allies that gain or use Poise or Poise Count; among them, prioritize allies with the least Poise Potency)",
    ]:
        allies = {"scope": "ally", "bearer": "exclude", "limit_from": "stack", "priorities": [
            {"predicate": _fact("poise_skill_user", True), "direction": "desc"},
            {"status_axis": {"id": "status:Breath", "axis": "potency"}, "direction": "asc",
             "when": _fact("poise_skill_user", True)},
        ]}
        self_only = {"scope": "ally", "bearer": "only"}
        yield _project_steps(source, "combat_start", lines[1:], [
            {"action": "apply", "mechanic_id": "status:Breath", "unit": axis, "amount": 3,
             "recipient_selection": selection, "recipient": recipient}
            for selection, recipient in ((self_only, "bearer"), (allies, "other_allies"))
            for axis in ("potency", "count")
        ], condition_tree=_fact("pride_absolute_resonance_active", True),
                             inputs=("pride_absolute_resonance_active", "stack", "bearer_id", "recipient_pool"), period="encounter")
    if tag == "SupportAlly" and len(lines) == 4 and lines[0] == "Skills can target allied Identities":
        targeting = {"scope": "ally", "bearer": "include", "limit": 1, "eligibility": _fact("can_be_targeted_by_skill", True)}
        auto = {"any": [_fact("auto_targeting", True), _fact("regular_encounter", True)]}
        yield _supported_clause("select_skill_target", "skill_target_selection", source, lines[1], covered_clauses=[lines[0]],
                                recipient="ally", condition_tree=auto,
                                recipient_selection={**targeting, "priorities": [{"field": "deployment_order", "direction": "asc"}]},
                                inputs=("auto_targeting", "regular_encounter", "recipient_pool"))
        yield _supported_clause("select_skill_target", "skill_target_selection", source, lines[0], recipient="ally",
                                condition_tree={"not": auto}, recipient_selection={**targeting, "manual": True},
                                inputs=("auto_targeting", "regular_encounter", "chosen_recipient_id", "recipient_pool"))
        yield _supported_clause("modify_skill_execution", "combat_start", source, lines[3], covered_clauses=[lines[2]],
                                recipient="ally", condition_tree={"all": [_fact("target_is_ally", True), _fact("target_is_active", True)]},
                                inputs=("target_is_ally", "target_is_active"), skill_flags=["does_not_hit", "does_not_trigger_defense",
                                                                                             "does_not_trigger_clashable_defense"])
    if tag == "SupportProtect" and len(lines) == 5 and "highest activation priority" in lines[2]:
        selection = {"scope": "ally", "bearer": "include", "limit": 1, "exclude_fact": "protected_ally_id",
                     "eligibility": {"all": [_fact("assist_defense_stack", 0, "gt"),
                                             _fact("eligible_for_this_assist_defense", True)]},
                     "priorities": [{"field": "assist_defense_stack", "direction": "desc"}]}
        facts = ("enemy_unopposed_attack_on_ally", "protected_ally_id", "recipient_pool")
        yield _supported_clause("select_interceptor", "assist_defense_check", source, lines[2], covered_clauses=[lines[3]],
                                recipient="intercepting_ally", recipient_selection=selection, inputs=facts,
                                condition_tree=_fact(facts[0], True), blocked_fields=["defense_equipment_exclusion_scope"])
        yield _supported_clause("request_spend", "assist_defense_interceptor_selected", source, lines[1], amount=1, unit="stack",
                                mechanic_id=record["mechanic_id"], recipient="selected_interceptor")
        yield _project_steps(source, "assist_defense_stack_spent", [lines[1]], [
            {"action": "redirect_attack", "recipient": "selected_interceptor"},
            {"action": "use_linked_skill", "recipient": "selected_interceptor", "after": 0},
        ], condition_tree=_fact("assist_defense_stack_actually_spent", 1), inputs=("assist_defense_stack_actually_spent",),
                             blocked_fields=["unique_assist_defense_skill_binding"])
    if tag == "RetaliationBook" and lines == ["Applied to the unit that dealt the most damage to an ally (Max 1)"]:
        yield _supported_clause("select_status_recipient", "retaliation_target_selection", source, lines[0], recipient="field_unit",
                                recipient_selection={"scope": "field", "bearer": "include", "limit": 1,
                                                     "eligibility": _fact("damage_dealt_to_ally", 0, "gt"),
                                                     "priorities": [{"field": "damage_dealt_to_ally", "direction": "desc"}]},
                                inputs=("recipient_pool",), blocked_fields=["damage_tracking_period_and_application_event"])
    if tag == "VendettaMark" and len(lines) == 5 and "higher HP percentage" in lines[4]:
        mark = dictionary.resolve("Sibling Vengeance Mark")
        output_id = mark["mechanic_id"] if mark else None
        selection = {"scope": "field", "bearer": "include", "limit": 1,
                     "eligibility": _fact("status_ids", record["mechanic_id"], "contains"),
                     "priorities": [{"status_axis": {"id": record["mechanic_id"], "axis": "stack"}, "direction": "desc"},
                                    {"field": "hp_ratio", "direction": "desc"}]}
        yield _supported_clause("apply" if output_id else "select_status_recipient", "turn_end", source, lines[3],
                                covered_clauses=[lines[4]], amount=1, mechanic_id=output_id, destination_label="Sibling Vengeance Mark",
                                recipient="marked_field_unit", at="next_turn",
                                recipient_selection=selection, inputs=("recipient_pool",), catalog_projection_only=True,
                                blocked_fields=["sibling_vengeance_mark_id_and_axis"] if not output_id else [])
    if tag == "HeishouSynergy" and lines and lines[-1] == "At 5+ Stack, gain 1 Damage Up and apply 1 Offense Level Up to all Heishou Pack Identities":
        yield _project_steps(source, "status_active", [lines[-1]], [
            {"action": "generate", "mechanic_id": "status:AttackDmgUp", "unit": "count", "amount": 1, "recipient": "bearer"},
            {"action": "apply", "mechanic_id": "status:AttackUp", "unit": "potency", "amount": 1, "recipient": "faction_allies",
             "recipient_selection": {"scope": "ally", "bearer": "include",
                                     "eligibility": _fact("factions", "Heishou Pack", "contains")}},
        ], condition_tree=_fact("stack", 5, "ge"), inputs=("stack", "recipient_pool"), blocked_fields=["grant_or_refresh_timing"])
    if tag in {"ForwardToTheBoundKing", "ForwardToTheKing"} and len(lines) == 1 and "2 other attackable enemies with the least HP" in lines[0]:
        percent = int(re.search(r"inflict (100|50)% of the resulting Coin value", lines[0])[1])
        yield _supported_clause("additional_skill_damage", "on_hit", source, lines[0], recipient="other_enemies", unit="hp",
                                based_on="resulting_coin_value", arithmetic={"multiplier": percent, "divisor": 100},
                                damage_source="attack_skill_affinity_and_type", condition_tree=_fact("attack_weight", 1),
                                recipient_selection={"scope": "enemy", "bearer": "include", "limit": 2,
                                                     "exclude_fact": "hit_target_id", "eligibility": _fact("attackable", True),
                                                     "priorities": [{"field": "hp", "direction": "asc"}]},
                                inputs=("attack_weight", "resulting_coin_value", "hit_target_id", "recipient_pool"),
                                blocked_fields=["damage_rounding_and_resistance_stage"])
    if tag == "AlriuneEGOThey" and len(lines) == 5 and "3 other random allies" in lines[2]:
        for focused in (True, False):
            yield _supported_clause("apply", "tremor_burst_received", source, lines[2], recipient="other_allies",
                                    mechanic_id=record["mechanic_id"], amount_range=[1, 2], unit="stack",
                                    condition_tree=_fact("bearer_is_abnormality", focused),
                                    recipient_selection={"scope": "own_part" if focused else "ally", "bearer": "exclude",
                                                         "limit": 3, "random": True},
                                    inputs=("bearer_is_abnormality", "bearer_id", "recipient_pool"), catalog_projection_only=True)
        yield _supported_clause("increase", "sinking_damage_received", source, lines[1], recipient="bearer", amount=1, unit="stack")
    if tag == "UninvitedGuestPersonality" and len(lines) == 4 and lines[1].startswith("Upon death, the last attacker heals 3 SP; then,"):
        identifier = record["mechanic_id"]
        yield _project_steps(source, "bearer_defeated", [lines[1]], [
            {"action": "heal", "recipient": "last_attacker", "unit": "sp", "amount": 3},
            {"action": "transfer_status", "recipient": "other_allies", "mechanic_id": identifier, "unit": "stack",
             "amount": 2, "after": 0, "recipient_selection": {"scope": "ally", "bearer": "exclude", "limit": 1, "random": True,
                                                             "eligibility": {"not": _fact("status_ids", identifier, "contains")}}},
        ], inputs=("bearer_id", "recipient_pool"), blocked_fields=["behavior_without_last_attacker"])
    if tag == "Emptiness" and len(lines) == 4:
        for index, mechanic, amount, cap_fact, unit, basis, arithmetic in (
            (1, "status:RedEyeFirst", "red_eyes_gained", "red_eyes_heals_this_turn", "hp", "max_hp",
             {"multiplier_formula": {"based_on": "red_eyes_gained", "multiplier": 1}, "divisor": 100}),
            (2, "status:PenanceFirst", "penitence_gained", "penitence_heals_this_turn", "sp", "penitence_gained", {"divisor": 2}),
        ):
            if selection := source_ally_selection(lines[index]):
                gate = {"all": [_fact("gained_resource_id", mechanic), _fact(amount, 0, "gt"),
                                _fact("from_bearer_base_skill", True), _fact(cap_fact, 2, "lt")]}
                yield _supported_clause("heal", "resource_gain_resolved", source, lines[index], recipient="bearer_and_ally",
                                        based_on=basis, amount_basis="unrounded_formula", arithmetic=arithmetic, unit=unit, resource_id=mechanic,
                                        limit=2, limit_period="turn", condition_tree=gate, recipient_selection=selection,
                                        inputs=("gained_resource_id", amount, basis, "from_bearer_base_skill", cap_fact, "bearer_id", "recipient_pool"),
                                        blocked_fields=["healing_rounding", "coincident_recipient_policy"])
    if tag == "SheutFracture":
        transfer = next((line for line in lines if line.startswith("If the unit that has this effect dies, transfer half")), None)
        if transfer and (selection := source_ally_selection(transfer)):
            yield _supported_clause("transfer_status", "bearer_defeated", source, transfer, recipient="other_ally",
                                    based_on="stack", arithmetic={"floor_divisor": 2}, unit="stack", mechanic_id=record["mechanic_id"],
                                    recipient_selection={**selection, "bearer": "exclude"}, inputs=("stack", "bearer_id", "recipient_pool"))
    if tag in {"GazeRyoshu", "ContemptRyoshu"}:
        transfer = next((line for line in lines if line.startswith("On death, transfers to this unit's ally")), None)
        if transfer:
            ids = ("status:GazeRyoshu", "status:ContemptRyoshu")
            unmarked = {"not": {"any": [_fact("status_ids", key, "contains") for key in ids]}}
            for focused in (False, True):
                yield _supported_clause("transfer_status", "bearer_defeated", source, transfer, mechanic_id=record["mechanic_id"],
                                        recipient="own_part" if focused else "other_allies",
                                        condition_tree={"all": [_fact("focused_encounter", focused),
                                                                _fact("killed_by_cascading_gaze_skill", False)]},
                                        recipient_selection={"scope": "own_part" if focused else "ally", "bearer": "exclude", "limit": 1,
                                                             "priorities": [{"predicate": unmarked, "direction": "desc"}]},
                                        inputs=("recipient_pool", "bearer_id", "focused_encounter", "killed_by_cascading_gaze_skill"),
                                        blocked_fields=["relative_priority_among_marked_units", "quantity_transferred"])
        if tag == "ContemptRyoshu" and "Targets that have Contempt cannot gain Gaze" in lines:
            yield _supported_clause("prevent_status_gain", "status_application", source,
                                    "Targets that have Contempt cannot gain Gaze", mechanic_id="status:GazeRyoshu",
                                    recipient="bearer", condition_tree={"all": [
                                        _fact("applied_status_id", "status:GazeRyoshu"),
                                        _fact("application_recipient_id", "bearer_id", "same_as"),
                                    ]}, inputs=("applied_status_id", "application_recipient_id", "bearer_id"))
            end = "Turn End: Expires; then, this unit gains 7 Gaze next turn"
            if end in lines:
                yield _project_steps(source, "turn_end", [end], [
                    {"action": "expire", "mechanic_id": record["mechanic_id"], "recipient": "bearer"},
                    {"action": "generate", "mechanic_id": "status:GazeRyoshu", "recipient": "bearer",
                     "amount": 7, "unit": "stack", "at": "next_turn", "after": 0},
                ])


def _variant_family(dictionary, parent):
    return [parent, *sorted(key for key, row in dictionary.records.items()
                            if any(item.get("relation") == "unique_variant" and item.get("mechanic_id") == parent
                                   for item in row["related"] if isinstance(item, dict)))]


def _mechanic_action(fact, ids, actions, axes=None):
    return {"mechanic_action": {"fact": fact, "mechanic_ids": ids, "actions": actions, "axes": axes}}


def _application_gate(mechanic, axis, recipient_fact="hit_target_id"):
    return [_fact("applied_status_id", mechanic), _fact("applied_status_axis", axis),
            _fact("application_recipient_id", recipient_fact, "same_as")]


def _cross_mechanic_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag in {"FasciaPersonality", "TibiaPersonality"} and lines[:4] == [
        "Apply the following effects to this unit's Base Attack Skills and Clashable Counter Skill based on Corpus Ingredient Potency:",
        "1+ : Base Power +1", "2+ : If the enemy has Bleed or 'Unique Bleed', deal +10% damage",
        "3+ : Inflict +1 more Bleed Potency and Count",
    ]:
        skill_gate = _fact("skill_category", ["base_attack", "clashable_counter"], "in")
        operands = ("skill_category", "corpus_ingredient_potency")
        for line in (lines[1], *lines[4:]):
            if match := re.fullmatch(r"(\d+)\+ : Base Power \+1", line):
                gate = {"all": [skill_gate, _fact(operands[1], int(match[1]), "ge")]}
                yield _supported_clause("modify_stat", "skill_roll", source, line, parameter="base_power", amount=1, recipient="bearer",
                                        covered_clauses=[lines[0]], condition_tree=gate, inputs=operands, resource_id="status:ChargeBodyArt")
        bleed = _variant_family(dictionary, "status:Laceration")
        damage_gate = {"all": [skill_gate, _fact(operands[1], 2, "ge"), _fact("target_is_enemy", True),
                               {"any": [_fact("target_status_ids", identifier, "contains") for identifier in bleed]}]}
        yield _supported_clause("modify_damage", "attack_hit", source, lines[2], amount=10, unit="percent", recipient="target",
                                delivery_scope="outgoing", condition_tree=damage_gate, resource_id="status:ChargeBodyArt",
                                inputs=(*operands, "target_is_enemy", "target_status_ids"),
                                blocked_fields=["damage_modifier_layer"])
        for axis in ("potency", "count"):
            gate = {"all": [skill_gate, _fact(operands[1], 3, "ge"), *_application_gate("status:Laceration", axis)]}
            yield _supported_clause("amplify_status_application", "status_application", source, lines[3], amount=1, unit=axis,
                                    mechanic_id="status:Laceration", recipient="target", resource_id="status:ChargeBodyArt",
                                    requires_same_target=True, requires_additional_application=True, condition_tree=gate,
                                    inputs=(*operands, "applied_status_id", "applied_status_axis", "application_recipient_id", "hit_target_id"))
    if tag == "ChargedSting" and len(lines) == 4 and "including 'Unique Charge'" in lines[0]:
        actions = "skill_mechanic_actions"
        participates = _mechanic_action(actions, _variant_family(dictionary, "status:Charge"), ["gain", "consume"], ["count"])
        for envy, scale, line in ((False, 4, lines[0]), (True, 8, lines[1])):
            yield _supported_clause("modify_damage", "attack_hit", source, line, unit="percent", recipient="bearer",
                                    delivery_scope="incoming", based_on="stack", arithmetic={"multiplier": scale}, maximum_amount=5 * scale,
                                    condition_tree={"all": [participates, _fact("attacking_skill_is_envy", envy)]},
                                    inputs=("stack", actions, "attacking_skill_is_envy"), status_family="status:Charge",
                                    blocked_fields=["damage_modifier_layer"])
        loss_gate = {"all": [participates, _fact("bearer_was_hit_by_qualifying_skill", True),
                             _fact("decay_window", ["attack_end", "turn_end"], "in"),
                             _fact("charged_sting_loss_already_resolved_for_hit", False),
                             {"not": {"all": [_fact("attacking_skill_is_base_attack", True),
                                              _fact("attacking_skill_inflicts_charged_sting", True)]}}]}
        yield _supported_clause("decrease", "charged_sting_decay_check", source, lines[3], unit="stack", amount=1, recipient="bearer",
                                condition_tree=loss_gate, inputs=(actions, "bearer_was_hit_by_qualifying_skill", "decay_window",
                                "charged_sting_loss_already_resolved_for_hit", "attacking_skill_is_base_attack",
                                "attacking_skill_inflicts_charged_sting"), blocked_fields=["attack_end_vs_turn_end_and_multi_hit_grouping"])
    if tag in {"EngageToBattle", "FaubismMaskMeursault", "DuelSousTemoinsEast", "OutisNoHat", "TransformSinclair"}:
        yield from _status_amplification_rules(record)
    if tag == "TransformSinclair" and len(lines) == 9 and lines[-1].startswith(
        "If there is not enough Charge Count to activate the effects of Skills that consume Charge Count"
    ):
        charge = "status:Charge"
        missing = "charge_count_shortfall"
        gate = {"all": [_fact("skill_user_factions", "Le Rouge", "contains"),
                        _fact("skill_spend_mechanic_id", charge), _fact("skill_spend_axis", "count"), _fact(missing, 0, "gt"),
                        _fact("buffet_available", missing, "ge_fact")]}
        spent = {**_resource_change("noble_dignity_buffet_spent", "status:DinnerField", "value", "consume", origin="noble_dignity"),
                 "execution_fact": "skill_execution_id", "owner_fact": "skill_user_id", "maximum_amount_fact": missing}
        yield _project_steps(source, "skill_resource_check", [lines[-1]], [
            {"action": "request_spend", "mechanic_id": "status:DinnerField", "unit": "value",
             "recipient": "shared_battlefield", "based_on": missing},
        ], condition_tree=gate, inputs=("skill_user_factions", "skill_spend_mechanic_id", "skill_spend_axis", missing, "buffet_available"),
                             blocked_fields=["partial_payment_policy", "eligibility_of_unique_charge_pools"])
        partial_gate = [*gate["all"][:-1], _fact("buffet_available", 0, "gt"), _fact("buffet_available", missing, "lt_fact")]
        yield _rule("partial_refill_policy_unknown", "skill_resource_check", source=source, source_text=lines[-1],
                    executable=project_status_rule, condition_tree={"all": partial_gate}, recipient="skill_user",
                    inputs=tuple(item["fact"] for item in partial_gate), blocked_fields=["partial_payment_policy"])
        yield _supported_clause("generate", "resource_consumption_resolved", source, lines[-1], mechanic_id=charge,
                                recipient="skill_user", unit="count", based_on_resolved_change=spent,
                                condition_tree={"all": [_fact("skill_user_factions", "Le Rouge", "contains"),
                                                        _fact(missing, 0, "gt"), _resolved_gate(spent)]},
                                inputs=("skill_user_factions", missing, "skill_execution_id", "skill_user_id", "noble_dignity_buffet_spent"),
                                blocked_fields=["partial_payment_policy"])
        yield _supported_clause("modify_stat", "stat_check", source, lines[7], covered_clauses=[lines[6]],
                                parameter="speed_bounds", amount=1, recipient="all_le_rouge_allies",
                                recipient_selection={"scope": "ally", "bearer": "include",
                                                     "eligibility": _fact("factions", "Le Rouge", "contains")},
                                inputs=("bearer_id", "recipient_pool"))
        yield _supported_clause("modify_stat", "stat_check", source, lines[4], parameter="speed_bounds",
                                amount=1, recipient="bearer", blocked_fields=["self_and_le_rouge_speed_overlap"])
    if tag in {"PersonalityCharge", "PersonalityBreath", "PersonalityVibration"} and len(lines) == 1:
        fact = "base_attack_mechanic_actions"
        if tag == "PersonalityCharge":
            gate = _mechanic_action(fact, _variant_family(dictionary, "status:Charge"), ["apply", "gain", "consume"])
        elif tag == "PersonalityBreath":
            gate = _mechanic_action(fact, ["status:Breath"], ["apply", "gain"], ["potency", "count"])
        else:
            tremor = _variant_family(dictionary, "status:Vibration")
            gate = {"any": [_mechanic_action(fact, tremor[:1], ["apply"], ["potency", "count"]),
                            _mechanic_action(fact, tremor[1:], ["apply"])]}
        yield _supported_clause("qualify_mechanic_role", "identity_mechanic_role_check", source, lines[0], recipient="identity",
                                condition_tree=gate, inputs=(fact,))


def _status_amplification_rules(record):
    tag, source, lines = record["source_key"], record["source"], record["clauses"]
    # Each entry records the original beneficiary and the action being amplified.
    for index, line in enumerate(lines):
        if line == "Bleed Potency and Count inflicted using this unit's Skill or Coin effects: +1":
            bonuses = [("status:Laceration", axis) for axis in ("potency", "count")]
            gates, inputs = [_fact("from_bearer_skill_or_coin", True)], ("from_bearer_skill_or_coin",)
        elif line == "Inflict +1 more Bleed and Sinking Potency with Base Skills":
            bonuses = [("status:Laceration", "potency"), ("status:Sinking", "potency")]
            gates, inputs = [_fact("from_bearer_base_skill", True)], ("from_bearer_base_skill",)
        elif match := re.fullmatch(r"At (2|3)\+ Stack, Base Skills gain \+1 more Poise (Potency|Count)", line):
            bonuses = [("status:Breath", match[2].lower())]
            gates, inputs = [_fact("stack", int(match[1]), "ge"), _fact("from_bearer_base_skill", True)], ("stack", "from_bearer_base_skill")
        elif line == "If this unit has Haste, gain +1 more Tremor Count from its Base Skills":
            bonuses = [("status:Vibration", "count")]
            gates = [_fact("bearer_status_ids", "status:Agility", "contains"), _fact("from_bearer_base_skill", True)]
            inputs = ("bearer_status_ids", "from_bearer_base_skill")
        elif tag == "TransformSinclair" and line == "3+: Base Skills inflict +1 more Bleed Potency and Count":
            bonuses = [("status:Laceration", axis) for axis in ("potency", "count")]
            gates, inputs = [_fact("pulsation_potency", 3, "ge"), _fact("from_bearer_base_skill", True)], ("pulsation_potency", "from_bearer_base_skill")
        else:
            continue
        self_gain = tag in {"DuelSousTemoinsEast", "OutisNoHat"}
        recipient_fact = "bearer_id" if self_gain else "hit_target_id"
        for mechanic, axis in bonuses:
            yield _supported_clause("amplify_status_application", "status_application", source, line, mechanic_id=mechanic, amount=1,
                                    unit=axis, recipient="bearer" if self_gain else "target", requires_same_target=not self_gain,
                                    requires_additional_application=True, condition_tree={"all": [*gates, *_application_gate(mechanic, axis, recipient_fact)]},
                                    inputs=(*inputs, "applied_status_id", "applied_status_axis", "application_recipient_id", recipient_fact),
                                    covered_clauses=[lines[0]] if tag == "TransformSinclair" and index else [])


def _linked_mark_rules(record):
    lines, source = record.get("clauses", ()), record["source"]
    tag = record["source_key"]
    if tag not in {"DianxueHongLu", "DianxueDonQuixote", "ConcentratedAttackMeursault"}:
        return
    focused = tag == "ConcentratedAttackMeursault"
    header = lines[1]
    gate_inputs = ("marked_locus_id", "skill_target_locus_id", "status_inflicter_id", "skill_actor_id", "stack")
    gates = [_fact("marked_locus_id", "skill_target_locus_id", "same_as"), _fact("status_inflicter_id", "skill_actor_id", "same_as")]
    if focused:
        gates.append(_fact("focused_encounter", True))
        gate_inputs += ("focused_encounter",)
    for line in lines[2:]:
        if match := re.fullmatch(r"([1-3])x Stack: Gain (.+)", line):
            for power in re.findall(r"(Base|Clash|Coin) Power \+1", match[2]):
                yield _supported_clause("modify_stat", "skill_roll", source, line, amount=1, parameter=f"{power.lower()}_power",
                                        recipient="status_inflicter", requires_same_target=True,
                                        condition_tree={"all": [*gates, _fact("stack", int(match[1]))]},
                                        inputs=gate_inputs, covered_clauses=lines[:2] if focused else [header])
        elif "different target (or a different Part)" in line or line == "Expires if the unit that inflicted Focused Attack inflicts it on a different Slot.":
            expiry = {"all": [_fact("new_inflicter_id", "status_inflicter_id", "same_as"),
                              {"not": _fact("new_mark_locus_id", "marked_locus_id", "same_as")}]}
            yield _supported_clause("expire", "same_status_reapplied", source, line, recipient="marked_locus", condition_tree=expiry,
                                    inputs=("new_inflicter_id", "status_inflicter_id", "new_mark_locus_id", "marked_locus_id"))
        elif line == "Replaced when another unit inflicts Nerve Strike (Stacks are preserved)" or line.startswith(
            "Replaced if a different unit inflicts Focused Attack"
        ):
            replace = {"all": [{"not": _fact("new_inflicter_id", "status_inflicter_id", "same_as")},
                               _fact("new_mark_locus_id", "marked_locus_id", "same_as")]}
            yield _supported_clause("replace_mark", "same_status_reapplied", source, line, recipient="marked_locus",
                                    condition_tree=replace, preserve=["stack"] if not focused else None,
                                    inputs=("new_inflicter_id", "status_inflicter_id", "new_mark_locus_id", "marked_locus_id",
                                            *(() if focused else ("stack",))),
                                    blocked_fields=["stack_after_replacement"] if focused else [])
        elif focused and line.startswith("Expires if, for a turn"):
            yield _supported_clause("expire", "turn_end", source, line, recipient="marked_slot",
                                    condition_tree=_fact("inflicter_hit_marked_slot_this_turn", False),
                                    inputs=("inflicter_hit_marked_slot_this_turn",))


def _remaining_source_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    for line in lines:
        if line == "Defense Skill Final Power +1":
            yield _supported_clause("modify_stat", "skill_roll", source, line, amount=1, parameter="final_power", recipient="bearer",
                                    condition_tree=_fact("is_defense_skill", True), inputs=("is_defense_skill",))
        elif line == "This effect expires at Turn End or Attack End of the following: 'Rules of the Backstreets'":
            yield _supported_clause("expire", "turn_end", source, line, recipient="bearer")
            yield _supported_clause("expire", "attack_end", source, line, recipient="bearer",
                                    condition_tree=_fact("skill_name", "Rules of the Backstreets"), inputs=("skill_name",))
        elif line == "Raise the Power of Plus Coins by the effect’s Count.":
            yield _supported_clause("modify_stat", "coin_roll", source, line, based_on="count", parameter="coin_power",
                                    condition_tree=_fact("coin_power_sign", "plus"), recipient="bearer", inputs=("count", "coin_power_sign"))
        elif line == "In focused encounters, slots with higher Aggro values are more likely to be targeted by enemies.":
            yield _supported_clause("prioritize_target_by_aggro", "enemy_target_selection", source, line, recipient="skill_slot",
                                    based_on="slot_aggro", condition_tree=_fact("focused_encounter", True),
                                    inputs=("focused_encounter", "slot_aggro"), blocked_fields=["targeting_probability_and_ties"])
        elif line == "If target has 5+ types of negative effects, Clash Power +1, deal +10% damage":
            gate = _fact("target_distinct_negative_status_count", 5, "ge")
            yield _supported_clause("modify_stat", "clash_start", source, line, amount=1, parameter="clash_power", recipient="bearer",
                                    condition_tree=gate, inputs=("target_distinct_negative_status_count",))
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=10, unit="percent", recipient="bearer",
                                    delivery_scope="outgoing", condition_tree=gate, inputs=("target_distinct_negative_status_count",),
                                    blocked_fields=["damage_modifier_layer"])
        elif line == "If this unit's Speed is faster than the target's, deal +(Speed difference x 3)% damage (max 15%)":
            yield _supported_clause("modify_damage", "attack_hit", source, line, based_on="speed_difference", unit="percent",
                                    arithmetic={"multiplier": 3}, maximum_amount=15, recipient="bearer", delivery_scope="outgoing",
                                    condition_tree=_fact("speed_difference", 0, "gt"), inputs=("speed_difference",),
                                    blocked_fields=["damage_modifier_layer"])
        elif line == "Attack End: If the main target is an enemy, inflict Sinking Potency equal to Stack":
            yield _supported_clause("apply", "attack_end", source, line, based_on="stack", unit="potency", mechanic_id="status:Sinking",
                                    recipient="main_target", condition_tree=_fact("main_target_is_enemy", True),
                                    inputs=("stack", "main_target_is_enemy"), catalog_projection_only=True)
        elif line == 'If all other allied Identities that have "Dawn Office" are defeated, expires' or line == (
            'Turn Start: If all other allied Identities that have "Dawn Office" are defeated, expires'
        ):
            yield _supported_clause("expire", "turn_start", source, line, recipient="bearer",
                                    condition_tree=_fact("all_other_dawn_office_allies_defeated", True), inputs=("all_other_dawn_office_allies_defeated",))
        elif line == "If there are no Trussed targets, expires":
            yield _supported_clause("expire", "status_presence_check", source, line, recipient="bearer",
                                    condition_tree=_fact("trussed_target_count", 0), inputs=("trussed_target_count",),
                                    blocked_fields=["expiry_check_timing"])
        elif line == "Inflict 1 Bleed On Hit with Slash Skills":
            yield _supported_clause("apply", "on_hit", source, line, amount=1, mechanic_id="status:Laceration", recipient="target",
                                    condition_tree=_fact("physical_type", "slash"), inputs=("physical_type",),
                                    blocked_fields=["bleed_application_axis"], catalog_projection_only=True)
        elif match := re.fullmatch(r"Final Power \+1 for Base Skills for every (\d+) Stack \(max (\d+)\)", line):
            yield _supported_clause("modify_stat", "skill_roll", source, line, based_on="stack", parameter="final_power", recipient="bearer",
                                    arithmetic={"exact_group_size": int(match[1])}, maximum_amount=int(match[2]),
                                    condition_tree=_fact("is_base_skill", True), inputs=("stack", "is_base_skill"),
                                    blocked_fields=["non_multiple_group_rounding"])
        elif line == "Envy Skills and Blunt Skills deal +5% damage for every Stack (max 50%)":
            gate = {"any": [_fact("sin_affinity", "envy"), _fact("physical_type", "blunt")]}
            yield _supported_clause("modify_damage", "attack_hit", source, line, based_on="stack", unit="percent",
                                    arithmetic={"multiplier": 5}, maximum_amount=50, recipient="bearer", delivery_scope="outgoing",
                                    condition_tree=gate, inputs=("stack", "sin_affinity", "physical_type"),
                                    blocked_fields=["damage_modifier_layer", "envy_and_blunt_overlap_policy"])
        elif line == "Envy Base Skills deal +20% damage":
            gate = {"all": [_fact("sin_affinity", "envy"), _fact("is_base_skill", True)]}
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=20, unit="percent", recipient="bearer",
                                    delivery_scope="outgoing", condition_tree=gate, inputs=("sin_affinity", "is_base_skill"),
                                    blocked_fields=["damage_modifier_layer"])
        elif line == "Base Skills gain Final Power +1":
            yield _supported_clause("modify_stat", "skill_roll", source, line, amount=1, parameter="final_power", recipient="bearer",
                                    condition_tree=_fact("is_base_skill", True), inputs=("is_base_skill",))
        elif match := re.fullmatch(r"Gain (\d+) (Slash Power Up) and (\d+) (Slash DMG Up) for the duration of this Encounter", line):
            for amount, name in ((match[1], match[2]), (match[3], match[4])):
                target = dictionary.resolve(name)
                if target:
                    yield _supported_clause("apply_ongoing_status_buff", "status_active", source, line, amount=int(amount), mechanic_id=target["mechanic_id"],
                                            unit=target["units"][0] if len(target["units"]) == 1 else None,
                                            recipient="bearer", period="encounter", blocked_fields=["buff_refresh_timing"])
    if tag == "GrudgePersonal" and len(lines) == 3 and lines[1].startswith('"To Claim Their Bones" gains (Stack / 100)'):
        yield _supported_clause("modify_stat", "skill_roll", source, lines[1], based_on="stack", parameter="final_power", recipient="bearer",
                                arithmetic={"floor_divisor": 100}, maximum_amount=6,
                                condition_tree=_fact("skill_name", "To Claim Their Bones"), inputs=("stack", "skill_name"))
        yield _project_steps(source, "on_hit", [lines[2]], [
            {"action": "modify_damage", "recipient": "bearer", "unit": "percent", "delivery_scope": "outgoing",
             "based_on": "stack", "arithmetic": {"divisor": 10}},
            {"action": "expire", "recipient": "bearer", "mechanic_id": record["mechanic_id"], "after": 0},
        ], condition_tree={"all": [_fact("skill_name", ["Yield My Flesh", "To Claim Their Bones"], "in"), _fact("final_coin_hit", True)]},
                             inputs=("stack", "skill_name", "final_coin_hit"), blocked_fields=["damage_modifier_layer"])


def _remaining_lifecycle_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag in {"IndexPrescript_Base", "IndexPrescript_Base_2nd"} and len(lines) == 1:
        line = lines[0]
        if match := re.fullmatch(r"Receive '?(.+?)'? under specific conditions", line):
            yield _supported_clause("receive_named_prescript", "prescript_receive_check", source, line, recipient="bearer",
                                    destination_label=match[1], condition_tree=_fact("prescript_source_conditions_met", True),
                                    inputs=("prescript_source_conditions_met",), blocked_fields=["prescript_activation_conditions"])
    if tag == "StackYisangSpecialSkill" and len(lines) == 4 and lines[1] == "Can be gained up to (Unlock stage + 2) Stack per turn":
        yield _supported_clause("enable_linked_skill", "turn_start", source, lines[0], recipient="bearer", condition_tree=_fact("stack", 9),
                                inputs=("stack",), blocked_fields=["linked_skill_identifier_and_replacement_scope"])
        yield _supported_clause("set_generation_limit", "generation_limit_check", source, lines[1], recipient="bearer", unit="stack",
                                based_on="unlock_stage", arithmetic={"offset": 2}, period="turn", inputs=("unlock_stage",))
        yield _supported_clause("set_status_cap", "status_cap_check", source, lines[3], recipient="bearer", unit="stack", maximum=8,
                                condition_tree=_fact("unlock_stage", 2, "lt"), inputs=("unlock_stage",))
    if tag == "ObedienceGregBigBird" and len(lines) == 4 and lines[0] == "Before Attack, activate the following effects:":
        attack_event = "before_attack"
        plus = _fact("coin_skill_sign", "plus")
        yield _supported_clause("heal", attack_event, source, lines[1], amount=4, unit="sp", recipient="bearer",
                                condition_tree={"all": [plus, _fact("bearer_at_max_sp", False)]}, inputs=("coin_skill_sign", "bearer_at_max_sp"),
                                covered_clauses=[lines[0]])
        yield _supported_clause("generate", attack_event, source, lines[1], amount=2, unit="potency", mechanic_id="status:AttackUp",
                                recipient="bearer", at="next_turn", condition_tree={"all": [plus, _fact("bearer_at_max_sp", True)]},
                                inputs=("coin_skill_sign", "bearer_at_max_sp"), catalog_projection_only=True)
        yield _supported_clause("decrease", attack_event, source, lines[2], based_on="sp", unit="sp",
                                arithmetic={"offset": 40}, minimum_amount=0, maximum_amount=8, recipient="bearer",
                                condition_tree=_fact("coin_skill_sign", "minus"), inputs=("coin_skill_sign", "sp"))
        yield _supported_clause("expire", "after_before_attack_effects", source, lines[3], recipient="bearer")
    if tag == "BattleFieldKnow" and len(lines) == 10 and "Stack immediately before Skill Use" in lines[-1]:
        yield _supported_clause("generate", "bearer_stack_gain", source, lines[1], amount=1, unit="count",
                                mechanic_id="status:Breath", recipient="bearer", catalog_projection_only=True)
        yield _supported_clause("generate", "turn_end", source, lines[2], based_on="stack", unit="count",
                                mechanic_id="status:Breath", recipient="bearer", inputs=("stack",), catalog_projection_only=True)
        recover = {"all": [_fact("bearer_is_staggered", True), _fact("forced_stagger", False), _fact("recoveries_in_encounter", 2, "lt")]}
        yield _supported_clause("recover_from_stagger", "turn_start", source, lines[3], recipient="bearer",
                                limit=2, limit_period="encounter", condition_tree=recover,
                                inputs=("bearer_is_staggered", "forced_stagger", "recoveries_in_encounter"))
        scope = ("is_base_attack_skill", "stack_before_skill_use")
        for index, minimum in ((5, 2), (7, 4)):
            gate = {"all": [_fact(scope[0], True), _fact(scope[1], minimum, "ge"), _fact("coin_count", 0, "gt")]}
            yield _supported_clause("modify_damage", "on_use", source, lines[index], amount=30, amount_basis="floor_quotient",
                                    divisor_fact="coin_count", unit="percent", recipient="bearer", delivery_scope="outgoing",
                                    condition_tree=gate, inputs=(*scope, "coin_count"), covered_clauses=[lines[4], lines[-1]],
                                    blocked_fields=["damage_modifier_layer"])
        tier_three = {"all": [_fact(scope[0], True), _fact(scope[1], 3, "ge")]}
        yield _supported_clause("modify_stat", "coin_roll", source, lines[6], amount=1, parameter="coin_power", recipient="bearer",
                                condition_tree={"all": [_fact(scope[0], True), _fact("stack", 3, "ge")]}, inputs=(scope[0], "stack"))
        yield _supported_clause("convert_coins", "on_use", source, lines[6], selector="final_coin", mechanic_id="status:SuperCoin",
                                recipient="bearer", condition_tree=tier_three, inputs=scope)
        yield _supported_clause("modify_resistance", "attack_start", source, lines[8],
                                amount=0.1, parameter="pierce", recipient="target", activation_window="attack_start_to_attack_end",
                                condition_tree={"all": [_fact(scope[0], True), _fact("stack", 5, "ge")]}, inputs=(scope[0], "stack"))
    if tag in {"Curse", "LivingSpecimenPersonality"}:
        curse = tag == "Curse"
        choices = []
        options = lines[1].rstrip(".").split("/") if curse and len(lines) == 2 else lines[2:] if not curse else []
        for option in options:
            if match := re.fullmatch(r"(\d+) (.+?)( Potency)?", option):
                related = dictionary.resolve(match[2])
                if related:
                    unit = "potency" if match[3] else related["units"][0] if len(related["units"]) == 1 else None
                    choices.append({"mechanic_id": related["mechanic_id"], "unit": unit, "amount": int(match[1])})
        if choices and len(choices) == len(options):
            gate = {} if curse else {"condition_tree": {"all": [_fact("bleed_from_enemy_attack_skill", True),
                                                                _fact("source_activations_this_skill", 1, "lt")]},
                                     "limit": 1, "limit_period": "skill",
                                     "inputs": ("bleed_from_enemy_attack_skill", "source_activations_this_skill")}
            yield _project_steps(source, "turn_end" if curse else "bleed_gained", [*lines] if curse else lines[1:], [
                {"action": "choose_status_application", "recipient": "bearer", "choice_options": choices, "at": "next_turn", "random": True},
                {"action": "decrease", "recipient": "bearer", "amount": 1, "unit": "count" if curse else "stack",
                 **({"after": 0} if curse else {})},
            ], **gate, blocked_fields=["unspecified_application_axis"] if any(row["unit"] is None for row in choices) else [])
    if tag == "ThankyouDocentRodion" and len(lines) == 3 and lines[1] == (
        "Turn Start: Randomly gain 1 Offense Level Up or 1 Defense Level Up for every Stack (max 3 times)"
    ):
        yield _supported_clause("choose_status_application", "turn_start", source, lines[1], recipient="bearer",
                                based_on="stack", maximum_amount=3, unit="activation", random=True,
                                choice_options=[{"mechanic_id": key, "unit": "potency", "amount": 1}
                                                for key in ("status:AttackUp", "status:DefenseUp")], inputs=("stack",))


def _faction_interaction_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "FocusOnActing" and len(lines) == 7 and lines[1] == "<La Manchaland> Identities only; includes Empowered Skills":
        faction = _fact("bearer_factions", "La Manchaland", "contains")
        scope = ("bearer_factions", "base_skill_slot")
        for index, slots, power, damage in ((2, [1, 2], 1, 5), (3, [3], 2, 10)):
            gate = {"all": [faction, _fact("base_skill_slot", slots, "in")]}
            yield _supported_clause("modify_stat", "skill_roll", source, lines[index], amount=power, parameter="final_power",
                                    recipient="bearer", covered_clauses=[lines[1]], condition_tree=gate, inputs=scope)
            yield _supported_clause("modify_damage", "attack_hit", source, lines[index], based_on="stack", unit="percent",
                                    arithmetic={"multiplier": damage}, maximum_amount=3 * damage, recipient="bearer",
                                    delivery_scope="outgoing", condition_tree=gate, inputs=(*scope, "stack"),
                                    blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("decrease", "attack_end", source, lines[5], covered_clauses=[lines[4]], amount=1, unit="stack",
                                recipient="bearer", condition_tree={"all": [faction, _fact("base_skill_slot", 3)]}, inputs=scope)
        lacks_armor = {"all": [faction, {"not": _fact("bearer_status_ids", "status:BloodArmorMeursault", "contains")}]}
        yield _supported_clause("decrease", "turn_start", source, lines[6], amount=1, unit="stack",
                                recipient="bearer", condition_tree=lacks_armor, inputs=("bearer_factions", "bearer_status_ids"))
    if tag == "WarinessHonglu" and len(lines) == 4 and lines[1] == "Lose Offense Level equal to Stack":
        listen = _fact("time_to_listen_present", True)
        yield _supported_clause("modify_stat", "stat_check", source, lines[1], based_on="stack", parameter="offense_level",
                                recipient="bearer", direction="decrease", inputs=("stack",))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[2], based_on="stack", unit="percent",
                                arithmetic={"multiplier": 10}, recipient="bearer", delivery_scope="incoming",
                                condition_tree={"all": [listen, _fact("attacker_factions", "Le Noir", "contains")]},
                                inputs=("stack", "time_to_listen_present", "attacker_factions"), blocked_fields=["damage_modifier_layer"])
        for defeated, action in ((False, "decrease"), (True, "expire")):
            yield _supported_clause(action, "turn_end", source, lines[3], recipient="bearer", amount=1 if not defeated else None,
                                    unit="stack" if not defeated else None,
                                    condition_tree={"all": [listen, _fact("status_inflicter_defeated_or_retreated", defeated)]},
                                    inputs=("time_to_listen_present", "status_inflicter_defeated_or_retreated"),
                                    blocked_fields=["expiry_if_no_time_to_listen_identity"])
    if tag == "RougeFamilySinclair" and len(lines) == 6 and "Full Makeover" in lines[3] and "La Demande" in lines[5]:
        persistence = "le_rouge_ishmael_full_makeover_condition_reached"
        yield _supported_clause("modify_stat", "stat_check", source, lines[3], recipient="bearer", amount=10, unit="percent",
                                parameter="max_hp", condition_tree=_fact(persistence, True), inputs=(persistence,),
                                covered_clauses=lines[:3])
        heal = {"all": [_fact(persistence, True), _fact("base_attack_hit", True), _fact("heals_this_turn", 5, "lt")]}
        yield _supported_clause("heal", "on_hit", source, lines[3], based_on="max_hp", unit="hp", recipient="bearer",
                                arithmetic={"ceiling_divisor": 20}, limit=5, limit_period="turn", condition_tree=heal,
                                inputs=(persistence, "base_attack_hit", "heals_this_turn", "max_hp"))
        la_demande = {"all": [_fact("le_rouge_heathcliff_coin_hit", True), _fact("hitting_skill_name", "La Demande")]}
        yield _supported_clause("generate", "ally_on_hit", source, lines[5], amount=1, unit="count", mechanic_id="status:ChargeRougeAlly",
                                recipient="bearer", condition_tree=la_demande, inputs=("le_rouge_heathcliff_coin_hit", "hitting_skill_name"),
                                covered_clauses=[lines[4]], blocked_fields=["healing_hp_base_and_rounding"], catalog_projection_only=True)


def _compound_status_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "ComboSkill" and len(lines) == 1 and "all types of immobilized states, E.G.O Corrosions, and Staggers" in lines[0]:
        facts = ("pertinent_identity_on_field", "pertinent_identity_alive", "pertinent_identity_immobilized",
                 "pertinent_identity_corroded", "pertinent_identity_staggered")
        gate = {"all": [_fact(facts[0], True), _fact(facts[1], True),
                        {"not": {"any": [_fact(name, True) for name in facts[2:]]}}]}
        yield _supported_clause("enable_linked_effects", "combo_activation_check", source, lines[0],
                                recipient="source_linked_recipient", condition_tree=gate, inputs=facts)
    if tag == "ArcanaQueenOfHate" and len(lines) == 3 and lines[2] == "Turn End: At 3 Stack and with -25 or higher SP, change SP to -25":
        yield _supported_clause("set_value", "turn_end", source, lines[2], amount=-25, unit="sp", parameter="sp", recipient="bearer",
                                condition_tree={"all": [_fact("stack", 3), _fact("sp", -25, "ge")]}, inputs=("stack", "sp"))
    if tag == "BloodArmorMeursault" and len(lines) == 4 and "halve the amount of HP healed" in lines[3]:
        for resonance, multiplier in ((False, 10), (True, 5)):
            heal_gate = {"all": [_fact("bearer_at_max_hp", False), _fact("heals_this_turn", 1, "lt"), _fact("lust_resonance_active", resonance)]}
            arithmetic = {"multiplier": multiplier, "divisor": 100}
            if resonance:
                arithmetic["max_input"] = 400
            yield _supported_clause("heal", "after_skill_attack", source, lines[1], recipient="bearer", unit="hp", based_on="hp_damage_dealt",
                                    arithmetic=arithmetic, maximum_amount=40, condition_tree=heal_gate,
                                    inputs=("bearer_at_max_hp", "heals_this_turn", "lust_resonance_active", "hp_damage_dealt"),
                                    covered_clauses=[lines[3]], blocked_fields=["healing_rounding", "resonance_halving_vs_healing_cap_order"])
        loss_gate = {"all": [_fact("hp_damage_dealt", 0, "gt"), _fact("armor_losses_this_turn", 1, "lt"), _fact("lust_resonance_active", False)]}
        yield _supported_clause("decrease", "attack_end", source, lines[2], recipient="bearer", amount=1, unit="stack",
                                condition_tree=loss_gate, inputs=("hp_damage_dealt", "armor_losses_this_turn", "lust_resonance_active"))
    if tag == "SnipingArrowMode" and len(lines) == 5 and 'to "Bow\'s Glimmer", then uses it at Combat Start' in lines[1]:
        yield _project_steps(source, "combat_start", [lines[0], lines[1]], [
            {"action": "replace_skill", "selector": "leftmost_base_attack", "corresponding_skill": "Bow's Glimmer", "recipient": "bearer"},
            {"action": "use_replaced_skill", "corresponding_skill": "Bow's Glimmer", "recipient": "bearer", "after": 0},
        ], condition_tree=_fact("ego_skill_equipped_at_combat_start", False), inputs=("ego_skill_equipped_at_combat_start",))
        yield _supported_clause("expire", "combat_start", source, lines[4], recipient="bearer",
                                condition_tree=_fact("ego_skill_equipped_at_combat_start", True), inputs=("ego_skill_equipped_at_combat_start",))
        yield _supported_clause("prevent_stagger", "stagger_check", source, lines[2], recipient="bearer", inputs=("stagger_cause",),
                                condition_tree=_fact("stagger_cause", ["damage", "tremor_burst", "raised_stagger_threshold"], "in"))
        yield _supported_clause("suppress_assist_attack", "assist_check", source, lines[3], recipient="bearer")
    if tag == "Discard" and len(lines) == 2 and "Defensive & E.G.O Skills do not count" in lines[0]:
        eligibility = {"all": [_fact("selectable_during_chaining", True), _fact("source_discard_condition_met", True),
                               {"not": _fact("skill_category", ["defense", "ego"], "in")}]}
        yield _supported_clause("discard_skill", "chaining_phase", source, lines[0], covered_clauses=lines,
                                condition_tree=eligibility, inputs=("selectable_during_chaining", "source_discard_condition_met", "skill_category"),
                                selector="eligible_dashboard_skill", recipient="bearer", preserves_upcoming_skills=True,
                                keeps_skill_effects=["discard_effects"], grants_sin=False)
    if tag == "DinnerField" and lines == ["Max Value: 999",
        "This value is increased by (actual HP healed / 10) whenever allies' or enemies' HP is healed on the field",
        "Max 100 per instance of healing", "Rounded up for each instance", "Healing from E.G.O Gifts does not count",
        "This value is shared by all characters", "Resets when moving to a different zone",
    ]:
        yield _supported_clause("increase", "hp_healing_resolved", source, lines[1], based_on="actual_hp_healed", unit="value",
                                mechanic_id=record["mechanic_id"], stock_change=_shared_stock_change(
                                    record, "gain", "hp_healing", "healing_event_id"),
                                arithmetic={"ceiling_divisor": 10}, maximum_amount=100, maximum=999, period="zone",
                                recipient="shared_battlefield", covered_clauses=lines[1:6],
                                condition_tree={"all": [_fact("healing_recipient_on_field", True), _fact("ego_gift_healing", False),
                                                        _fact("actual_hp_healed", 0, "ge")]},
                                inputs=("actual_hp_healed", "healing_recipient_on_field", "ego_gift_healing"))
        yield _supported_clause("reset_value", "zone_change", source, lines[6], unit="value", period="zone",
                                recipient="shared_battlefield", blocked_fields=["reset_value_if_different_from_standard_pool_initialization"])
    if tag == "SwirlingBloodPersonality" and len(lines) == 4 and "all Bleed damage taken by the Shield HP is converted to Bloodfeast" in lines[1]:
        yield _supported_clause("generate", "shield_bleed_damage_resolved", source, lines[1], based_on="shield_bleed_damage",
                                unit="value", mechanic_id="status:BloodDinner", recipient="shared_battlefield", inputs=("shield_bleed_damage",),
                                catalog_projection_only=True)
        if lines[2] == "Gain Shield HP equal to the Stack at the moment of its application":
            yield _supported_clause("generate", "status_applied", source, lines[2], based_on="stack", unit="hp", mechanic_id="combat:shield",
                                    recipient="bearer", inputs=("stack",), granted_by=record["mechanic_id"], catalog_projection_only=True)
    if tag == "NoirShieldUpDonQuixote" and len(lines) == 4 and "(Stack / 5)% of this unit's max HP (rounded down)" in lines[1]:
        yield _supported_clause("generate", "turn_start", source, lines[1], based_on="max_hp", unit="hp", mechanic_id="combat:shield",
                                arithmetic={"multiplier_formula": {"based_on": "stack", "multiplier": 1}, "floor_divisor": 500},
                                recipient="bearer", inputs=("max_hp", "stack"), catalog_projection_only=True)
        if lines[2] == "At 25+ Stack, On Base Attack Skill Use, convert all Coins into Unbreakable Coins":
            yield _supported_clause("convert_coins", "base_attack_skill_use", source, lines[2], selector="all_coins",
                                    mechanic_id="status:SuperCoin", recipient="bearer", condition_tree=_fact("stack", 25, "ge"), inputs=("stack",))
        if lines[3] == "At 40+ Stack, this unit cannot be Staggered (excluding forced Staggers)":
            yield _supported_clause("prevent_stagger", "stagger_check", source, lines[3], recipient="bearer",
                                    condition_tree={"all": [_fact("stack", 40, "ge"), _fact("forced_stagger", False)]},
                                    inputs=("stack", "forced_stagger"))
    if tag == "CountSkillMidOutis" and len(lines) == 4 and "one of the following conditions (once per turn)" in lines[0]:
        triggers = {"any": [_fact("stamp_of_vengeance_used", True),
                            {"all": [_fact("turn_end", True), _fact("envy_absolute_resonance", 6, "ge")]}]}
        yield _supported_clause("decrease", "shared_counter_check", source, lines[0], covered_clauses=lines[:3], amount=1, unit="stack",
                                condition_tree={"all": [_fact("counter_uses_this_turn", 1, "lt"), triggers]}, recipient="bearer",
                                limit=1, limit_period="turn", inputs=("counter_uses_this_turn", "stamp_of_vengeance_used", "turn_end", "envy_absolute_resonance"))
        if lines[3] == 'At 0 Stack, use the "Time to Unpack!" Skill':
            yield _supported_clause("use_skill", "counter_after_change", source, lines[3], recipient="bearer",
                                    corresponding_skill="Time to Unpack!", condition_tree=_fact("stack", 0), inputs=("stack",))
    if len(lines) == 2 and lines[1] == "(0.1 per Stack)" and (match := _RESISTANCE_STACK.fullmatch(lines[0])):
        resistance = match[1].lower()
        if resistance in {"slash", "pierce", "blunt", "wrath", "lust", "sloth", "gluttony", "gloom", "pride", "envy"}:
            yield _supported_clause("modify_resistance", "resistance_query", source, lines[0], covered_clauses=lines,
                                    parameter=resistance, based_on="stack", arithmetic={"divisor": 10},
                                    recipient="bearer", inputs=("stack",))
    if tag == "GainSinStockAdder" and lines == ["Increases the amount of E.G.O resources earned from skills by the effect’s Count for one turn."]:
        yield _supported_clause("increase_skill_sin_gain", "skill_sin_gain", source, lines[0], based_on="count",
                                resource_id="combat:sin_resource", unit="value", duration=1, duration_unit="turn",
                                recipient="bearer", inputs=("count",))
    if tag == "NebulizerExhale" and len(lines) == 3 and lines[1:] == [
        "This effect persists throughout the Encounter",
        "Combat Start: on all allies, including this unit, apply 1 Poise Potency and +1 Poise Count",
    ]:
        yield _project_steps(source, "combat_start", lines[1:], [
            {"action": "apply", "mechanic_id": "status:Breath", "unit": axis, "amount": 1, "recipient": "all_allies_including_bearer"}
            for axis in ("potency", "count")
        ], period="encounter")
    if tag == "NoirScissorAlly" and len(lines) == 2 and lines[1] == (
        "When a target that has this effect is defeated, the unit that inflicted this effect heals 5 SP "
        "and gains 1 Offense Level Up next turn (3 times per turn)"
    ):
        yield _project_steps(source, "marked_target_defeated", [lines[1]], [
            {"action": "heal", "unit": "sp", "amount": 5, "recipient": "status_inflicter"},
            {"action": "generate", "unit": "potency", "amount": 1, "mechanic_id": "status:AttackUp",
             "recipient": "status_inflicter", "at": "next_turn"},
        ], limit=3, limit_period="turn", condition_tree=_fact("source_activations_this_turn", 3, "lt"),
                             inputs=("source_activations_this_turn",), blocked_fields=["cap_sharing_across_marks"])


def _event_label(label):
    return label.lower().replace(" ", "_")


def _stack_lifecycle_rule(record, line):
    source = record["source"]
    event, action, amount, unit = None, None, None, None
    if (match := _TIMED_DELTA.fullmatch(line)) or (match := _TRAILING_TIMED_DELTA.fullmatch(line)):
        event, amount, unit = match["event"], match["amount"], match["unit"]
        action = "increase" if match["verb"].lower() == "gain" else "decrease"
    elif match := _TIMED_REDUCTION.fullmatch(line):
        event, amount, unit = match["event"], match["amount"], match["unit"]
        action = "decrease"
    elif match := _ON_STAT.fullmatch(line):
        event = "Hit Received"
        action, amount, unit = "increase", *match.groups()
    elif match := _RESET_AXIS.fullmatch(line):
        event, unit, amount = match.groups()
        action = "set_value"
    elif (match := _END_REDUCTION.fullmatch(line)) and len(record["units"]) == 1:
        event, action, amount, unit = "Turn End", "decrease", match[1] or match[2], record["units"][0]
    if event:
        return _supported_clause(action, _event_label(event), source, line, amount=int(amount), unit=unit.lower().rstrip("s"),
                                 recipient="bearer")
    return None


def _core_lifecycle(tag, lines, source):
    if tag == "Breath" and len(lines) == 2 and "reducing the Count by 1 if successful" in lines[0]:
        yield _supported_clause("decrease", "on_hit", source, lines[0], amount=1, unit="count",
                                requires={"critical_hit": True}, inputs=("critical_hit",), recipient="bearer", account_count=True)
        yield _supported_clause("decrease", "turn_end", source, lines[1], amount=1, unit="count", recipient="bearer", account_count=True)
    if tag == "Vibration" and len(lines) == 2 and lines[1].startswith("At the end of the turn, reduce"):
        yield _supported_clause("decrease", "turn_end", source, lines[1], amount=1, unit="count", recipient="bearer", account_count=True)
    if tag == "Charge" and len(lines) == 1 and "Its Count can go up to 20. Count lowers by 1" in lines[0]:
        yield _supported_clause("decrease", "turn_end", source, lines[0], amount=1, unit="count", maximum=20,
                                recipient="bearer", account_count=True, blocked_fields=["potency_generation", "skill_specific_spend_and_conversion"])


def _reviewed_status_sequences(record, dictionary):
    source, tag = record["source"], record["source_key"]
    lines = record.get("clauses", ())
    if tag == "KnowledgeExplored" and lines == ["The rank of the last Skill Discarded by the unit with this effect (Base Value: 1)"]:
        yield _supported_clause("set_value", "status_initialized", source, lines[0], amount=1, unit="value", recipient="bearer")
        yield _supported_clause("set_value", "skill_discarded", source, lines[0], based_on="discarded_skill_rank",
                                inputs=("discarded_skill_rank",), unit="value", recipient="bearer")
    if tag == "HystericGauge" and lines == ["Base Stack: 0", "Max Stack: 3", "At Turn End...",
                                         "At 0 or higher SP, lose 1 Stack", "At less than 0 SP, gain 1 Stack"]:
        for operator, action, line in (("ge", "decrease", lines[3]), ("lt", "increase", lines[4])):
            yield _supported_clause(action, "turn_end", source, line, bounds={"sp": {"operator": operator, "amount": 0}},
                                    amount=1, unit="stack", maximum=3, inputs=("sp",), recipient="bearer", covered_clauses=[lines[2]])
    if tag in {"StartXichun", "WaitingXichun"} and lines and lines[1].startswith("Number of turns this unit spent"):
        scope = "active_turns_in_encounter" if tag == "StartXichun" else "retreat_or_backup_turns"
        maximum = 6 if tag == "StartXichun" else 3
        yield _supported_clause("read_counter", "counter_query", source, lines[1], based_on=scope, maximum_amount=maximum,
                                unit="stack", inputs=(scope,), recipient="bearer", period="encounter" if tag == "StartXichun" else None,
                                blocked_fields=[] if tag == "StartXichun" else ["backup_turn_boundary_and_reset"])
    if tag == "CaseOverheating" and lines == ["Max Stack: 1", "Turn End:", "Gain 3 Burn next turn", "This effect expires"]:
        yield _rule("project_sequence", "turn_end", source=source, source_text="\n".join(lines[1:]),
                    executable=project_status_rule, covered_clauses=lines[1:],
                    operations=[{"action": "generate", "amount": 3, "mechanic_id": "status:Combustion", "recipient": "bearer",
                                 "unit": None, "at": "next_turn"}, {"action": "expire", "recipient": "bearer", "at": "turn_end"}],
                    blocked_fields=["burn_gain_axis", "order_between_scheduling_and_expiry_unstated"])
    if tag == "HighVoltageExoshell" and len(lines) == 4 and lines[2].startswith("Turn End: Gain Charge Count equal to Stack"):
        if lines[0] == "Gain (Stack x 5) Shield":
            yield _supported_clause("generate", "shield_grant", source, lines[0], recipient="bearer", based_on="stack",
                                    arithmetic={"multiplier": 5}, unit="hp", mechanic_id="combat:shield", inputs=("stack",),
                                    blocked_fields=["shield_grant_refresh_timing"], catalog_projection_only=True)
        if lines[1] == "If this unit loses (Stack x 5) Shield, lose 1 Stack":
            yield _rule("decrease", "shield_loss", source=source, source_text=lines[1], recipient="bearer", unit="stack",
                        amount=1, requirement={"measurement": "shield_loss", "based_on": "stack", "multiplier": 5},
                        blocked_fields=["shield_loss_accumulation_window"])
        yield _rule("project_sequence", "turn_end", source=source, source_text=lines[2], executable=project_status_rule,
                    covered_clauses=[lines[2]], inputs=("stack",),
                    operations=[{"action": "generate", "mechanic_id": "status:Charge", "based_on": "stack", "unit": "count",
                                 "recipient": "bearer"}, {"action": "expire", "mechanic_id": record["mechanic_id"], "after": 0},
                                {"action": "expire_granted_shield", "mechanic_id": "combat:shield", "after": 0,
                                 "granted_by": record["mechanic_id"]}])
    if tag == "SinkingWhite" and len(lines) >= 8 and lines[5].startswith("Turn End: Reset The Departed"):
        yield _rule("name_status_axes", None, source=source, source_text=lines[2], covered_clauses=[lines[2]],
                    axes={"the_living": "potency", "the_departed": "count"})
        yield _rule("project_sequence", "turn_end", source=source, source_text=lines[5], executable=project_status_rule,
                    inputs=("potency",), covered_clauses=[lines[5]], blocked_fields=["sinking_gain_axis"],
                    operations=[{"action": "set_value", "unit": "count", "amount": 0},
                                {"action": "generate", "mechanic_id": "status:Sinking", "based_on": "potency", "unit": None, "after": 0},
                                {"action": "set_value", "unit": "count", "based_on": "potency", "after": 1},
                                {"action": "set_value", "unit": "potency", "amount": 0, "after": 1}])
        if lines[-1] == "This effect expires when both The Living and The Departed reach 0.":
            yield _supported_clause("expire", "status_value_check", source, lines[-1], requires={"potency": 0, "count": 0},
                                    inputs=("potency", "count"), recipient="bearer")
    if tag == "NiddleEGO" and len(lines) == 3 and lines[1].startswith("When taking Envy damage, gain +1 Bleed Count"):
        for event, axis, line in (("envy_damage_received", "count", lines[1]), ("turn_end", None, lines[2])):
            yield _rule("project_sequence", event, source=source, source_text=line, executable=project_status_rule,
                        covered_clauses=[line], blocked_fields=["bleed_application_axis"] if axis is None else [],
                        operations=[{"action": "generate", "mechanic_id": "status:Laceration", "unit": axis, "amount": 1,
                                     "recipient": "bearer"}, {"action": "decrease", "unit": "stack", "amount": 1,
                                                               "recipient": "bearer"}])
    if tag == "RedApricotBlossom" and len(lines) == 5 and lines[2].startswith("+10% chance for this unit"):
        yield _supported_clause("modify_critical_probability", "incoming_critical_check", source, lines[2],
                                amount=10, unit="percent", recipient="bearer", requires={"main_target": True}, inputs=("main_target",))
        if lines[4] == "Reduce value by 1 when hit":
            yield _supported_clause("decrease", "hit_received", source, lines[4], amount=1, unit="value", recipient="bearer")
    if tag == "DarkFlame" and len(lines) == 4 and lines[2] == "Target loses Defense Level equal to the value of this effect":
        yield _supported_clause("modify_stat", "stat_check", source, lines[2], parameter="defense_level", direction="decrease",
                                based_on="value", inputs=("value",), recipient="bearer")
        if lines[3] == "Turn End: Deal (Value x Burn on target) Pride Affinity damage, then expires":
            yield _rule("status_damage_then_expire", "turn_end", source=source, source_text=lines[3], affinity="pride",
                        recipient="bearer", operands=[{"unit": "value", "mechanic_id": record["mechanic_id"]},
                                                       {"unit": None, "mechanic_id": "status:Combustion"}],
                        expression="value * burn", then="expire", blocked_fields=["burn_damage_operand_axis"])
    if tag == "SheutFracture" and len(lines) == 6:
        if lines[-1] == "Turn Start: If there are no LCA Identities on the field, expires":
            yield _supported_clause("expire", "turn_start", source, lines[-1], recipient="bearer",
                                    requires={"lca_identity_present": False}, inputs=("lca_identity_present",))
    if tag == "MeursaultWorkerBee" and len(lines) == 5 and lines[1] == "Gain the following effects next turn based on Stack at Turn End:":
        for line in lines[2:]:
            match = _TURN_THRESHOLD_ENTRY.fullmatch(line)
            target = dictionary.resolve(match[4]) if match else None
            if target and target["kind"] == "status":
                unit = target["units"][0] if len(target["units"]) == 1 else None
                gate = {"bounds": {"stack": {"operator": "ge", "amount": int(match[1])}}} if match[2] else {"requires": {"stack": int(match[1])}}
                yield _supported_clause("generate", "turn_end", source, line, amount=int(match[3]), mechanic_id=target["mechanic_id"],
                                        unit=unit, at="next_turn", covered_clauses=[lines[1]], inputs=("stack",), recipient="bearer",
                                        catalog_projection_only=True, blocked_fields=[] if unit else ["generated_status_axis"], **gate)
    if tag == "CentipedePoison" and len(lines) == 4:
        if lines[1] == "Turn End: Gain (Stack / 4) Defense Level Down next turn (rounded down)":
            yield _supported_clause("generate", "turn_end", source, lines[1], mechanic_id="status:DefenseDown", based_on="stack",
                                    unit="potency", arithmetic={"floor_divisor": 4}, recipient="bearer", at="next_turn", inputs=("stack",),
                                    catalog_projection_only=True)
        if lines[2] == "Turn End: Take Gluttony damage equal to Stack, and halve the Stack (rounded down)":
            yield _rule("project_sequence", "turn_end", source=source, source_text=lines[2], executable=project_status_rule,
                        inputs=("stack",), covered_clauses=[lines[2]], blocked_fields=["relative_order_of_gluttony_damage_and_stack_halving"],
                        operations=[{"action": "status_damage", "affinity": "gluttony", "based_on": "stack", "unit": "hp", "recipient": "bearer"},
                                    {"action": "set_value", "unit": "stack", "based_on": "stack", "arithmetic": {"floor_divisor": 2}}])
    if tag == "WideAreaRampage" and len(lines) == 3 and lines[1] == "The first Coin always targets the main target":
        for selector, gate in (("main_target", {"requires": {"coin_index": 1}}),
                               ("random_enemy_among_skill_targets", {"bounds": {"coin_index": {"operator": "ge", "amount": 2}}})):
            yield _supported_clause("select_coin_target", "coin_target_selection", source, lines[1], recipient="skill_target",
                                    selector=selector, delivery_scope="selected_target_for_coin_damage_and_on_hit",
                                    covered_clauses=lines, inputs=("coin_index",), **gate)
    if tag in {"Retreat", "Retreat_FullStop", "RetreatForCommon"} and len(lines) == 3 and "reset SP to 0 instead" in lines[2]:
        yield _rule("project_sequence", "return_after_retreat", source=source, source_text=lines[2], executable=project_status_rule,
                    inputs=("hp_at_retreat", "sp_at_retreat"), blocked_fields=["retained_effects_while_returning"],
                    operations=[{"action": "set_value", "parameter": "hp", "unit": "hp", "based_on": "hp_at_retreat", "recipient": "bearer"},
                                {"action": "set_value", "parameter": "sp", "unit": "sp", "based_on": "sp_at_retreat",
                                 "minimum_amount": 0, "recipient": "bearer"}])


def _supported_clause(action, event, source, line, **fields):
    return _rule(action, event, source=source, source_text=line, executable=project_status_rule,
                 clause_complete=True, **fields)


_STAGE_BAND = re.compile(r"Stage (\d+) \((\d+)[~–-](\d+)\)\s*:\s*(.+)")
_STAGE_CHANGE = re.compile(r"At (\d+)\+ (.+), converts to (.+)\.")


def _resource_change(fact, resource, unit, action, **matches):
    return {"fact": fact, "matches": {"resource_id": resource, "unit": unit, "action": action, **matches},
            "owner_fact": "bearer_id"}


def _resolved_gate(change, minimum=1):
    return {"resolved_resource_change": {**change, "minimum_amount": minimum}}


def _stock_reaction_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    identifier = record["mechanic_id"]
    if tag == "SheutFracture" and len(lines) == 6 and lines[3].startswith("At max Stack, gain 1 Gloom Fragility"):
        yield _supported_clause("modify_damage", "attack_hit", source, lines[2], based_on="stack", amount_basis="modifier_operand",
                                unit="percent", recipient="bearer", delivery_scope="incoming",
                                condition_tree=_fact("incoming_skill_affinity", ["sloth", "gloom"], "in"),
                                inputs=("stack", "incoming_skill_affinity"), blocked_fields=["damage_modifier_layer"])
        yield _project_steps(source, "max_stack_check", [lines[3]], [
            {"action": "generate", "mechanic_id": "status:AzureTakeDamageUp", "unit": "count", "amount": 1, "recipient": "bearer",
             "limit": 1, "limit_period": "turn", "condition_tree": _fact("sheut_fragility_grants_this_turn", 1, "lt")},
            {"action": "status_damage", "affinity": "gloom", "unit": "hp", "based_on": "bearer_sinking_potency", "recipient": "bearer"},
            {"action": "decrease", "mechanic_id": "status:Sinking", "unit": "count", "amount": 1, "recipient": "bearer",
             "account_count": True, "count_axis": "bearer_sinking_count", "condition_tree": _fact("bearer_sinking_count", 0, "gt")},
            {"action": "expire", "mechanic_id": identifier, "recipient": "bearer", "after": 1},
        ], condition_tree={"all": [_fact("stack", 10), _fact("sheut_reaction_already_resolved", False)]},
                             inputs=("stack", "bearer_sinking_potency", "bearer_sinking_count", "sheut_fragility_grants_this_turn",
                                     "sheut_reaction_already_resolved"),
                             blocked_fields=["max_stack_check_timing", "damage_vs_count_order_and_fragility_cap_scope"])
    if tag == "NiddlePinAlly" and len(lines) == 5 and "for every Stack lost" in lines[3]:
        loss = _resource_change("stack_loss", identifier, "stack", ["consume", "decrease"])
        yield _project_steps(source, "resource_loss_resolved", [lines[3]], [
            {"action": "generate", "mechanic_id": "status:Laceration", "unit": "potency", "recipient": "bearer",
             "based_on_resolved_change": loss},
            {"action": "status_damage", "affinity": "lust", "unit": "hp", "recipient": "bearer",
             "based_on_resolved_change": loss, "arithmetic": {"multiplier": 3}},
        ], condition_tree=_resolved_gate(loss), inputs=("stack_loss", "bearer_id"),
                             blocked_fields=["bleed_gain_vs_lust_damage_order"])
        gates = {"all": [_fact("enemy_crimson_god_sinclair_on_field", True), _fact("bearer_still_has_naildle", True)]}
        yield _supported_clause("apply", "turn_end", source, lines[4], amount=1, mechanic_id="status:BoneNailSinclair",
                                unit="stack", recipient="bearer", condition_tree=gates,
                                inputs=("enemy_crimson_god_sinclair_on_field", "bearer_still_has_naildle"),
                                catalog_projection_only=True, blocked_fields=["presence_check_vs_naildle_decay_order"])
    if tag == "BoneNailSinclair" and len(lines) == 6:
        yield _supported_clause("modify_damage", "attack_hit", source, lines[2], based_on="stack", arithmetic={"multiplier": 2},
                                maximum_amount=10, unit="percent", recipient="bearer", delivery_scope="incoming",
                                condition_tree=_fact("attacker_factions", "Le Rouge", "contains"), inputs=("stack", "attacker_factions"),
                                blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("generate", "turn_start", source, lines[3], amount=1, mechanic_id="status:Laceration", unit="count",
                                recipient="bearer", catalog_projection_only=True, blocked_fields=["gain_vs_field_presence_expiry_order"])
        yield _supported_clause("generate", "turn_end", source, lines[4], based_on="stack", arithmetic={"floor_divisor": 2},
                                mechanic_id="status:Binding", unit="count", recipient="bearer", at="next_turn",
                                inputs=("stack",), catalog_projection_only=True)
    if tag == "BurstPoison" and len(lines) == 6 and "When losing Stacks due to this effect" in lines[3]:
        yield _supported_clause("decrease", "rupture_damage_resolved", source, lines[2], amount=1, unit="stack", recipient="bearer",
                                mechanic_id=identifier, condition_tree={"all": [_fact("rupture_was_triggered_by_crit", True),
                                _fact("attacker_is_effect_source_target", True)]},
                                inputs=("rupture_was_triggered_by_crit", "attacker_is_effect_source_target"))
        loss = _resource_change("stack_loss", identifier, "stack", "decrease", origin="own_deathrite_reaction")
        yield _supported_clause("choose_status_application", "resource_loss_resolved", source, lines[3], amount=1, unit="activation",
                                choice_options=[{"mechanic_id": key, "amount": 1, "unit": "potency"} for key in
                                                ("status:AttackDown", "status:DefenseDown")],
                                recipient="bearer", limit=3, limit_period="turn",
                                condition_tree={"all": [_resolved_gate(loss), _fact("venom_debuff_grants_this_turn", 3, "lt")]},
                                inputs=("stack_loss", "bearer_id", "venom_debuff_grants_this_turn"), blocked_fields=["choice_policy"])
        yield _supported_clause("status_damage", "resource_loss_resolved", source, lines[4], affinity="gluttony", unit="hp",
                                based_on="bearer_rupture_potency", recipient="bearer",
                                condition_tree={"all": [_resolved_gate(loss), _fact("deathrite_stack_after_loss", 0)]},
                                inputs=("stack_loss", "bearer_id", "deathrite_stack_after_loss", "bearer_rupture_potency"))
    if tag in {"BurstPoison", "BurstAgility", "BurstZilu"}:
        restriction = next((line for line in lines if "Cannot gain additional Stacks of this effect" in line), None)
        if restriction:
            yield _supported_clause("prevent_status_gain", "stock_increase_check", source, restriction, mechanic_id=identifier, unit="stack",
                                    recipient="bearer", condition_tree={"all": [_fact("this_status_already_active", True),
                                    _fact("gained_resource_id", identifier), _fact("gain_unit", "stack")]},
                                    inputs=("this_status_already_active", "gained_resource_id", "gain_unit"))
    if "At max Stack, gain 2 Final Power" in lines:
        cap = next((int(match[1]) for line in lines if (match := re.fullmatch(r"Max Stack: (\d+)", line))), None)
        if cap is not None:
            yield _supported_clause("modify_stat", "skill_roll", source, "At max Stack, gain 2 Final Power",
                                    amount=2, parameter="final_power", recipient="bearer",
                                    condition_tree=_fact("stack", cap), inputs=("stack",))
    if tag == "BreakthroughHorse" and len(lines) == 4 and "100+ damage from a single Skill" in lines[3]:
        gate = {"all": [_fact("damage_from_this_skill_including_shield_excluding_keywords", 100, "ge"),
                        _fact("linebreaker_grants_this_turn", 2, "lt")]}
        yield _supported_clause("generate", "incoming_skill_end", source, lines[3], amount=1, unit="count",
                                mechanic_id="status:Protection", recipient="bearer", limit=2, limit_period="turn",
                                condition_tree=gate, inputs=("damage_from_this_skill_including_shield_excluding_keywords",
                                                             "linebreaker_grants_this_turn"), catalog_projection_only=True)
    if tag == "AlriuneEGOThey" and len(lines) == 5 and lines[3].startswith("At max Stack, gain 2 Tremor"):
        yield _project_steps(source, "max_stack_check", [lines[3]], [
            {"action": "generate", "mechanic_id": "status:Vibration", "amount": 2, "recipient": "bearer"},
            {"action": "trigger_status", "mechanic_id": "status:VibrationExplosion", "amount": 1, "recipient": "bearer"},
            {"action": "status_damage", "affinity": "gloom", "based_on": "source_sinking_operand", "unit": "hp",
             "recipient": "bearer", "after": [0, 1]},
            {"action": "expire", "mechanic_id": identifier, "recipient": "bearer", "after": [0, 1]},
            {"action": "prevent_status_gain", "mechanic_id": identifier, "recipient": "bearer", "duration": "rest_of_turn", "after": 3},
        ], condition_tree={"all": [_fact("stack", 30), _fact("aroma_max_reaction_resolved", False)]},
                             inputs=("stack", "aroma_max_reaction_resolved", "source_sinking_operand"),
                             blocked_fields=["tremor_and_sinking_axes", "within_group_operation_order"])
        yield _supported_clause("distribute_status", "bearer_defeated", source, lines[4], based_on="stack",
                                arithmetic={"floor_divisor": 2}, unit="stack", mechanic_id=identifier, recipient="other_allies",
                                recipient_selection={"scope": "ally", "bearer": "exclude", "random": True},
                                random=True, inputs=("stack", "bearer_id", "recipient_pool"), blocked_fields=["random_allocation_policy"])
    if tag == "ParadeConcentration" and len(lines) == 5:
        incoming_role = "parade_incoming_role_is_la_manchaland"
        for line, amount, gate in ((lines[1], 10, {"all": [_fact("incoming_skill_affinity", "lust"), _fact(incoming_role, False)]}),
                                    (lines[2], 20, _fact(incoming_role, True))):
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=amount, unit="percent",
                                    recipient="bearer", delivery_scope="incoming", condition_tree=gate,
                                    inputs=(incoming_role, "incoming_skill_affinity") if amount == 10 else (incoming_role,),
                                    blocked_fields=["damage_modifier_layer", "source_target_role_scope"])
        yield _supported_clause("modify_damage", "attack_hit", source, lines[3], amount=-20, unit="percent",
                                recipient="bearer", delivery_scope="outgoing",
                                condition_tree={"all": [_fact("stack", 4), _fact("other_unit_factions", "La Manchaland", "contains")]},
                                inputs=("stack", "other_unit_factions"),
                                blocked_fields=["damage_modifier_layer"])
        hit = {"any": [_fact("bearer_hit_with_ending_skill", True), _fact("ending_skill_hit_bearer", True)]}
        yield _supported_clause("decrease", "skill_attack_end", source, lines[4], amount=1, unit="stack", mechanic_id=identifier,
                                recipient="bearer", condition_tree=hit, inputs=("bearer_hit_with_ending_skill", "ending_skill_hit_bearer"))


def _shared_stock_change(record, action, origin, event_fact, *, required=False):
    return {"action": action, "origin": origin, "event_fact": event_fact, "required": required,
            "profile": record["resource_profile"]}


def _shared_damage_pool_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    matches = [(line, affinity) for line in lines for affinity in ("Bleed", "Burn") if line == f"Stores all {affinity} damage dealt in this zone"]
    for line, status in matches:
        bloodfeast = tag == "BloodDinner" and status == "Bleed"
        key = record["mechanic_id"] if bloodfeast else None
        label = "Bloodfeast" if bloodfeast else "Scorchfield"
        affiliation = "status:Laceration" if status == "Bleed" else "status:Combustion"
        rule_fields = {"mechanic_id": key, "destination_label": label, "recipient": "shared_battlefield", "period": "zone", "unit": "value"}
        credit_inputs = ["resolved_status_damage", "damage_source_status_id", "pool_damage_event_already_credited"]
        credit_conditions = [_fact("damage_source_status_id", affiliation), _fact("resolved_status_damage", 0, "ge"),
                             _fact("pool_damage_event_already_credited", False)]
        if not bloodfeast:
            credit_conditions.append(_fact("scorchfield_active", True))
            credit_inputs.append("scorchfield_active")
        yield _supported_clause("credit_damage_to_shared_pool", "status_damage_resolved", source, line, based_on="resolved_status_damage",
                                condition_tree={"all": credit_conditions}, inputs=credit_inputs, credit_scope="once_per_pool_damage_event",
                                covered_clauses=[text for text in lines if text in {"This value is shared by all characters", "※ Scorchfield effects", "* Scorchfield Effects"}],
                                blocked_fields=["damage_attribution_for_unique_status_variants", *([] if bloodfeast else ["scorchfield_canonical_pool_id"])],
                                **rule_fields, **({"maximum": 999, "stock_change": _shared_stock_change(
                                    record, "gain", "bleed_damage", "damage_event_id"
                                )} if bloodfeast else {}))
        if "Resets when moving to a different zone" in lines:
            yield _supported_clause("reset_value", "zone_change", source, "Resets when moving to a different zone",
                                    blocked_fields=["initial_value_on_zone_change"], **rule_fields)
        priority = next((text for text in lines if text.startswith("If there is a higher Kindred")), None)
        if bloodfeast and priority:
            yield _supported_clause("check_spend_priority", "resource_spend_check", source, priority,
                                    condition_tree=_fact("eligible_higher_kindred_still_awaits_spend", False),
                                    inputs=("eligible_higher_kindred_still_awaits_spend",),
                                    blocked_fields=["simultaneous_equal_kindred_spend_order"], **rule_fields)
        elif tag in {"DawnFaust", "DawnFaustDying"}:
            request = next((text for text in lines if "consume up to 100 scorchfield" in text.casefold()), None)
            if not request:
                continue
            gate = [_fact("skill_name", "Blazing Strike"), _fact("scorchfield_value", 0, "gt")]
            if tag == "DawnFaust":
                gate.append(_fact("volatile_passion_stack", 3, "ge"))
            yield _supported_clause("request_spend", "on_use", source, request, based_on="scorchfield_value", maximum_amount=100,
                                    destination_label=label, recipient="shared_battlefield", unit="value",
                                    condition_tree={"all": gate}, inputs=("skill_name", "scorchfield_value", *(("volatile_passion_stack",) if tag == "DawnFaust" else ())),
                                    blocked_fields=["scorchfield_canonical_pool_id"])
            rate = 1 if tag == "DawnFaust" else 1.5
            bonus = next((text for text in lines if text.startswith("Deal +1% damage for every Scorchfield consumed")), request)
            yield _supported_clause("modify_damage", "attack_hit", source, bonus, based_on="actual_scorchfield_spent_by_this_skill",
                                    arithmetic={"multiplier": rate}, maximum_amount=rate * 100, unit="percent", recipient="bearer",
                                    delivery_scope="outgoing", condition_tree=_fact("skill_name", "Blazing Strike"),
                                    inputs=("actual_scorchfield_spent_by_this_skill", "skill_name"),
                                    blocked_fields=["damage_modifier_layer", "scorchfield_canonical_pool_id"])


def _bounded_status_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    identifier = record["mechanic_id"]
    if tag in {"BurstAgility", "BurstZilu"}:
        haste = tag == "BurstAgility"
        if haste:
            gate = {"all": [_fact("rupture_triggered_by_attack_skill", True), _fact("attacker_speed", 10, "ge")]}
            yield _project_steps(source, "rupture_damage_resolved", [lines[1]], [
                {"action": "decrease", "mechanic_id": identifier, "amount": 1, "unit": "stack", "recipient": "bearer"},
                {"action": "generate", "mechanic_id": "status:Burst", "amount": 1, "unit": "count", "recipient": "bearer"},
            ], condition_tree=gate, inputs=("rupture_triggered_by_attack_skill", "attacker_speed"),
                                 blocked_fields=["stack_and_rupture_gain_order"])
        else:
            for high, amount, op in ((False, 1, "lt"), (True, 2, "ge")):
                operations = [{"action": "decrease", "mechanic_id": identifier, "amount": amount, "unit": "stack", "recipient": "bearer"}]
                if not high:
                    operations.append({"action": "generate", "mechanic_id": "status:Binding", "amount": 1,
                                       "unit": "count", "recipient": "bearer", "at": "next_turn"})
                yield _project_steps(source, "rupture_damage_resolved", lines[1:3], operations,
                                     condition_tree={"all": [_fact("bearer_has_deathrite", True), _fact("planned_bind_next_turn", 3, op)]},
                                     inputs=("bearer_has_deathrite", "planned_bind_next_turn"), blocked_fields=["bind_snapshot_timing"])
        zero = next(line for line in lines if line.startswith("At 0 Stack, take Gluttony damage"))
        steps = [{"action": "status_damage", "affinity": "gluttony", "unit": "hp",
                  "based_on": "bearer_rupture_potency", "recipient": "bearer"}]
        if haste:
            steps.append({"action": "expire", "mechanic_id": identifier, "recipient": "bearer", "after": 0})
        yield _project_steps(source, "stack_reached_zero", [zero], steps, condition_tree=_fact("stack", 0),
                             inputs=("stack", "bearer_rupture_potency"),
                             blocked_fields=[] if haste else ["zero_stack_lifecycle"])
    if tag in {"MeursaultSporeBulletLong", "MeursaultSporeBulletShort"} and len(lines) == 5:
        spore = dictionary.resolve("Spore")
        if spore:
            change = _resource_change("spent_round", identifier, record["resource_profile"]["unit"], "consume")
            change["execution_fact"] = "skill_execution_id"
            yield _supported_clause("apply", "on_hit", source, lines[-1], mechanic_id=spore["mechanic_id"],
                                    amount=2 if tag.endswith("Long") else 3, recipient="target",
                                    unit=spore["units"][0] if len(spore["units"]) == 1 else None,
                                    condition_tree={"all": [_resolved_gate(change), _fact("round_spent_for_this_hit", True)]},
                                    inputs=("spent_round", "bearer_id", "skill_execution_id", "round_spent_for_this_hit"),
                                    blocked_fields=["multi_round_application_scope"], catalog_projection_only=True)
    if tag == "PhotoElectricity" and len(lines) == 4:
        yield _project_steps(source, "hit_received", lines[1:3], [
            {"action": "generate", "mechanic_id": "status:Charge", "unit": "count", "based_on": "value", "recipient": "attacker"},
            {"action": "generate", "mechanic_id": "status:Charge", "unit": "count", "amount": 3, "recipient": "attacker",
             "condition_tree": _fact("attacker_charge_count_at_extra_check", 5, "le")},
        ], condition_tree=_fact("photoelectricity_activations_for_skill", 1, "lt"), limit=1, limit_period="skill",
                             inputs=("value", "attacker_charge_count_at_extra_check", "photoelectricity_activations_for_skill"),
                             blocked_fields=["attacker_charge_count_snapshot_relative_to_base_gain"])
    if tag in {"ProtectiveSword", "PenetratingSword"} and len(lines) == 4:
        protective = tag == "ProtectiveSword"
        yield _supported_clause("generate", "turn_start", source, lines[0], based_on="stack", maximum_amount=5,
                                mechanic_id="status:DefenseUp" if protective else "status:AttackUp",
                                unit="potency", recipient="bearer", inputs=("stack",), catalog_projection_only=True)
        yield _supported_clause("modify_stat", "turn_start", source, lines[1], based_on="stack",
                                arithmetic={"multiplier": 3 if protective else 0.15}, maximum_amount=15 if protective else 0.75,
                                direction=None if protective else "decrease", parameter="aggro", recipient="own_skill_slots",
                                selector="leftmost_slot" if protective else "all_dashboard_slots", inputs=("stack",))
    if tag in {"DevyatDimensionalSack", "DevyatDimensionalSackSinclair"} and len(lines) == 8:
        yield _supported_clause("preserve_stock", "retreat", source, lines[2], mechanic_id=identifier, unit="stack", recipient="bearer",
                                preserve=["stack"], inputs=("stack",))
        yield _project_steps(source, "stat_check", [lines[3]], [
            {"action": "modify_stat", "parameter": bound, "amount": 1, "recipient": "bearer"} for bound in ("min_speed", "max_speed")
        ], condition_tree=_fact("stack", 10, "ge"), inputs=("stack",))
        uid = "status:SlashDamageUp" if tag == "DevyatDimensionalSack" else "status:HitDamageUp"
        yield _project_steps(source, "stock_status_check", [lines[4]], [
            {"action": "generate", "mechanic_id": "status:ParryingResultUp", "unit": "value", "amount": 1, "recipient": "bearer"},
            {"action": "generate", "mechanic_id": uid, "unit": "count", "amount": 1, "recipient": "bearer"},
        ], condition_tree=_fact("stack", 20, "ge"), inputs=("stack",), blocked_fields=["grant_refresh_timing"])
        for index, event, divisor in ((6, "on_use", 3), (7, "turn_end_before_retreat", 2)):
            yield _project_steps(source, event, [lines[5], lines[index]], [
                {"action": "status_damage", "unit": unit, "based_on": "stack", "arithmetic": {"divisor": divisor},
                 "amount_basis": "unrounded_formula", "recipient": "bearer"} for unit in ("percent_hp", "sp")
            ], condition_tree=_fact("stack", 30, "ge"), inputs=("stack",), blocked_fields=["percent_hp_basis_and_rounding"])


_GAIN_MORE_POISE = re.compile(r"Gain \+?(\d+) more Poise Potency(?: and (?:Poise )?Count)? from Base Skills")
_INFLICT_MORE_TREMOR = re.compile(r"Inflict \+(\d+) more Tremor Potency and Tremor Count with this unit's Skills")


def _existing_application_modifiers(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    for line in lines:
        if match := _GAIN_MORE_POISE.fullmatch(line):
            amount = int(match[1])
            axes = ("potency", "count") if "and" in line else ("potency",)
            targets = [("status:Breath", axis) for axis in axes]
            scope, recipient, target = "from_bearer_base_skill", "bearer", "bearer_id"
        elif match := _INFLICT_MORE_TREMOR.fullmatch(line):
            amount = int(match[1])
            targets = [("status:Vibration", "potency"), ("status:Vibration", "count")]
            scope, recipient, target = "from_bearer_skill", "target", "hit_target_id"
        elif line == "This unit's Base Skills inflict +1 more of Rupture and Sinking Potency":
            amount = 1
            targets = [("status:Burst", "potency"), ("status:Sinking", "potency")]
            scope, recipient, target = "from_bearer_base_skill", "target", "hit_target_id"
        else:
            continue
        for identifier, axis in targets:
            yield _supported_clause("amplify_status_application", "status_application", source, line, amount=amount, unit=axis,
                                    mechanic_id=identifier, recipient=recipient, requires_same_target=recipient == "target",
                                    requires_additional_application=True,
                                    condition_tree={"all": [_fact(scope, True), *_application_gate(identifier, axis, target)]},
                                    inputs=(scope, "applied_status_id", "applied_status_axis", "application_recipient_id", target))
    if tag == "Blandishment" and "This unit's SP does not drop below -15 from SP loss effects on this unit's Base Attack Skills" in lines:
        yield _supported_clause("enforce_sp_floor", "sp_loss_resolution", source, lines[3], amount=-15, unit="sp",
                                recipient="bearer", condition_tree=_fact("sp_loss_from_bearer_base_attack_skill", True),
                                inputs=("sp_loss_from_bearer_base_attack_skill",))


def _resolved_interaction_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    identifier = record["mechanic_id"]
    if tag == "EchoOfMansion":
        gain = next((line for line in lines if line.startswith("50% chance to gain +1 Sinking Count")), None)
        if gain:
            change = _resource_change("sinking_gain", "status:Sinking", ["potency", "count"], "gain", origin=["skill", "coin"])
            yield _supported_clause("chance_to_grant_status", "resource_gain_resolved", source, gain, amount=1, unit="count",
                                    mechanic_id="status:Sinking", recipient="bearer", probability_percent=50,
                                    condition_tree=_resolved_gate(change), inputs=("sinking_gain", "bearer_id"),
                                    blocked_fields=["same_application_two_axis_trigger_granularity"])
    if tag == "VibrationContinue" and len(lines) >= 2:
        for index, axis in enumerate(("potency", "count")):
            if "chance to trigger an additional Tremor Burst" in lines[index]:
                yield _supported_clause("chance_to_trigger_status", "tremor_burst_from_skill_or_coin", source, lines[index],
                                        based_on=axis, unit="probability_percent", maximum_amount=50, probability_unit="percent",
                                        mechanic_id="status:VibrationExplosion", recipient="bearer", inputs=(axis,),
                                        blocked_fields=["correlation_and_additional_burst_order"])
    if tag in {"BulletPropellantAlly", "BulletPropellantSpecialAlly", "IrritationAlly"}:
        line = next((clause for clause in lines if "Savage Tigermark" in clause and ("gain Shin" in clause or "convert this buff" in clause)), None)
        if line:
            operands = {"fact": "cumulative_tigermark_debits", "axis": "spent",
                        "mechanic_ids": ["status:BulletPropellantAlly", "status:BulletPropellantSpecialAlly"], "minimum_amount": 8}
            gate = {"status_axis_sum": operands}
            if tag == "IrritationAlly":
                yield _supported_clause("convert_status", "turn_end", source, line, recipient="bearer",
                                        output_id="status:HugeIrritationAlly", mechanic_id=identifier,
                                        condition_tree=gate, inputs=("cumulative_tigermark_debits",), at="next_turn",
                                        blocked_fields=["converted_stack_quantity"])
            else:
                yield _supported_clause("replace_status_grant", "passive_grant_check", source, line, recipient="bearer",
                                        output_id="status:HugeIrritationAlly", mechanic_id="status:IrritationAlly",
                                        condition_tree={"all": [gate, _fact("tiantui_grant_from_source_passive", True)]},
                                        inputs=("cumulative_tigermark_debits", "tiantui_grant_from_source_passive"))
    if tag in {"VibrationBleeding", "VibrationIgnition"}:
        line = next((clause for clause in lines if clause.startswith("On Tremor Burst, take") and "Potency / 2" in clause), None)
        if line:
            bleed = tag == "VibrationBleeding"
            other_id = "status:Laceration" if bleed else "status:Combustion"
            other_axis = "bleed_count" if bleed else "burn_count"
            yield _project_steps(source, "tremor_burst", [line], [
                {"action": "status_damage", "affinity": "lust" if bleed else "wrath", "recipient": "bearer",
                 "unit": "hp", "based_on": "tremor_and_secondary_potency_sum", "amount_basis": "unrounded_formula",
                 "arithmetic": {"divisor": 2}},
                {"action": "decrease", "mechanic_id": other_id, "unit": "count", "amount": 1, "recipient": "bearer",
                 "account_count": True, "count_axis": other_axis, "condition_tree": _fact(other_axis, 0, "gt")},
            ], inputs=("tremor_and_secondary_potency_sum", other_axis),
                                 blocked_fields=["final_damage_rounding", "damage_vs_count_order"])
    if tag == "NoirNailDonQuixote":
        line = next((text for text in lines if "take 1 Sloth damage for every Stack" in text), None)
        if line:
            yield _supported_clause("status_damage", "tremor_burst_from_skill", source, line, based_on="stack", unit="hp",
                                    affinity="sloth", maximum_amount=10, recipient="bearer", limit=1, limit_period="skill",
                                    condition_tree=_fact("noir_nail_activations_this_skill", 1, "lt"), inputs=("stack", "noir_nail_activations_this_skill"))


def _red_eyes_and_penitence_rules(record):
    tag, lines, source = record["source_key"], record.get("clauses", ()), record["source"]
    if tag not in {"RedEyeFirst", "PenanceFirst"}:
        return
    red, penance = "status:RedEyeFirst", "status:PenanceFirst"
    identifier = record["mechanic_id"]
    slug = "lobotomy-ego-red-eyes-and-penitence-ryoshu"
    digest = "6d8ca09dd9e51bcc9875f5a1b41e303362f838fd6d68ebd34170e1f72396cb38"
    red_eye = identifier == red
    operand = "red_eyes_value" if red_eye else "penitence_value"
    if "Unique Charge (fixed Potency)" in lines:
        yield _supported_clause("prevent_axis_change", "charge_potency_change_check", source, "Unique Charge (fixed Potency)",
                                mechanic_id=identifier, resource_id="status:Charge", unit="potency", recipient="bearer",
                                condition_tree=_fact("changed_pool_id", identifier), inputs=("changed_pool_id",))
    if "Resource used by certain Skills for additional effects" in lines:
        yield _supported_clause("separate_resource_pool", "resource_query", source, "Resource used by certain Skills for additional effects",
                                mechanic_id=identifier, unit="value", stock_capacity=20, based_on=operand, recipient="bearer",
                                inputs=(operand,), supersedes_action="resource_use")
    if not red_eye and "Turn Start: gain (Penitence)% of max HP as Shield" in lines:
        yield _supported_clause("generate", "turn_start", source, "Turn Start: gain (Penitence)% of max HP as Shield",
                                based_on="max_hp", arithmetic={"multiplier_formula": {"based_on": operand, "multiplier": 1}, "divisor": 100},
                                unit="hp", mechanic_id="combat:shield", recipient="bearer", inputs=("max_hp", operand),
                                amount_basis="unrounded_formula", blocked_fields=["shield_rounding"], catalog_projection_only=True)
    gains = ((0, 2, "on_hit", 2), (1, 2, "on_hit", 3), (2, 1, "on_hit", 7)) if red_eye else (
        (0, 1, "on_hit", 3), (0, 1, "on_heads_hit", 1), (1, 1, "on_hit", 4), (2, 1, "on_hit", 7), (2, 2, "on_heads_hit", 2),
    )
    for slot, coin, event, amount in gains:
        component = _identity_sample(slug, f"skills:{slot}", digest)
        label = "Heads Hit" if event == "on_heads_hit" else "On Hit"
        yield _supported_clause("generate", event, component, f"[{label}] Gain {amount} {record['name']}",
                                mechanic_id=identifier, amount=amount, unit="value", recipient="bearer", maximum=20,
                                condition_tree={"all": [_fact("resolved_source_component_key", component["source_component_key"]),
                                                        _fact("coin_index", coin), _fact("standard_skill_variant_used", True)]},
                                inputs=("resolved_source_component_key", "coin_index", "standard_skill_variant_used"),
                                catalog_projection_only=True)
    source_view = {"url": f"https://limbusdeck.com/en/database/identities/{slug}", "basis": "named_skill_component_view",
                   "component_label": "Serious Skullbuster", "reviewed_on": "2026-12-03"}
    skill_gate = _fact("resolved_skill_name", "Serious Skullbuster")
    observation = _resource_change("red_eyes_spent" if red_eye else "penitence_spent", identifier, "value", "consume",
                                   skill_name="Serious Skullbuster", trigger="on_use")
    observation["execution_fact"] = "skill_execution_id"
    inputs = (observation["fact"], "bearer_id", "skill_execution_id", "resolved_skill_name")
    line = "- Coin Power +1 for every 5 Red Eyes consumed (max 4)" if red_eye else "- Base Power +1 for every 5 Penitence consumed (max 4)"
    yield _supported_clause("modify_stat", "resource_consumption_resolved", source_view, line, based_on_resolved_change=observation,
                            arithmetic={"floor_divisor": 5}, maximum_amount=4, parameter="coin_power" if red_eye else "base_power",
                            recipient="bearer", condition_tree={"all": [skill_gate, _resolved_gate(observation, 5)]}, inputs=inputs)
    if red_eye:
        passive = _identity_sample(slug, "passives:0", digest)
        yield _supported_clause("redirect_resource_gain", "charge_count_gain_check", passive,
                                "When gaining Charge Count, gain Red Eyes or Penitence instead",
                                resource_id="status:Charge", successors=[red, penance], recipient="bearer",
                                condition_tree=_fact("ego_assimilation_passive_active", True), inputs=("ego_assimilation_passive_active",),
                                conversion_stock={"destination_quantity": None},
                                component_only_gap=True, blocked_fields=["allocation_and_quantity_between_red_eyes_and_penitence"])
        yield from _serious_skullbuster_rules(slug, digest, source_view, skill_gate, observation, inputs)
    else:
        for field, metric, unit in (("hp", "hp_ratio", "percent_of_recipient_max_hp"), ("sp", "sp", "sp")):
            selected = {"include_selections": [
                {"scope": "ally", "bearer": "only"},
                {"scope": "ally", "bearer": "exclude", "limit_from": "highest_resonance",
                 "limit_formula": {"base": 1, "group_size": 2, "maximum": 3}, "priorities": [{"field": metric, "direction": "asc"}]},
            ]}
            line = ("[On Hit] Heal self and 1 ally with the lowest HP percentage by (Penitence consumed)% of each unit's max HP"
                    if field == "hp" else "[On Hit] Heal self and 1 ally with the least SP by (Penitence consumed - 5) SP")
            yield _supported_clause("heal", "on_hit", source_view, line, based_on_resolved_change=observation,
                                    arithmetic={"offset": -5} if field == "sp" else {}, unit=unit, recipient="bearer_and_allies",
                                    recipient_selection=selected, condition_tree={"all": [skill_gate, _fact("coin_index", 3),
                                    _resolved_gate(observation, 6 if field == "sp" else 1)]},
                                    source_condition_text="Heal 1 additional ally for every 2 highest Reson. (max 2 more allies)",
                                    inputs=(*inputs, "coin_index", "highest_resonance", "recipient_pool"),
                                    component_only_gap=True, blocked_fields=["recipient_hp_healing_rounding"] if field == "hp" else [])


def _serious_skullbuster_rules(slug, digest, source, skill_gate, red_spend, inputs):
    red, penance = "status:RedEyeFirst", "status:PenanceFirst"
    base = _identity_sample(slug, "skills:2", digest)
    pools = ("red_eyes_value", "penitence_value")
    gate = {"all": [_fact("resolved_source_component_key", base["source_component_key"]),
                    *(_fact(axis, 15, "ge") for axis in pools)]}
    yield _supported_clause("replace_skill", "before_use", base,
                            "[Before Use] If Red Eyes and Penitence are both at 15+, activate 'Serious Skullbuster' instead",
                            corresponding_skill="Serious Skullbuster", recipient="bearer", condition_tree=gate,
                            inputs=("resolved_source_component_key", *pools))
    yield _project_steps(source, "on_use", ["[On Use] Consume all Red Eyes and Penitence on self"], [
        {"action": "request_spend", "mechanic_id": key, "unit": "value", "recipient": "bearer", "based_on": axis}
        for key, axis in zip((red, penance), pools, strict=True)
    ], condition_tree={"all": [skill_gate, _fact("skullbuster_spends_already_requested", False)]},
                         inputs=("resolved_skill_name", "skullbuster_spends_already_requested", *pools))
    penance_spend = {"fact": "penitence_spent", "owner_fact": "bearer_id", "execution_fact": "skill_execution_id",
                     "matches": {**red_spend["matches"], "resource_id": penance}}
    yield _supported_clause("modify_damage", "attack_hit", source, "Deal +4% damage for every Red Eyes and Penitence consumed (max 160%)",
                            based_on_resolved_changes=[red_spend, penance_spend], arithmetic={"multiplier": 4}, maximum_amount=160,
                            unit="percent", recipient="bearer", delivery_scope="outgoing", condition_tree={"all": [
                                skill_gate, _fact("coin_index", 3), _resolved_gate(red_spend), _resolved_gate(penance_spend)]},
                            inputs=(*inputs, "penitence_spent", "coin_index"), component_only_gap=True, blocked_fields=["damage_modifier_layer"])
    yield _supported_clause("apply", "on_hit", source, "[On Hit] Inflict Bleed equal to (Red Eyes consumed - 15) on target (max 5)",
                            based_on_resolved_change=red_spend, arithmetic={"offset": -15}, maximum_amount=5, mechanic_id="status:Laceration",
                            recipient="target", condition_tree={"all": [skill_gate, _fact("coin_index", 1), _resolved_gate(red_spend, 16)]},
                            inputs=(*inputs, "coin_index"), component_only_gap=True, blocked_fields=["unqualified_bleed_axis"],
                            catalog_projection_only=True)
    yield _project_steps(source, "attack_end", ["[Attack End] Lose 15 SP and gain Only Ashes Remain next turn"], [
        {"action": "decrease", "unit": "sp", "amount": 15, "recipient": "bearer"},
        {"action": "generate", "mechanic_id": "status:Emptiness", "amount": 1, "recipient": "bearer", "at": "next_turn"},
    ], condition_tree=skill_gate, inputs=("resolved_skill_name",))


def _stage_transition_rules(record):
    tag, lines, source = record["source_key"], record.get("clauses", ()), record["source"]
    stage_rows = [(line, match) for line in lines if (match := _STAGE_BAND.fullmatch(line))]
    if stage_rows:
        for line, match in stage_rows:
            stage, lower, upper = map(int, match.groups()[:3])
            scope = {"all": [_fact("value", lower, "ge"), _fact("value", upper, "le")]}
            yield _supported_clause("identify_stage", "stage_query", source, line, condition_tree=scope,
                                    output_stage=stage, destination_label=match[4], inputs=("value",), recipient="bearer",
                                    covered_clauses=[entry for entry in lines if entry.startswith("Enhances the buff")])
            yield _supported_clause("transition_stage", "resource_value_changed", source, line, condition_tree={"all": [
                scope, {"not": _fact("current_stage", stage)},
            ]}, output_stage=stage, destination_label=match[4], preserve=["value"], inputs=("value", "current_stage"),
                                    mechanic_id=record["mechanic_id"], recipient="bearer")
    thresholds = [(line, match) for line in lines if (match := _STAGE_CHANGE.fullmatch(line)) and match[2] == record["name"]]
    reverses = next((line for line in lines if line.startswith(("Reverts to the previous Stage", "Reverts to previous Stage"))), None)
    if thresholds and reverses:
        labels = [record["name"], *(match[3] for _, match in thresholds)]
        labels_and_thresholds = [(line, int(match[1])) for line, match in thresholds]
        base = next((line for line in lines if line == f"Stage 1 {record['name']}"), None)
        for previous, (line, limit) in enumerate(labels_and_thresholds, 1):
            for old, new, operator, evidence in ((previous, previous + 1, "ge", line), (previous + 1, previous, "lt", reverses)):
                gates = [_fact("current_stage", old), _fact("stage_threshold_value", limit, operator)]
                if operator == "ge" and previous < len(labels_and_thresholds):
                    gates.append(_fact("stage_threshold_value", labels_and_thresholds[previous][1], "lt"))
                yield _supported_clause("transition_stage", "status_stage_check", source, evidence,
                                        condition_tree={"all": gates},
                                        previous_stage=old, output_stage=new, destination_label=labels[new - 1],
                                        threshold=limit, mechanic_id=record["mechanic_id"], recipient="bearer",
                                        covered_clauses=[base] if base else [], inputs=("current_stage", "stage_threshold_value"),
                                        conversion_stock={"source_quantity": "stage_threshold_value", "destination_quantity": None},
                                        blocked_fields=["post_transition_stock", "transition_check_timing_and_multi_stage_jumps"])
            if previous < len(labels_and_thresholds):
                next_limit = labels_and_thresholds[previous][1]
                yield _supported_clause("unresolved_stage_transition", "status_stage_check", source, line,
                                        condition_tree={"all": [_fact("current_stage", previous), _fact("stage_threshold_value", next_limit, "ge")]},
                                        previous_stage=previous, output_stage=None, mechanic_id=record["mechanic_id"], recipient="bearer",
                                        inputs=("current_stage", "stage_threshold_value"), blocked_fields=["multi_stage_jump_resolution"])
        if (floor := f"{record['name']} does not drop below 1.") in lines:
            yield _supported_clause("enforce_minimum_stock", "resource_value_check", source, floor, based_on="proposed_value",
                                    minimum_amount=1, unit=record["units"][0] if len(record["units"]) == 1 else None,
                                    mechanic_id=record["mechanic_id"], recipient="bearer",
                                    inputs=("proposed_value",))
        if tag == "BloodArmorPersonalityFirst" and "Raise Min & Max Speed values by 1 for every 10 Hardblood" in lines:
            for parameter in ("min_speed", "max_speed"):
                yield _supported_clause("modify_stat", "stat_check", source, "Raise Min & Max Speed values by 1 for every 10 Hardblood",
                                        based_on="stage_threshold_value", arithmetic={"exact_group_size": 10}, parameter=parameter,
                                        recipient="bearer", inputs=("stage_threshold_value",), blocked_fields=["partial_group_rounding"])
        for line in lines:
            if (match := re.fullmatch(r"At .+ (II|III), gain (.+) based on the Stack", line)) and match[2].startswith("1 Offense Level Up"):
                outputs = [("status:AttackUp", "Offense Level Up")]
                outputs.extend((key, label) for key, label in (("status:DefenseUp", "Defense Level Up"), ("status:DefenseDown", "Defense Level Down"))
                               if label in match[2])
                for key, _ in outputs:
                    yield _supported_clause("grant_stage_status", "stage_bonus_check", source, line, mechanic_id=key, recipient="bearer",
                                            threshold={"stage_local_stock_axis": "stack"},
                                            condition_tree=_fact("current_stage", len(match[1])), inputs=("current_stage", "stack"),
                                            blocked_fields=["stage_grant_formula_and_timing"])
            elif tag == "BloodyHandGregFirst" and "additionally inflict 1 Rupture and 1 Bleed On Hit" in line:
                gate = {"all": [_fact("current_stage", 3), _fact("is_base_skill", True)]}
                for key in ("status:Burst", "status:Laceration"):
                    yield _supported_clause("apply", "on_hit", source, line, mechanic_id=key, recipient="target", amount=1,
                                            condition_tree=gate, inputs=("current_stage", "is_base_skill"),
                                            catalog_projection_only=True, blocked_fields=["application_axis", "offense_level_bonus_formula"])
    if tag == "BloomingThornsRodionFirst" and len(lines) == 8 and lines[5] == "At max Stack, convert to the next Stage of this effect.":
        owner = _fact("is_princess_la_manchaland_rodion", True)
        yield _supported_clause("transition_stage", "status_stage_check", source, lines[5], based_on="current_stage",
                                arithmetic={"offset": 1}, amount_basis="output_stage", mechanic_id=record["mechanic_id"],
                                condition_tree={"all": [owner, _fact("next_stage_available", True), _fact("stack", "stage_stack_capacity", "same_as")]},
                                inputs=("current_stage", "stack", "stage_stack_capacity", "next_stage_available", "is_princess_la_manchaland_rodion"),
                                recipient="bearer", covered_clauses=[lines[1]],
                                blocked_fields=["stage_thresholds_and_stock", "later_stage_identity_keys"])
        if reverses:
            yield _supported_clause("transition_stage", "status_stage_check", source, reverses, based_on="current_stage",
                                    arithmetic={"offset": -1}, amount_basis="output_stage",
                                    condition_tree={"all": [owner, _fact("current_stage", 1, "gt"), _fact("below_current_stage_requirement", True)]},
                                    mechanic_id=record["mechanic_id"], recipient="bearer",
                                    inputs=("current_stage", "below_current_stage_requirement", "is_princess_la_manchaland_rodion"),
                                    blocked_fields=["stage_thresholds_and_stock"])
        for mechanic in ("status:Laceration", "status:Burst"):
            gate = {"all": [_fact("is_princess_la_manchaland_rodion", True), _fact("from_bearer_base_attack_coin", True),
                            _fact("current_stage", 1, "gt"), *_application_gate(mechanic, "potency")]}
            yield _supported_clause("amplify_status_application", "status_application", source, lines[6], based_on="current_stage",
                                    arithmetic={"offset": -1}, unit="potency", mechanic_id=mechanic, recipient="target",
                                    condition_tree=gate, requires_same_target=True, requires_additional_application=True,
                                    inputs=("current_stage", "is_princess_la_manchaland_rodion", "from_bearer_base_attack_coin",
                                            "applied_status_id", "applied_status_axis", "application_recipient_id", "hit_target_id"),
                                    covered_clauses=[lines[4]])
        support = _identity_sample("the-princess-of-la-manchaland-rodion", "passives:2",
                                   "63e166980cb9f9fd3faa44e08a80f470ff5a86ad3a6dd1a07e2fe05fc6f095f0")
        line = ("To 1 ally that has the highest Bleed Potency at Turn End: Reduce the ally's Bleed Potency by 6 max, "
                "and apply ( Bleed Potency reduced / 2) Blooming Thorn (Ally) (rounded down)")
        yield _project_steps(support, "turn_end", [line], [
            {"action": "request_spend", "mechanic_id": "status:Laceration", "recipient": "selected_ally", "unit": "potency",
             "based_on": "selected_ally_bleed_potency", "maximum_amount": 6,
             "recipient_selection": source_ally_selection("1 ally that has the highest Bleed Potency")},
            {"action": "apply", "mechanic_id": record["mechanic_id"], "recipient": "selected_ally", "unit": "stack",
             "based_on": "actual_bleed_potency_reduced", "arithmetic": {"floor_divisor": 2}, "after": 0, "requires_same_target": True,
             "condition_tree": {"all": [_fact("actual_bleed_potency_reduced", 0, "gt"), _fact("actual_bleed_potency_reduced", 6, "le"),
                                       _fact("bleed_reduced_ally_id", "selected_ally_id", "same_as")]}},
        ], condition_tree={"all": [_fact("rodion_support_passive_active", True), _fact("owned_lust", 3, "ge"), _fact("owned_envy", 3, "ge")]},
                             inputs=("rodion_support_passive_active", "owned_lust", "owned_envy", "recipient_pool", "selected_ally_bleed_potency",
                                     "selected_ally_id", "actual_bleed_potency_reduced", "bleed_reduced_ally_id"))
    if tag == "RedEyeFirst" and len(lines) == 9 and "equal to the buff enhancement Stage" in lines[-1]:
        gate = {"all": [_fact("from_bearer_base_skill_coin", True), _fact("current_stage", [1, 2, 3], "in"),
                        *_application_gate("status:Laceration", "potency")]}
        yield _supported_clause("amplify_status_application", "status_application", source, lines[-1], based_on="current_stage",
                                unit="potency", mechanic_id="status:Laceration", recipient="target", condition_tree=gate,
                                requires_same_target=True, requires_additional_application=True, covered_clauses=[lines[0]],
                                inputs=("current_stage", "from_bearer_base_skill_coin", "applied_status_id", "applied_status_axis",
                                        "application_recipient_id", "hit_target_id"))
    if tag == "PenanceFirst" and len(lines) == 10 and "enhancement Stage x 2" in lines[-1]:
        yield _supported_clause("heal", "on_hit", source, lines[-1], covered_clauses=[lines[0]], based_on="current_stage",
                                arithmetic={"multiplier": 2}, unit="sp", recipient="bearer",
                                condition_tree={"all": [_fact("current_stage", [1, 2, 3], "in"),
                                                        _fact("base_coin_gained_penance", True)]},
                                inputs=("current_stage", "base_coin_gained_penance"))


def _reload_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "FullReload":
        pools = {key: (profile["unit"], profile.get("capacity")) for key, row in dictionary.records.items()
                 if key != "status:BulletLament" and "ammunition" in row["families"]
                 and (profile := row.get("resource_profile", {})).get("unit")}
        yield _supported_clause("reload", "reload", source, lines[0], reload_spec={"eligible_ids": pools},
                                recipient="bearer", inputs=("owned_ammo_ids", "ammo_stocks", "full_reload_compatible_ids"),
                                blocked_fields=["full_reload_scope_for_shared_axis_and_external_refill_exceptions"])
    elif tag == "ReloadLament":
        pool = "status:BulletLament"
        passive = _identity_sample("lobotomy-ego-solemn-lament-yi-sang", "passives:0",
                                   "9e9266a25d78f6f7899b84a6ece140f398849fa1c4cd323bf38b9baeaa4781c4")
        yield _supported_clause("reload", "reload", source, lines[2],
                                reload_spec={"axes": [(pool, "potency", None), (pool, "count", None)], "shared_capacity": 20,
                                             "cost_capacity": 30, "split": True, "minimum_each": 1},
                                supporting_sources=[passive], covered_clauses=lines, recipient="bearer",
                                inputs=("ammo_stocks", "sp_for_reload_distribution", "resolved_reload_split"),
                                blocked_fields=["distribution_adjustment_to_guarantee_minimum_each", "sp_sample_phase_relative_to_reload_cost"])
        passive_line = "If this unit runs out of The Living & The Departed midway through Skill use, cancel all subsequent Coins and Reload (Solemn Lament)"
        yield _supported_clause("cancel_subsequent_coins", "mid_skill_exhaustion", passive, passive_line,
                                condition_tree=_fact("living_and_departed_pool_exhausted", True),
                                inputs=("living_and_departed_pool_exhausted",), then="status:ReloadLament", recipient="bearer")
        for slot, line, gates in ((1, "If the said Reson. was at 4+ A-Reson., Reload (Solemn Lament) instead",
                                   [_fact("is_highest_absolute_resonance", True), _fact("highest_resonance", 4, "ge")]),
                                  (2, "[Attack End] Reload (Solemn Lament)", [])):
            skill = _identity_sample("lobotomy-ego-solemn-lament-yi-sang", f"skills:{slot}", passive["sha256"])
            conditions = [_fact("resolved_source_component_key", skill["source_component_key"]), *gates]
            yield _supported_clause("request_reload", "attack_end", skill, line, mechanic_id=record["mechanic_id"], recipient="bearer",
                                    condition_tree={"all": conditions}, inputs=tuple(gate["fact"] for gate in conditions))
    elif tag == "MeursaultSporeBulletReloading":
        base, buckshot = "status:MeursaultSporeBulletLong", "status:MeursaultSporeBulletShort"
        axis_rows = [(key, "stack", dictionary.records[key]["resource_profile"]["capacity"]) for key in (base, buckshot)]
        yield _supported_clause("reload", "reload", source, lines[1],
                                reload_spec={"axes": axis_rows, "cost_capacity": 16}, covered_clauses=lines,
                                recipient="bearer", inputs=("ammo_stocks",))
        skill = _identity_sample("lobotomy-ego-hornet-alteration-meursault", "skills:2",
                                 "d159fae261a4155ac7d28bae46eab16cbd380a8bd440c5fc7989137b293a3f19")
        top_up = "[Before Use] At 2 or fewer Spore Round -Base-, consume 6 SP to gain 3 Spore Round -Base-"
        yield _supported_clause("reload", "before_use", skill, top_up, amount=3, mechanic_id=base, unit="stack", recipient="bearer",
                                reload_spec={"axes": [axis_rows[0]], "sp_cost": 6},
                                condition_tree={"all": [_fact("resolved_source_component_key", skill["source_component_key"]),
                                                        {"stock_bound": {"resource_id": base, "axis": "stack", "maximum": 2}}]},
                                inputs=("resolved_source_component_key", "ammo_stocks"))
        passive = _identity_sample("lobotomy-ego-hornet-alteration-meursault", "passives:0", skill["sha256"])
        exchange = ("Before Coin Use of a Coin that spends Spore Round -Buckshot-, if this unit does not have Spore Round -Buckshot-, "
                    "consume 2 SP and 2 Spore Round -Base- to gain 1 Spore Round -Buckshot-")
        coin = _fact("coin_spend_resource_id", buckshot)
        yield _project_steps(passive, "before_coin_use", [exchange], [
            {"action": "request_spend", "mechanic_id": "combat:sp", "unit": "sp", "amount": 2, "recipient": "bearer"},
            {"action": "request_spend", "mechanic_id": base, "unit": "stack", "amount": 2, "recipient": "bearer"},
        ], condition_tree={"all": [coin, {"stock_bound": {"resource_id": buckshot, "axis": "stack", "maximum": 0}},
                                  {"stock_bound": {"resource_id": base, "axis": "stack", "minimum": 2}}]},
                             inputs=("coin_spend_resource_id", "ammo_stocks"))
        conversion = {**_resource_change("spore_base_conversion_spent", base, "stack", "consume", origin="spore_buckshot_conversion"),
                      "execution_fact": "skill_execution_id", "coin_fact": "coin_index", "maximum_amount": 2}
        yield _supported_clause("generate", "resource_consumption_resolved", passive, exchange, mechanic_id=buckshot, unit="stack",
                                recipient="bearer", amount=1, condition_tree={"all": [coin, _resolved_gate(conversion, minimum=2),
                                    _fact("spore_conversion_sp_cost_resolved", True)]},
                                inputs=("coin_spend_resource_id", "spore_base_conversion_spent", "spore_conversion_sp_cost_resolved",
                                        "skill_execution_id", "coin_index", "bearer_id"))


def _assist_defense_rules(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    variants = {"HeishouSupportProtect": ("the-lord-of-hongyuan-hong-lu", "Lordsguard"),
                "BuffetFriendShield": ("haute-couture-the-crimson-god-of-le-rouge-sinclair", "La Garde")}
    if tag not in variants:
        return
    protected, skill = variants[tag]
    identifier = record["mechanic_id"]
    attack = next(line for line in lines if "Unopposed Attack" in line)
    priority = next(line for line in lines if "highest activation priority" in line)
    copy = next((line for line in lines if line.startswith("Then, copy")), attack)
    conditions = [_fact("enemy_unopposed_attack", True), _fact("attack_already_redirected", False),
                  _fact("protected_identity_slug", protected)]
    selector = {"scope": "ally", "bearer": "include", "exclude_fact": "protected_unit_id", "limit": 1,
                "eligibility": {"all": [_fact("assist_defense_eligible", True), _fact("assist_defense_stacks", 0, "gt")]},
                "priorities": [{"field": "assist_defense_stacks", "direction": "desc"}]}
    yield _supported_clause("select_assist_defender", "before_unopposed_attack", source, priority, mechanic_id=identifier,
                            condition_tree={"all": conditions}, recipient_selection=selector, recipient="eligible_ally",
                            protected_identity=protected, selection_scope="shared_assist_defense_priority",
                            covered_clauses=[line for line in lines if line.startswith(("Unique Assist Defense", "This effect counts as Assist Defense"))],
                            inputs=("enemy_unopposed_attack", "attack_already_redirected", "protected_identity_slug", "protected_unit_id", "recipient_pool"),
                            blocked_fields=["assist_defense_equal_stack_priority", "assist_defense_priority_when_eligible_variants_overlap"])
    activation = {"all": [*conditions, _fact("selected_assist_variant", identifier), _fact("selected_defender_id", "bearer_id", "same_as"),
                          {"not": _fact("protected_unit_id", "bearer_id", "same_as")}, _fact("stack", 1, "ge")]}
    yield _supported_clause("request_spend", "assist_defense_selected", source, attack, amount=1, unit="stack", mechanic_id=identifier,
                            condition_tree=activation, recipient="bearer",
                            inputs=("selected_defender_id", "selected_assist_variant", "protected_unit_id", "bearer_id", "stack",
                                    "enemy_unopposed_attack", "attack_already_redirected", "protected_identity_slug"))
    receipt = {**_resource_change("assist_defense_spend", identifier, "stack", "consume"),
               "execution_fact": "incoming_attack_id", "maximum_amount": 1}
    gates = {"all": [*conditions, _fact("selected_assist_variant", identifier), _fact("selected_defender_id", "bearer_id", "same_as"),
                     {"not": _fact("protected_unit_id", "bearer_id", "same_as")}, _resolved_gate(receipt)]}
    yield _project_steps(source, "assist_defense_spend_resolved", list(dict.fromkeys([attack, copy])), [
        {"action": "redirect_attack", "recipient": "bearer", "protected_unit_fact": "protected_unit_id",
         "based_on_resolved_change": receipt},
        {"action": "copy_and_use_skill", "copied_skill": skill, "recipient": "bearer", "after": 0},
    ], condition_tree=gates, inputs=("selected_assist_variant", "selected_defender_id", "protected_unit_id", "bearer_id",
                                      "assist_defense_spend", "incoming_attack_id", "enemy_unopposed_attack",
                                      "attack_already_redirected", "protected_identity_slug"))
    if tag == "HeishouSupportProtect":
        passive = _identity_sample(protected, "passives:1", "0f14c712a00c93352f03f7eb862b63b75521dff5cc960b0729185e0c4abf2ca3")
        line = ("Combat Start: If this unit did not equip a Defense Skill and is about to take an Unopposed Attack, apply 1 Lordsguard to "
                "(highest Reson. / 3) random Heishou Pack allies that have the least Assist Defense Stacks "
                "(max 2 allies; once per Identity; excludes Identities that have Skills that gain Assist Defense )")
        grant = {"scope": "ally", "bearer": "exclude", "limit_from": "highest_resonance",
                 "limit_formula": {"base": 0, "group_size": 3, "maximum": 2},
                 "eligibility": {"all": [_fact("factions", "Heishou Pack", "contains"), _fact("has_skill_that_gains_assist_defense", False),
                                         _fact("lordsguard_already_granted_to_identity", False)]},
                 "priorities": [{"field": "assist_defense_stacks", "direction": "asc"}]}
        yield _supported_clause("apply", "combat_start", passive, line, amount=1, unit="stack", mechanic_id=identifier,
                                recipient="selected_allies", recipient_selection=grant, random=True, limit=1, limit_period="per_identity",
                                condition_tree={"all": [_fact("lord_of_hongyuan_passive_active", True), _fact("owned_gluttony", 5, "ge"),
                                                        _fact("bearer_equipped_defense", False), _fact("enemy_unopposed_attack", True)]},
                                inputs=("highest_resonance", "recipient_pool", "bearer_id", "lord_of_hongyuan_passive_active",
                                        "owned_gluttony", "bearer_equipped_defense", "enemy_unopposed_attack"))


def _synergy_stock_reactions(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    key = record["mechanic_id"]
    if tag == "SelfChargeAlly":
        loss = _resource_change("self_charge_stack_loss", key, "stack", ["consume", "decrease"])
        yield _supported_clause("generate", "resource_loss_resolved", source, lines[1], mechanic_id="status:Charge", unit="count",
                                recipient="bearer", based_on_resolved_change=loss, condition_tree=_resolved_gate(loss),
                                inputs=("bearer_id", "self_charge_stack_loss"))
        for line, event, amount in zip(lines[3:6], ("incoming_skill_attack_end", "attack_end", "turn_end"), (1, 3, 5), strict=True):
            yield _supported_clause("request_spend", event, source, line, amount=amount, unit="stack", mechanic_id=key,
                                    recipient="bearer", covered_clauses=[lines[2]],
                                    condition_tree=_fact("ending_skill_hit_bearer", True) if amount == 1 else None,
                                    inputs=("ending_skill_hit_bearer",) if amount == 1 else ())
    if tag == "ChargeLoad":
        receipt = {**_resource_change("charge_spent", "status:Charge", "count", "consume"), "execution_fact": "skill_execution_id"}
        for employee, rate, cap in ((False, 2.5, 15), (True, 5, 30)):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[2] if employee else lines[1], recipient="bearer",
                                    delivery_scope="outgoing", unit="percent", based_on="value", arithmetic={"multiplier": rate},
                                    maximum_amount=cap, condition_tree={"all": [_resolved_gate(receipt), _fact("is_attack_skill", True),
                                                                                _fact("bearer_is_w_corp_employee", employee)]},
                                    inputs=("value", "charge_spent", "skill_execution_id", "bearer_id", "is_attack_skill", "bearer_is_w_corp_employee"),
                                    blocked_fields=["damage_modifier_layer"])
    if tag == "BuffetThirst":
        coin = [_fact("is_base_attack_skill", True), _fact("coin_target_is_enemy", True),
                _fact("desperate_hunger_already_processed_for_coin", False)]
        for line, target, unit, conditions in (
            (lines[1], "status:Charge", "count", [_fact("charge_count", 1, "ge")]),
            (lines[3], "status:DinnerField", "value", [_fact("buffet_value", 1, "ge"), _fact("charge_count", "charge_count_capacity", "lt_fact")]),
        ):
            yield _supported_clause("request_spend", "coin_start", source, line, mechanic_id=target, unit=unit, amount=1,
                                    recipient="shared_battlefield" if unit == "value" else "bearer",
                                    condition_tree={"all": [*coin, *conditions]}, inputs=tuple(gate["fact"] for gate in [*coin, *conditions]),
                                    blocked_fields=["buffet_refill_order_relative_to_charge_cost"])
        charge = {**_resource_change("desperate_hunger_charge_spent", "status:Charge", "count", "consume", origin="desperate_hunger"),
                  "execution_fact": "skill_execution_id", "coin_fact": "coin_index", "maximum_amount": 1}
        buffet = {**_resource_change("desperate_hunger_buffet_spent", "status:DinnerField", "value", "consume", origin="desperate_hunger"),
                  "execution_fact": "skill_execution_id", "coin_fact": "coin_index", "maximum_amount": 1}
        hp_fallback = {**_resource_change("desperate_hunger_hp_activation", "combat:hp", "hp", "activate", origin="desperate_hunger"),
                       "execution_fact": "skill_execution_id", "coin_fact": "coin_index"}
        fallback_gate = [*coin, _fact("charge_count", 0), _fact("buffet_value", 0)]
        yield _supported_clause("activate_with_hp_cost", "coin_start", source, lines[4], mechanic_id="combat:hp",
                                recipient="bearer", unit="hp", based_on="max_hp", arithmetic={"floor_divisor": 100}, hp_floor=1,
                                activation_receipt_origin="desperate_hunger",
                                condition_tree={"all": fallback_gate},
                                supporting_source={"url": "https://limbusdeck.com/ko/status-dictionary", "section": "Desperate Hunger"},
                                inputs=(*[gate["fact"] for gate in fallback_gate], "max_hp", "current_hp"))
        for applies_bleed, amount in ((False, 5), (True, 10)):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[2] if applies_bleed else lines[1], amount=amount,
                                    recipient="bearer", delivery_scope="outgoing", unit="percent",
                                    condition_tree={"all": [_fact("skill_applies_bleed_or_unique_bleed", applies_bleed),
                                                            {"any": [_resolved_gate(charge), _resolved_gate(hp_fallback, minimum=0)]}]},
                                    inputs=("desperate_hunger_charge_spent", "desperate_hunger_hp_activation", "bearer_id",
                                            "skill_execution_id", "coin_index", "skill_applies_bleed_or_unique_bleed"),
                                    blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("generate", "resource_consumption_resolved", source, lines[3], mechanic_id="status:Charge", unit="count",
                                recipient="bearer", amount=1, condition_tree=_resolved_gate(buffet),
                                inputs=("desperate_hunger_buffet_spent", "bearer_id", "skill_execution_id", "coin_index"))
    if tag == "BeastEyesAlly":
        base_attack = _fact("is_base_attack_skill", True)
        total = {"fact": "cumulative_tigermark_debits", "axis": "spent",
                 "mechanic_ids": ["status:BulletPropellantAlly", "status:BulletPropellantSpecialAlly"]}
        gained = _resource_change("savage_tigermark_gained", "status:BulletPropellantSpecialAlly", "round", "gain")
        yield _supported_clause("expire", "resource_gain_resolved", source, lines[0], recipient="bearer",
                                condition_tree=_resolved_gate(gained), inputs=("savage_tigermark_gained", "bearer_id"))
        yield _supported_clause("modify_stat", "skill_roll", source, lines[2], recipient="bearer", parameter="clash_power",
                                based_on_status_axis_sum=total, arithmetic={"exact_group_size": 2}, direction="decrease", maximum_amount=10,
                                condition_tree=base_attack, inputs=("cumulative_tigermark_debits", "is_base_attack_skill"),
                                blocked_fields=["clash_penalty_rounding_for_odd_spend_totals"])
        yield _supported_clause("generate", "turn_start", source, lines[3], recipient="bearer", mechanic_id="status:Protection", unit="count",
                                based_on="bearer_missing_hp_percent", arithmetic={"floor_divisor": 10}, maximum_amount=5,
                                condition_tree={"status_axis_sum": {**total, "minimum_amount": 8}},
                                inputs=("cumulative_tigermark_debits", "bearer_missing_hp_percent"))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[4], recipient="bearer", delivery_scope="outgoing", unit="percent",
                                based_on="bearer_missing_hp_percent", arithmetic={"offset": 75}, maximum_amount=150,
                                condition_tree={"all": [{"status_axis_sum": {**total, "minimum_amount": 14}}, base_attack,
                                                        _fact("clash_lost", True), _fact("coin_is_unbreakable", True)]},
                                inputs=("cumulative_tigermark_debits", "is_base_attack_skill", "clash_lost", "coin_is_unbreakable", "bearer_missing_hp_percent"),
                                blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("modify_damage", "attack_hit", source, lines[5], recipient="bearer", delivery_scope="outgoing", unit="percent",
                                based_on_difference=("target_current_hp_percent", "bearer_current_hp_percent"), maximum_amount=50,
                                condition_tree={"all": [{"status_axis_sum": {**total, "minimum_amount": 20}}, _fact("is_ego_skill", False),
                                                        _fact("target_current_hp_percent", "bearer_current_hp_percent", "gt_fact")]},
                                inputs=("cumulative_tigermark_debits", "is_ego_skill", "target_current_hp_percent", "bearer_current_hp_percent"),
                                blocked_fields=["damage_modifier_layer"])
    if tag == "CuredFilm":
        line = lines[1]
        gate = {"all": [_fact("stack", 0, "gt"), _fact("enemy_about_to_hit_bearer", True), _fact("shell_protection_used_this_turn", False)]}
        yield _supported_clause("request_spend", "before_hit_received", source, line, based_on="stack", arithmetic={"ceiling_divisor": 2},
                                mechanic_id=key, unit="stack", recipient="bearer", condition_tree=gate,
                                inputs=("stack", "enemy_about_to_hit_bearer", "shell_protection_used_this_turn"))
        loss = {**_resource_change("shell_stack_spent", key, "stack", "consume", origin="hardened_shell_barrier"),
                "execution_fact": "incoming_hit_id"}
        yield _supported_clause("generate", "resource_consumption_resolved", source, line, mechanic_id="status:Protection", unit="count",
                                recipient="bearer", based_on_resolved_change=loss, condition_tree=_resolved_gate(loss),
                                inputs=("bearer_id", "shell_stack_spent", "incoming_hit_id"))
    if tag == "ReleaseBreath":
        gain = _resource_change("poise_gain", "status:Breath", "potency", "gain", origin=["skill", "coin"])
        yield _supported_clause("generate", "resource_gain_resolved", source, lines[1], mechanic_id="status:Breath", unit="count",
                                recipient="bearer", amount=1, condition_tree={"all": [_resolved_gate(gain), _fact("poise_potency", 20, "ge")]},
                                inputs=("poise_gain", "bearer_id", "poise_potency"), blocked_fields=["threshold_check_relative_to_potency_gain"])
    if tag == "ReadyToListenHonglu":
        yield _supported_clause("generate", "turn_end", source, lines[1], based_on="stack", mechanic_id="status:Protection", unit="count",
                                recipient="bearer", at="next_turn", inputs=("stack",), blocked_fields=["protection_vs_stack_spend_order"])
        yield _supported_clause("request_spend", "turn_end", source, lines[2], based_on="stack", unit="stack", mechanic_id=key,
                                recipient="bearer", condition_tree=_fact("stack", 2), inputs=("stack",))
        spend = {**_resource_change("narrate_stack_spent", key, "stack", "consume", origin="max_stack_turn_end"), "maximum_amount": 2}
        yield _supported_clause("generate", "resource_consumption_resolved", source, lines[2], amount=2, unit="stack",
                                mechanic_id="status:TimeToListenHonglu", recipient="bearer", at="next_turn",
                                condition_tree=_resolved_gate(spend, minimum=2), inputs=("narrate_stack_spent", "bearer_id"))
        yield _supported_clause("prevent_status_gain", "status_gain_attempt", source, lines[4], mechanic_id=key, recipient="bearer",
                                condition_tree=_fact("bearer_has_time_to_listen", True), inputs=("bearer_has_time_to_listen",))
    if tag == "LanternGregBigBird":
        yield _supported_clause("request_spend", "turn_end", source, lines[2], based_on="stack", unit="stack", mechanic_id=key,
                                recipient="bearer", condition_tree={"all": [_fact("stack", 8), _fact("enemies_on_field", True)]},
                                inputs=("stack", "enemies_on_field"))
        spend = {**_resource_change("lamp_stack_spent", key, "stack", "consume", origin="max_stack_turn_end"), "maximum_amount": 8}
        yield _project_steps(source, "resource_consumption_resolved", lines[2:5], [
            {"action": "generate", "parameter": "aggro", "recipient": "bearer_leftmost_slot", "amount": 10, "at": "next_turn"},
            {"action": "apply", "mechanic_id": "status:DelusionGregBigBird", "amount": 3, "unit": "stack", "recipient": "selected_enemy",
             "at": "next_turn", "recipient_selection": {"scope": "enemy", "bearer": "include", "limit": 1,
                 "eligibility": _fact("is_core", True), "priorities": [{"field": "hp", "direction": "desc"}]}},
        ], condition_tree=_resolved_gate(spend, minimum=8), inputs=("lamp_stack_spent", "bearer_id", "recipient_pool"),
                             blocked_fields=["target_selection_timing_for_delayed_dazzle"])
    if tag == "LegStrengthHorseYisang":
        yield _supported_clause("apply", "before_attack", source, lines[2], based_on="stack", unit="potency", mechanic_id="status:Vibration",
                                recipient="main_target", remaining_cap={"used_fact": "tremor_potency_inflicted_by_status_this_turn", "maximum": 6},
                                inputs=("stack", "tremor_potency_inflicted_by_status_this_turn"))
    if tag == "ArrowInTheEyeFau":
        yield _supported_clause("generate", "turn_start", source, lines[1], mechanic_id="status:Laceration", unit="potency", based_on="stack",
                                recipient="bearer", inputs=("stack",), supersedes_action="generate")
        yield _supported_clause("modify_stat", "stat_check", source, lines[2], based_on="stack", direction="decrease",
                                parameter="defense_level", recipient="bearer", inputs=("stack",), blocked_fields=["expiry_phase_relative_to_stat_refresh"])
        yield _supported_clause("generate", "turn_end", source, lines[3], amount=1, mechanic_id="status:Vulnerable", unit="count",
                                recipient="bearer", at="next_turn", condition_tree={"all": [_fact("stack", 2, "ge"), _fact("arrow_fragile_granted_this_turn", False)]},
                                inputs=("stack", "arrow_fragile_granted_this_turn"))
        selector = {"scope": "field", "bearer": "include", "limit": 1, "eligibility": _fact("identity_slug", "shi-east-section-3-faust")}
        yield _supported_clause("return_resource", "expiry", source, lines[4], based_on="stack", unit="arrow", mechanic_id="status:ArrowShiFau",
                                recipient="selected_identity", recipient_selection=selector, supersedes_action="return_resource",
                                condition_tree=_fact("expiry_reason", ["death", "retreat", "buff_removal", "buff_expiration"], "in"),
                                inputs=("stack", "expiry_reason", "recipient_pool"), blocked_fields=["arrow_return_when_faust_is_absent"])
    if tag == "CentipedePoison":
        selector = {"scope": "ally", "bearer": "exclude", "limit": 1,
                    "priorities": [{"status_axis": {"id": key, "axis": "stack"}, "direction": "asc"}]}
        for focused in (False, True):
            pool = {**selector, "eligibility": _fact("is_part", True)} if focused else selector
            yield _supported_clause("transfer_status", "bearer_defeated", source, lines[3], based_on="stack", unit="stack", mechanic_id=key,
                                    recipient="selected_ally", recipient_selection=pool, condition_tree=_fact("focused_encounter", focused),
                                    inputs=("stack", "focused_encounter", "bearer_id", "recipient_pool"),
                                    blocked_fields=["transfer_merge_with_recipient_existing_venom", "eligible_part_after_core_defeat"])


def _synergy_status_sequences(record):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    key = record["mechanic_id"]
    if tag in {"CriHurtNightStiletto", "HorrHurtNightStiletto"}:
        amount = 1 if tag == "CriHurtNightStiletto" else 3
        yield _supported_clause("generate", "tremor_burst_received", source, lines[1], amount=amount, unit="count",
                                mechanic_id="status:Laceration", recipient="bearer", limit=2, limit_period="turn",
                                condition_tree=_fact("wound_burst_activations_this_turn", 2, "lt"), inputs=("wound_burst_activations_this_turn",))
        yield _supported_clause("prevent_status_gain", "status_gain_attempt", source, lines[2], mechanic_id="status:HurtNightStiletto",
                                recipient="affected_unit_or_part", condition_tree=_fact("incoming_status_id", "status:HurtNightStiletto"),
                                inputs=("incoming_status_id",))
        if tag == "CriHurtNightStiletto":
            yield _supported_clause("generate", "turn_end", source, lines[3], based_on="stack", arithmetic={"offset": -1}, minimum_amount=0,
                                    unit="count", mechanic_id="status:Binding", recipient="bearer", at="next_turn", inputs=("stack",))
    if tag in {"EchoOfMansion", "GodokPanicType"}:
        echo = tag == "EchoOfMansion"
        panic_line = lines[1]
        can_change = {"all": [_fact("bearer_has_sp", True), _fact("bearer_panic_type_can_change", True)]}
        yield _supported_clause("set_panic_type", "panic_type_check", source, panic_line,
                                destination_label="Echoes of the Manor" if echo else "Solitude", recipient="bearer", condition_tree=can_change,
                                inputs=("bearer_has_sp", "bearer_panic_type_can_change"))
        fallback = {"any": [_fact("bearer_has_sp", False), _fact("bearer_uses_source_panic_exception", True)]}
        if echo:
            yield _supported_clause("apply", "panic_started", source, panic_line, amount=2, unit="count", mechanic_id=key,
                                    recipient="selected_allies", at="next_turn", condition_tree=_fact("resolved_panic_type", "Echoes of the Manor"),
                                    recipient_selection={"scope": "ally", "bearer": "exclude", "limit": 2, "random": True},
                                    inputs=("resolved_panic_type", "bearer_id", "recipient_pool"))
            yield _supported_clause("modify_stat", "coin_flip_probability", source, lines[2], amount=-10, unit="percent",
                                    parameter="heads_probability", recipient="bearer", condition_tree=fallback,
                                    inputs=("bearer_has_sp", "bearer_uses_source_panic_exception"), blocked_fields=["heads_probability_layer"])
            expiry_index, stack_index, exception_index = 3, 4, 5
        else:
            yield _supported_clause("generate", "turn_end", source, lines[2], amount=2, unit="count", mechanic_id="status:Sinking",
                                    recipient="bearer", condition_tree=fallback, inputs=("bearer_has_sp", "bearer_uses_source_panic_exception"))
            for line, stage, amount in ((lines[7], "low_morale", 2), (lines[8], "panic", 3)):
                yield _supported_clause("generate", "turn_end", source, line, amount=amount, unit="count", mechanic_id="status:Sinking",
                                        recipient="bearer", covered_clauses=[lines[6]], condition_tree={"all": [can_change,
                                            _fact("resolved_panic_type", "Solitude"), _fact("resolved_morale_stage", stage)]},
                                        inputs=("bearer_has_sp", "bearer_panic_type_can_change", "resolved_panic_type", "resolved_morale_stage"))
            expiry_index, stack_index, exception_index = 3, 4, 5
        yield _supported_clause("decrease", "turn_end", source, lines[expiry_index], amount=1, unit="count" if echo else "stack",
                                mechanic_id=key, recipient="bearer")
        yield _supported_clause("replace_stock", "status_application", source, lines[stack_index], based_on="incoming_amount",
                                unit="count" if echo else "stack", mechanic_id=key, recipient="bearer",
                                condition_tree=_fact("applied_status_id", key), inputs=("incoming_amount", "applied_status_id"))
        yield _supported_clause("choose_non_sp_branch", "panic_type_check", source, lines[exception_index], recipient="bearer",
                                condition_tree=fallback, inputs=("bearer_has_sp", "bearer_uses_source_panic_exception"),
                                blocked_fields=["which_sp_enemies_use_source_panic_exception"])
    if tag in {"DawnFaust", "DawnFaustDying"}:
        for line in lines:
            if "activate Burn on target; then" not in line:
                continue
            final_coin = line.startswith("On final Coin Hit")
            skill = "Sunset Blade" if final_coin else "Blazing Strike"
            conditions = [_fact("skill_name", skill)]
            if final_coin:
                conditions.extend([_fact("is_final_coin", True), _fact("target_burn_source_value", 15, "ge")])
            else:
                conditions.append(_fact("hit_target_is_enemy", True))
            yield _project_steps(source, "on_hit", [line], [
                {"action": "trigger_status", "mechanic_id": "status:Combustion", "recipient": "target"},
                {"action": "decrease", "mechanic_id": "status:Combustion", "amount": 1, "unit": "count", "recipient": "target", "after": 0},
            ], condition_tree={"all": conditions}, inputs=tuple(item["fact"] for item in conditions),
                                 blocked_fields=["burn_activation_resolution_for_this_skill", *(["unqualified_burn_threshold_axis"] if final_coin else [])])
    if tag == "NiddlePinnedAlly":
        yield _project_steps(source, "on_use", [lines[2]], [
            {"action": "trigger_status", "mechanic_id": "status:Laceration", "recipient": "bearer"},
            {"action": "decrease", "mechanic_id": "status:Laceration", "amount": 1, "unit": "count", "recipient": "bearer", "after": 0},
        ], condition_tree={"all": [_fact("is_attack_skill", True), _fact("taxidermized_already_triggered_for_skill", False)]},
                             inputs=("is_attack_skill", "taxidermized_already_triggered_for_skill"),
                             blocked_fields=["forced_bleed_activation_interaction_with_count_debit"])
        yield _project_steps(source, "turn_end", [lines[3]], [
            {"action": "generate", "mechanic_id": identifier, "unit": "count", "amount": amount, "recipient": "bearer", "at": "next_turn"}
            for identifier, amount in (("status:Laceration", 2), ("status:ResultReduction", 1), ("status:Binding", 2))])
    if tag in {"ProtectStanceRyoshu", "SojiRyoshuShin", "AengduNewArmIshmael", "Snare", "StigmaWorkshopHandStep1"}:
        if tag == "ProtectStanceRyoshu":
            yield _project_steps(source, "turn_end", [lines[3]], [
                {"action": "generate", "mechanic_id": "status:Breath", "unit": "potency", "amount": 3, "recipient": "bearer"},
                {"action": "generate", "mechanic_id": "status:Breath", "unit": "count", "amount": 1, "recipient": "bearer"},
                {"action": "generate", "parameter": "aggro", "amount": 5, "recipient": "bearer_leftmost_slot", "at": "next_turn"},
            ])
        elif tag == "SojiRyoshuShin":
            yield _project_steps(source, "on_use", [lines[1]], [
                {"action": "generate", "mechanic_id": "status:Breath", "unit": axis, "amount": amount, "recipient": "bearer"}
                for axis, amount in (("potency", 2), ("count", 1))
            ], condition_tree=_fact("is_base_attack_skill", True), inputs=("is_base_attack_skill",))
        elif tag == "AengduNewArmIshmael":
            yield _project_steps(source, "combat_end", [lines[2]], [
                {"action": "expire", "mechanic_id": key, "recipient": "bearer"},
                {"action": "generate", "mechanic_id": "status:Breath", "unit": "count", "amount": 2, "recipient": "bearer"},
            ])
        elif tag == "Snare":
            yield _project_steps(source, "turn_end", [lines[1]], [
                {"action": "generate", "mechanic_id": "status:Burst", "unit": "potency", "based_on": "bearer_current_speed",
                 "maximum_amount": 5, "recipient": "bearer"},
                {"action": "generate", "mechanic_id": "status:Binding", "unit": "count", "amount": 1, "recipient": "bearer", "at": "next_turn"},
            ], inputs=("bearer_current_speed",))
        else:
            yield _project_steps(source, "turn_start", [lines[2]], [
                {"action": "generate", "mechanic_id": "status:Combustion", "unit": axis, "based_on": "stack",
                 "arithmetic": {"floor_divisor": group}, "recipient": "bearer", **({"after": 0} if axis == "count" else {})}
                for axis, group in (("potency", 5), ("count", 10))
            ], inputs=("stack",))
    if tag == "RougeIshmaelCocoon":
        line = next((line for line in lines if line == "Cannot Retreat"), None)
        if line:
            yield _supported_clause("prevent_retreat", "retreat_attempt", source, line, recipient="bearer",
                                    blocked_fields=["interaction_with_forced_retreat"])
    if tag == "NailPersonality":
        yield _project_steps(source, "turn_start", [lines[1]], [
            {"action": "generate", "mechanic_id": "status:Laceration", "unit": "potency", "amount": 1, "recipient": "bearer"},
            {"action": "generate", "mechanic_id": "status:Laceration", "unit": "count", "based_on": "count", "recipient": "bearer"},
        ], inputs=("count",))
    if tag == "StigmaWorkshopCelloCaseOne":
        yield _supported_clause("generate", "turn_end", source, lines[3], recipient="bearer", mechanic_id="status:Combustion",
                                unit="potency", based_on="stack", arithmetic={"offset": -20, "floor_divisor": 2}, at="next_turn",
                                condition_tree={"all": [_fact("stack", 20, "ge"), _fact("stack", 30, "lt")]}, inputs=("stack",))
        yield _project_steps(source, "turn_end", [lines[4]], [
            {"action": "generate", "mechanic_id": "status:Combustion", "unit": axis, "amount": amount, "recipient": "bearer", "at": "next_turn"}
            for axis, amount in (("potency", 5), ("count", 2))
        ], condition_tree=_fact("stack", 30), inputs=("stack",))
    if tag in {"FaubismMaskMeursault", "FaubismWolfMaskRodion"}:
        for line in lines:
            if not line.endswith("(once per turn)"):
                continue
            if "target does not have Bleed" in line:
                event, amount, status = "before_hit", 2, "status:Laceration"
                conditions = [_fact("is_base_skill", True), _fact("target_has_bleed", False)]
            else:
                color = "bleu" if "[Bleu]" in line else "rouge"
                event, amount, status = "on_hit", 1, "status:Sinking" if color == "bleu" else "status:Laceration"
                conditions = [_fact(f"target_mauled_color_{color}_stack", 3, "ge")]
            cap = f"faubism_{status.removeprefix('status:').lower()}_activated_this_turn"
            conditions.append(_fact(cap, False))
            yield _supported_clause("apply", event, source, line, mechanic_id=status, unit="count", amount=amount,
                                    recipient="target", condition_tree={"all": conditions}, limit=1, limit_period="turn",
                                    inputs=tuple(gate["fact"] for gate in conditions))
    if tag == "FourDimensionYisang":
        gain = _resource_change("charge_gain", "status:Charge", "count", "gain", origin="skill")
        yield _supported_clause("generate", "resource_gain_resolved", source, lines[4], amount=1, unit="count", mechanic_id="status:Charge",
                                recipient="bearer", condition_tree={"all": [_resolved_gate(gain), _fact("stack", 3, "ge")]},
                                inputs=("bearer_id", "charge_gain", "stack"))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[5], unit="percent", recipient="bearer", delivery_scope="outgoing",
                                based_on="bearer_charge_potency", arithmetic={"multiplier": 4}, maximum_amount=20,
                                condition_tree={"all": [_fact("stack", 4, "ge"), _fact("damage_from_bearer_skill", True)]},
                                inputs=("stack", "damage_from_bearer_skill", "bearer_charge_potency"), blocked_fields=["damage_modifier_layer"])
    if tag == "ThirstyRose":
        yield _supported_clause("status_damage", "turn_end", source, lines[1], recipient="bearer", affinity="lust", unit="hp",
                                based_on="bearer_max_hp", arithmetic={"divisor": 100}, maximum_amount=30, amount_basis="unrounded_formula",
                                condition_tree=_fact("bearer_bleed_potency", 10, "ge"), inputs=("bearer_bleed_potency", "bearer_max_hp"),
                                blocked_fields=["damage_layer_and_rounding"])
    if tag == "EmpathicDistressAlly":
        yield _supported_clause("modify_damage", "hit_received", source, lines[3], recipient="bearer", delivery_scope="incoming",
                                based_on="bearer_tremor_potency", maximum_amount=15, unit="percent",
                                condition_tree=_fact("incoming_hit_is_critical_attack", True),
                                inputs=("incoming_hit_is_critical_attack", "bearer_tremor_potency"), blocked_fields=["damage_modifier_layer"])
    if tag == "VibrationCrack":
        yield _supported_clause("raise_stagger_level", "bearer_staggered", source, lines[0], amount=1, recipient="bearer",
                                covered_clauses=[lines[1]], condition_tree={"all": [_fact("tremor_potency_plus_count", 20, "ge"),
                                                                                   _fact("stagger_level_at_maximum", False)]},
                                inputs=("tremor_potency_plus_count", "stagger_level_at_maximum"))
    if tag == "BlackNightmareYisang":
        for identifier, recipient, target in (("status:Sinking", "target", "hit_target_id"), ("status:Breath", "bearer", "bearer_id")):
            gates = [_fact("skill_name", "Furioso-Replica"), _fact("application_trigger", "on_hit"),
                     *_application_gate(identifier, "potency", target)]
            yield _supported_clause("amplify_status_application", "status_application", source, lines[2], amount=1,
                                    unit="potency", mechanic_id=identifier, recipient=recipient, requires_same_target=recipient == "target",
                                    requires_additional_application=True, condition_tree={"all": gates}, covered_clauses=[lines[1]],
                                    inputs=tuple(dict.fromkeys([*(gate["fact"] for gate in gates), target])))
        yield _supported_clause("apply", "on_hit", source, lines[3], amount=3, unit="count", mechanic_id="status:Sinking",
                                recipient="target", limit=1, limit_period="per_target",
                                condition_tree={"all": [_fact("skill_name", "Furioso-Replica"),
                                                        _fact("furioso_count_already_applied_to_target", False)]},
                                inputs=("skill_name", "furioso_count_already_applied_to_target"),
                                blocked_fields=["target_activation_limit_reset_scope"])
    if tag in {"BlessingAlly", "DespairAlly"}:
        in_despair = tag == "DespairAlly"
        for index, event, qualifier in ((1, "clash_end", ()), (2, "on_hit" if in_despair else "hit_received",
                 (_fact("is_base_attack_skill", True), _fact("coin_index", 1)) if in_despair else ())):
            activations = f"{'despair' if in_despair else 'blessing'}_{event}_applications_this_turn"
            recipient = "attacker" if event == "hit_received" else "target"
            base_amount = 1 if in_despair else 2
            yield _supported_clause("apply", event, source, lines[index], mechanic_id="status:Sinking", recipient=recipient,
                                    unit="count" if in_despair else "potency", based_on="bearer_sp",
                                    arithmetic={"multiplier": -1 if in_despair else 1, "offset": 20 * base_amount, "floor_divisor": 20},
                                    minimum_amount=base_amount, maximum_amount=base_amount + 2,
                                    condition_tree={"all": [*qualifier, _fact(activations, 1, "lt")]}, covered_clauses=[lines[3]],
                                    limit=1, limit_period="turn",
                                    inputs=("bearer_sp", activations, *(condition["fact"] for condition in qualifier)),
                                    blocked_fields=["whether_clash_and_hit_share_one_turn_activation_limit"])


def _faction_synergy_projections(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "OathFieldDonQuixote":
        ally = _fact("skill_user_is_allied_identity", True)
        shield_caps = {"multiplier_formula": {"based_on": "preservation_potency_on_don_quixote", "multiplier": 2, "maximum": 10},
                       "divisor": 100}
        yield _supported_clause("grant_status", "on_use", source, lines[2], recipient="allied_skill_user",
                                mechanic_id="combat:shield", unit="hp", based_on="skill_user_max_hp", arithmetic=shield_caps,
                                amount_basis="unrounded_formula", covered_clauses=[lines[1]], limit=1, limit_period="turn",
                                condition_tree={"all": [ally, _fact("allied_skill_user_received_oath_shield_this_turn", False)]},
                                inputs=("skill_user_is_allied_identity", "skill_user_max_hp", "preservation_potency_on_don_quixote",
                                        "allied_skill_user_received_oath_shield_this_turn"), blocked_fields=["shield_rounding"])
        faction = _fact("affected_unit_factions", "Le Noir", "contains")
        for line, stat, group, cap in ((lines[4], "offense_level", 3, 2), (lines[5], "defense_level", 2, 3)):
            yield _supported_clause("modify_stat", "stat_check", source, line, recipient="allied_identity", parameter=stat,
                                    based_on="preservation_potency_on_don_quixote", arithmetic={"floor_divisor": group}, maximum_amount=cap,
                                    covered_clauses=[lines[3]], condition_tree={"all": [_fact("affected_unit_is_allied_identity", True), faction]},
                                    inputs=("affected_unit_is_allied_identity", "affected_unit_factions", "preservation_potency_on_don_quixote"))
        unique = [key for key, row in dictionary.records.items() if any(line == "Unique Charge" for line in row.get("clauses", ()))]
        stock_gates = []
        for pools, axes in ((["status:Charge"], {"unit": "count"}), (unique, {})):
            if not pools:
                continue
            spend = {"fact": "attacking_skill_charge_spent", "matches": {"resource_id": pools, "action": "consume", **axes},
                     "owner_fact": "attacker_id", "execution_fact": "skill_execution_id"}
            stock_gates.append(_resolved_gate(spend))
        le_noir = {"all": [_fact("attacker_is_allied_identity", True), _fact("attacker_factions", "Le Noir", "contains")]}
        for favored, amount in ((False, 10), (True, 20)):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[9], recipient="enemy_target", amount=amount, unit="percent",
                                    delivery_scope="incoming", condition_tree={"all": [_fact("target_is_enemy", True), {"any": stock_gates},
                                        le_noir if favored else {"not": le_noir}]},
                                    inputs=("target_is_enemy", "attacker_id", "skill_execution_id", "attacker_is_allied_identity",
                                            "attacker_factions", "attacking_skill_charge_spent"),
                                    blocked_fields=["damage_modifier_layer", "unique_charge_sources_without_explicit_family_label"])
    if tag == "RootSoupKimPersonal":
        grant = {"scope": "ally", "bearer": "exclude", "eligibility": _fact("factions", "Blade Lineage", "contains")}
        yield _supported_clause("apply", "resonance_activated", source, lines[2], recipient="other_allied_identities",
                                destination_label="Swordplay of the Homeland - The True Essence", recipient_selection=grant,
                                condition_tree=_fact("resolved_resonance_affinity", "pride"),
                                inputs=("resolved_resonance_affinity", "bearer_id", "recipient_pool"),
                                blocked_fields=["true_essence_grant_axis_and_amount", "true_essence_distinct_definition_id"])
        yield _supported_clause("modify_stat", "skill_roll", source, lines[8], recipient="bearer", parameter="final_power",
                                based_on="blade_lineage_allies_on_field", arithmetic={"floor_divisor": 3}, maximum_amount=2,
                                condition_tree={"all": [_fact("bearer_has_true_essence", True), _fact("is_base_attack_skill", True)]},
                                inputs=("bearer_has_true_essence", "is_base_attack_skill", "blade_lineage_allies_on_field"),
                                covered_clauses=[lines[7]], blocked_fields=["blade_lineage_allies_count_inclusion_of_bearer"])
    if tag == "DawnLight":
        unique_burn = [identifier for identifier, row in dictionary.records.items() if "Unique Burn" in row.get("clauses", ())]
        application = {"any": [{"mechanic_action": {"fact": "skill_mechanic_actions", "mechanic_ids": ["status:Combustion"],
                                                     "actions": ["apply"], "axes": ["potency", "count"]}},
                               {"mechanic_action": {"fact": "skill_mechanic_actions", "mechanic_ids": unique_burn, "actions": ["apply"]}}]}
        base = _fact("is_base_skill", True)
        for wrath, amount in ((False, 10), (True, 15)):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[2] if wrath else lines[1], amount=amount, unit="percent",
                                    recipient="bearer", delivery_scope="outgoing", condition_tree={"all": [base, application, _fact("skill_is_wrath", wrath)]},
                                    inputs=("is_base_skill", "skill_mechanic_actions", "skill_is_wrath"), blocked_fields=["damage_modifier_layer"])
        for faction, stat in ((False, "clash_power"), (True, "base_power")):
            yield _supported_clause("modify_stat", "skill_roll", source, lines[4] if faction else lines[3], amount=1, parameter=stat,
                                    recipient="bearer", condition_tree={"all": [base, application, _fact("bearer_is_dawn_office_identity", faction)]},
                                    inputs=("is_base_skill", "skill_mechanic_actions", "bearer_is_dawn_office_identity"))


def _resource_cycle_rules(record, dictionary):
    tag, lines, source = record["source_key"], record.get("clauses", ()), record["source"]
    if tag == "TimeRentalTwoPersonality" and len(lines) == 5 and lines[0] == "Turn End at 2+ Count:":
        targets = (("status:Agility", "count"), ("status:ParryingResultUp", "value"), ("status:Vulnerable", "count"))
        yield _project_steps(source, "turn_end", lines[:2], [
            {"action": "generate", "mechanic_id": mechanic, "unit": unit, "recipient": "bearer",
             "based_on": "count", "arithmetic": {"offset": -1}, "at": "next_turn"} for mechanic, unit in targets
        ], condition_tree=_fact("count", 2, "ge"), inputs=("count",))
        bind = {"all": [_fact("count", 1), _fact("stack", 1, "ge")]}
        yield _supported_clause("generate", "turn_end", source, lines[3], mechanic_id="status:Binding", unit="count",
                                based_on="stack", arithmetic={"multiplier": 2, "offset": -2}, recipient="bearer", at="next_turn",
                                inputs=("count", "stack"), condition_tree=bind, catalog_projection_only=True,
                                blocked_fields=["stack_zero_binding_behavior"])
        yield _project_steps(source, "turn_start", [lines[2]], [
            {"action": "expire", "mechanic_id": record["mechanic_id"], "recipient": "bearer"},
            {"action": "apply_stagger", "recipient": "bearer"},
        ], inputs=("pending_bind", "pending_haste", "stagger_check_scheduled"),
                             condition_tree={"all": [_fact("stagger_check_scheduled", True), _fact("pending_bind", "pending_haste", "gt_fact")]},
                             blocked_fields=["stagger_check_scope_relative_to_count_one", "expiry_and_stagger_order"])
        yield _project_steps(source, "turn_end", [lines[4]], [
            {"action": "increase", "mechanic_id": record["mechanic_id"], "unit": "stack", "amount": 1, "recipient": "bearer"},
            {"action": "decrease", "mechanic_id": record["mechanic_id"], "unit": "count", "amount": 1, "recipient": "bearer",
             "account_count": True},
        ], condition_tree=_fact("count", 0, "gt"), inputs=("count",), blocked_fields=["turn_end_grants_vs_stock_tick_order"])
    if tag == "WOverCharge" and len(lines) == 8 and lines[1] == "Become Immobilized":
        yield _supported_clause("set_combat_state", "status_active", source, lines[1], new_state="immobilized", recipient="bearer")
        yield _supported_clause("modify_damage", "attack_hit", source, lines[2], based_on="bearer_charge_potency", unit="percent",
                                arithmetic={"multiplier": 5, "offset": 10}, maximum_amount=25, recipient="bearer",
                                delivery_scope="incoming", direction="decrease", resource_id="status:Charge", inputs=("bearer_charge_potency",),
                                blocked_fields=["damage_modifier_layer"])
        for event, line, mechanic, recipient in (("turn_start", lines[3], "status:ChargeForceField", "bearer"),
                                                 ("aggro_check", lines[5], "status:Aggro", "leftmost_slot")):
            facts = ("bearer_charge_potency", "overcharge_active_for_derived_grant")
            gate = {"all": [_fact(facts[0], 0, "ge"), _fact(facts[1], True)]}
            timing = "grant_vs_panic_or_corrosion_expiry" if event == "turn_start" else "aggro_grant_timing"
            yield _supported_clause("grant_status_based_on_resource", event, source, line, recipient=recipient,
                                    resource_id="status:Charge", mechanic_id=mechanic, maximum=5, inputs=facts, condition_tree=gate,
                                    blocked_fields=["amount_per_charge_potency", timing])
        yield _project_steps(source, "turn_end", [lines[4]], [
            {"action": "generate", "mechanic_id": "status:Charge", "unit": "count", "amount": 10, "recipient": "bearer"},
            {"action": "generate", "mechanic_id": "status:Enhancement", "unit": "count", "amount": 2, "recipient": "bearer", "at": "next_turn"},
            {"action": "expire", "mechanic_id": record["mechanic_id"], "recipient": "bearer"},
        ], blocked_fields=["charge_grant_timing_and_turn_end_order"])
        yield _project_steps(source, "hit_received", [lines[6]], [
            {"action": "generate", "mechanic_id": "status:Charge", "unit": "count", "amount": 1, "recipient": "bearer"},
            {"action": "generate", "mechanic_id": "status:ChargeLoad", "unit": "value", "amount": 1, "recipient": "bearer", "at": "next_turn"},
        ], condition_tree=_fact("overcharge_hit_activations_this_turn", 5, "lt"), inputs=("overcharge_hit_activations_this_turn",),
                             limit=5, limit_period="turn", blocked_fields=["charge_grant_timing"])
        yield _supported_clause("expire", "turn_start", source, lines[7], recipient="bearer",
                                condition_tree={"any": [_fact("panicked", True), _fact("ego_corroded", True)]},
                                inputs=("panicked", "ego_corroded"))
        yield _supported_clause("expire", "stagger_applied", source, lines[7], recipient="bearer")
    if tag == "VibrationFocusing" and len(lines) == 5 and "sum of Charge Potency or Unique Charge" in lines[0]:
        charge_sum = {"fact": "attacker_charge_status_stocks", "axis": "potency",
                      "mechanic_ids": _variant_family(dictionary, "status:Charge")}
        no_drain = {"all": [_fact("burst_was_from_skill_or_passive", True), _fact("burst_source_factions", "Le Noir", "contains")]}
        yield _project_steps(source, "tremor_burst", lines[:2], [
            {"action": "status_damage", "recipient": "bearer", "unit": "hp", "affinity": "sloth",
             "based_on": "potency", "amount_basis": "unrounded_formula", "arithmetic": {
                 "multiplier_formula": {"sum_status_axis": charge_sum, "offset": 60, "multiplier": 8, "maximum": 120},
                 "divisor": 100,
             }},
            {"action": "decrease", "mechanic_id": record["mechanic_id"], "recipient": "bearer", "unit": "count", "amount": 1,
             "account_count": True, "condition_tree": {"not": no_drain}},
        ], condition_tree=_fact("count", 0, "gt"), inputs=("count", "potency", "attacker_charge_status_stocks",
                             "burst_was_from_skill_or_passive", "burst_source_factions"),
                             blocked_fields=["final_damage_rounding", "damage_vs_count_event_order"])
        yield _supported_clause("raise_stagger_threshold", "tremor_burst_from_skill", source, lines[2], based_on="potency", unit="hp",
                                recipient="bearer", inputs=("potency",))


def _component_resource_transitions(record, dictionary):
    tag = record["source_key"]
    identifier = record["mechanic_id"]
    if tag == "TimeRentalTwoPersonality":
        for slug, amount, digest in (
            ("t-corp-class-2-collection-staff-rodion", 3, "4d8e62e5db2791797a41e884ad2ddceaee7ea2b58ec6341f3148cf9bdae216bc"),
            ("t-corp-class-3-collection-staff-don-quixote", 4, "8e576f6843a6cb01a9ed8700149398850e5f4eba8cf330dc1c18ae410319f904"),
            ("t-corp-class-3-vdcu-staff-outis", 4, "80c2050d7b9c554ad3c5e66a2747373d6f8c80ce18542981e837eea15af84e06"),
        ):
            source = _identity_sample(slug, "defense_skills:0", digest)
            gate = {"all": [_fact("borrowed_time_guard_owner", slug), _fact("already_has_borrowed_time", False),
                            _fact("borrowed_time_guard_grants_this_turn", 1, "lt")]}
            yield _supported_clause("generate", "combat_start", source,
                                    f"[Combat Start] If this unit is not in a Borrowed Time state, gain {amount} Borrowed Time at Turn End (once per turn)",
                                    mechanic_id=identifier, amount=amount, recipient="bearer", at="turn_end", limit=1, limit_period="turn",
                                    condition_tree=gate, inputs=("borrowed_time_guard_owner", "already_has_borrowed_time", "borrowed_time_guard_grants_this_turn"),
                                    catalog_projection_only=True, blocked_fields=["initial_count_and_stack_assignment"])
    if tag == "WOverCharge":
        source = _identity_sample("w-corp-l4-cleanup-agent-cca-heathcliff", "defense_skills:0",
                                  "a45f306f4546b688cbd777ad2ba32d21454785a20a4be8a6841f2e5a8ae0e822")
        yield _supported_clause("grant_status", "combat_start", source,
                                "[Combat Start] At less than 15 Charge Count, gain the following effects: - Gain Overcharge next turn (max 1 per turn)",
                                mechanic_id=identifier, recipient="bearer", at="next_turn", limit=1, limit_period="turn",
                                condition_tree={"all": [_fact("cca_overcharge_guard_active", True), _fact("bearer_charge_count", 15, "lt"),
                                                        _fact("overcharge_guard_grants_this_turn", 1, "lt")]},
                                inputs=("cca_overcharge_guard_active", "bearer_charge_count", "overcharge_guard_grants_this_turn"))
    if tag == "NiddlePinGather":
        slug = "haute-couture-le-rouge-king-of-needleworks-heathcliff"
        sha = "4f8ccbacc63512f3072fbcb19b3b05a414275a0dafb0881a2ac417bdb0af5800"
        spent_limit = _identity_sample(slug, "skills:2", sha)
        gain = _identity_sample(slug, "passives:1", sha)
        yield _supported_clause("generate", "hp_loss_threshold_crossed", gain,
                                "Every time this unit loses 1.5% HP, gain 1 Tiny and Sharp Nails",
                                amount=1, unit="stack", maximum=30, threshold={"percent": 1.5}, mechanic_id=identifier,
                                recipient="bearer", catalog_projection_only=True, blocked_fields=["hp_loss_accumulation_window"])
        yield _supported_clause("modify_stat", "on_use", spent_limit,
                                "[On Use] Gain Atk Weight +1 for every 15 Tiny and Sharp Nails on self (max 2)",
                                parameter="attack_weight", based_on="stack", arithmetic={"floor_divisor": 15}, maximum_amount=2,
                                mechanic_id=identifier, recipient="bearer", condition_tree=_fact("stack", 15, "ge"), inputs=("stack",))
        for granted in (1, 2):
            gate = {"all": [_fact("attack_weight_granted_by_nails", granted), _fact("stack", granted * 15, "ge"),
                            _fact("nails_spend_already_applied_for_skill", False)]}
            yield _supported_clause("request_spend", "attack_end", spent_limit,
                                    "[Attack End] Consume Tiny and Sharp Nails on self equal to (Atk Weight gained from Tiny and Sharp Nails x 15)",
                                    mechanic_id=identifier, amount=granted * 15, unit="stack", recipient="bearer", condition_tree=gate,
                                    inputs=("attack_weight_granted_by_nails", "stack", "nails_spend_already_applied_for_skill"),
                                    blocked_fields=["behavior_if_stock_drops_before_attack_end"])
    if tag == "ComboWedgeDawn":
        slug = "wedge-office-rep-outis"
        sha = "6d768f054359c41b4feeac3bbc509b314da486bdc62c210a6075a77a9f2baccd"
        source = _identity_sample(slug, "passives:3", sha)
        yield _supported_clause("generate", "ally_on_use", source, "[On Use] Allied Wedge Office Rep Outis gains 1 Dawn's Camaraderie",
                                mechanic_id=identifier, amount=1, unit="stack", maximum=5, recipient="wedge_office_rep_outis",
                                condition_tree={"all": [_fact("source_is_allied_dawn_office_rep_gregor", True),
                                                        _fact("skill_name", "Crack of Dawn"), _fact("joint_combo_active", True)]},
                                inputs=("source_is_allied_dawn_office_rep_gregor", "skill_name", "joint_combo_active"),
                                catalog_projection_only=True)
        own_skill = _identity_sample(slug, "skills:2", sha)
        yield _supported_clause("generate", "on_use", own_skill, "[On Use] Gain 1 Dawn's Camaraderie (once per Skill)",
                                mechanic_id=identifier, amount=1, unit="stack", maximum=5, recipient="bearer", limit=1, limit_period="skill",
                                condition_tree={"all": [_fact("joint_combo_with_dawn_gregor_active", True), _fact("camaraderie_gains_this_skill", 1, "lt")]},
                                inputs=("joint_combo_with_dawn_gregor_active", "camaraderie_gains_this_skill"), catalog_projection_only=True)
        for stage, name in ((4, "… All units, engage for collision."), (5, "The Wedge in the Wake of Dawnbreak")):
            for present in (True, False):
                gate = {"all": [_fact("stack", stage), _fact("dashboard_has_camaraderie_skill", present)]}
                yield _supported_clause("replace_skill", "turn_start", source,
                                        f'At {stage} Dawn\'s Camaraderie , convert the said Skill into "{name}"',
                                        corresponding_skill=name, recipient="bearer", condition_tree=gate,
                                        selector="existing_camaraderie_skill" if present else "priority_leftmost_slot_bottom_row_base_skill",
                                        inputs=("stack", "dashboard_has_camaraderie_skill"), effect_scope="single_skill_never_duplicate")
        component_view = {"url": own_skill["url"], "basis": "named_skill_component_view", "reviewed_on": "2026-12-03"}
        gate = {"all": [_fact("stack", 0, "gt"), _fact("camaraderie_spend_already_applied", False)]}
        for name in ("… All units, engage for collision.", "The Wedge in the Wake of Dawnbreak"):
            yield _supported_clause("request_spend", "attack_end", {**component_view, "component_label": name},
                                    "Consume all Dawn's Camaraderie on self", recipient="bearer", mechanic_id=identifier,
                                    unit="stack", based_on="stack", condition_tree={"all": [*gate["all"], _fact("skill_name", name)]},
                                    inputs=("stack", "skill_name", "camaraderie_spend_already_applied"))
        yield _supported_clause("generate", "attack_end", {**component_view, "component_label": "Assume Wedge Formation"},
                                "Gain 1 Dawn's Camaraderie", recipient="bearer", mechanic_id=identifier, unit="stack", amount=1,
                                condition_tree=_fact("skill_name", "Assume Wedge Formation"), inputs=("skill_name",),
                                maximum=5, catalog_projection_only=True)
        for ally, coin, sha in (
            ("don-quixote", 1, "b40cb919905ae0d0b87c23452ad2fdfad95a3816a4895196f466f3721f55a50a"),
            ("sinclair", 2, "c5d51e64877b58173232f1be38112bfce64cab2f71bb70ec7f5fb1227344a85c"),
        ):
            source = _identity_sample(f"wedge-office-fixer-{ally}", "passives:2", sha)
            gate = {"all": [_fact("source_is_allied_dawn_office_fixer_faust", True), _fact("skill_name", "Dismemberment at High Noon"),
                            _fact("coin_index", coin), _fact("joint_combo_active", True), _fact("passive_activations_this_turn", 1, "lt")]}
            yield _supported_clause("generate", "ally_on_hit", source, "[On Hit] Allied Wedge Office Rep Outis Identity gains 1 Dawn's Camaraderie",
                                    mechanic_id=identifier, amount=1, unit="stack", recipient="wedge_office_rep_outis", maximum=5,
                                    limit=1, limit_period="turn", condition_tree=gate, catalog_projection_only=True,
                                    inputs=("source_is_allied_dawn_office_fixer_faust", "skill_name", "coin_index", "joint_combo_active",
                                            "passive_activations_this_turn"))
    if tag == "UnlockBuff_Base":
        source = _identity_sample("the-index-proxy-effloresced-ego-procuration-don-quixote", "passives:2",
                                  "56b52a8a099863d73344672e7823c0a2cc4be1123a35c92458c1122302905bf7")
        line = "Turn End: At 3/6/9 Grace of the Prescript , gain Unlock - I / Unlock - II / Unlock - III ."
        for stage, threshold, roman in ((1, 3, "I"), (2, 6, "II"), (3, 9, "III")):
            label = f"Unlock - {roman}"
            destination = dictionary.resolve(label)
            yield _supported_clause("transition_stage", "turn_end", source, line, output_stage=stage,
                                    destination_label=label, output_id=destination["mechanic_id"] if destination else None,
                                    recipient="bearer", condition_tree={"all": [_fact("is_effloresced_procuration_don_quixote", True),
                                    _fact("grace_of_prescript_stack", threshold), _fact("current_stage", stage, "lt")]},
                                    inputs=("is_effloresced_procuration_don_quixote", "grace_of_prescript_stack", "current_stage"),
                                    blocked_fields=["other_identities_unlock_transitions", "whether_crossed_threshold_is_enough"])


def _conditioned_stock_bonuses(record):
    tag, lines, source, identifier = record["source_key"], record.get("clauses", ()), record["source"], record["mechanic_id"]
    if tag == "HeishouComboCount" and len(lines) == 3:
        yield _supported_clause("read_counter", "counter_query", source, lines[0], based_on="combos_with_lord_of_hongyuan", unit="activation",
                                maximum=2, mechanic_id=identifier, recipient="bearer", inputs=("combos_with_lord_of_hongyuan",),
                                blocked_fields=["counter_reset_window"])
        yield _project_steps(source, "turn_start", [lines[2]], [
            {"action": "generate", "mechanic_id": mechanic, "unit": "potency", "recipient": "bearer", "based_on": "stack"}
            for mechanic in ("status:AttackUp", "status:DefenseUp")
        ], inputs=("stack",))
    if tag == "HeishouComboCountHonglu" and len(lines) == 8:
        partners = (
            ("heishou-pack-mao-branch-adept-faust", "attack_hit", "modify_damage", None, "percent", -5, "bearer"),
            ("heishou-pack-mao-branch-ryoshu", "attack_hit", "modify_damage", None, "percent", 5, "bearer"),
            ("heishou-pack-mao-branch-outis", "on_hit", "apply", "status:Burst", "count", 1, "target"),
            ("heishou-pack-si-branch-rodion", "on_crit", "apply", "status:Burst", None, 1, "target"),
            ("heishou-pack-si-branch-gregor", "rupture_damage_dealt", "generate", "status:Breath", "count", 1, "bearer"),
        )
        for index, (partner, event, action, mechanic, unit, amount, recipient) in enumerate(partners, 3):
            gates = [_fact("activated_heishou_combo_partners", partner, "contains")]
            inputs = ["activated_heishou_combo_partners"]
            cap = (None, None, 1, 3, 1)[index - 3]
            if cap:
                activation_fact = f"{partner}_bonus_activations_this_turn"
                gates.append(_fact(activation_fact, cap, "lt"))
                inputs.append(activation_fact)
            required = {3: ("source_is_skill_damage", True, "eq"), 4: ("speed_difference", 0, "gt"),
                        5: ("unopposed_attack", True, "eq")}.get(index)
            if required:
                gates.append(_fact(*required))
                inputs.append(required[0])
            yield _supported_clause(action, event, source, lines[index], mechanic_id=mechanic, unit=unit, amount=amount,
                                    recipient=recipient, condition_tree={"all": gates}, inputs=inputs, covered_clauses=lines[1:3],
                                    delivery_scope={3: "incoming", 4: "outgoing"}.get(index), limit=cap,
                                    limit_period="turn" if cap else None, catalog_projection_only=True,
                                    blocked_fields=["damage_modifier_layer"] if action == "modify_damage" else
                                                   ["rupture_application_axis"] if unit is None else [])
    if tag == "SwordPlayOfTheHomeland" and len(lines) == 2:
        for index, threshold, slots in ((0, 5, [1, 2]), (1, 7, [3])):
            gates = [_fact("base_skill_slot", slots, "in"), _fact("poise_threshold_value", threshold, "ge"), _fact("coin_count", 0, "gt")]
            fields = ("base_skill_slot", "poise_threshold_value", "coin_count")
            if index == 0:
                yield _supported_clause("modify_stat", "on_use", source, lines[index], recipient="bearer", parameter="coin_power",
                                        amount=3, divisor_fact="coin_count", minimum_amount=1, amount_basis="unrounded_formula",
                                        condition_tree={"all": gates}, inputs=fields, blocked_fields=["poise_threshold_axis", "coin_power_rounding"])
            bonuses = ((30, True),) if index == 0 else ((30, False), (50, True))
            for amount, critical_only in bonuses:
                gate = [*gates, _fact("critical_hit", True)] if critical_only else gates
                yield _supported_clause("modify_damage", "attack_hit", source, lines[index], recipient="bearer", amount=amount,
                                        unit="percent", divisor_fact="coin_count", amount_basis="unrounded_formula", delivery_scope="outgoing",
                                        condition_tree={"all": gate}, inputs=(*fields, *(("critical_hit",) if critical_only else ())),
                                        blocked_fields=["poise_threshold_axis", "damage_modifier_layer_and_rounding"])
    if tag in {"GazePersonality", "ContemptPersonality"} and lines:
        gaze, contempt = "status:GazePersonality", "status:ContemptPersonality"
        if tag == "GazePersonality" and len(lines) == 10 and "convert it to Contempt of the Gaze" in lines[3]:
            yield _supported_clause("modify_damage", "attack_hit", source, lines[1], based_on="value",
                                    arithmetic={"multiplier": 7}, recipient="bearer", unit="percent", delivery_scope="outgoing",
                                    inputs=("value",), blocked_fields=["damage_modifier_layer"])
            yield _supported_clause("expire", "turn_end", source, lines[2], condition_tree=_fact("value", 7, "lt"),
                                    recipient="bearer", inputs=("value",))
            yield _supported_clause("convert_status", "turn_end", source, lines[3], condition_tree=_fact("value", 7), output_id=contempt,
                                    mechanic_id=gaze, recipient="bearer", inputs=("value",), at="next_turn", covered_clauses=lines[4:],
                                    blocked_fields=["converted_status_stock"])
        if tag == "ContemptPersonality" and len(lines) == 5:
            for index, mechanic in ((0, "status:Protection"), (1, "status:AttackDmgDown")):
                expected = "Gain 7 Protection" if index == 0 else "Gain 7 Damage Down"
                if lines[index] == expected:
                    yield _supported_clause("grant_status", "status_active", source, lines[index], amount=7,
                                            mechanic_id=mechanic, recipient="bearer",
                                            blocked_fields=["granted_status_axis_and_refresh"])
            yield _supported_clause("modify_stat", "aggro_check", source, lines[2], amount=20, parameter="aggro", recipient="own_slot",
                                    selector="one_of_bearer_slots", blocked_fields=["slot_choice_and_timing"])
            yield _supported_clause("prevent_status_gain", "status_application", source, lines[3], mechanic_id=gaze,
                                    recipient="bearer", condition_tree={"all": [_fact("applied_status_id", gaze),
                                    _fact("application_recipient_id", "bearer_id", "same_as")]},
                                    inputs=("applied_status_id", "application_recipient_id", "bearer_id"))


def _unmodeled_simple_rules(record):
    tag, lines, source, identifier = record["source_key"], record.get("clauses", ()), record["source"], record["mechanic_id"]
    if tag == "IndexPrescriptTargetMarkToEnemy" and lines == ["Apply Mark of the Prescript to a Base Attack Skill on this unit's Dashboard"]:
        yield _supported_clause("mark_dashboard_skill", "prescript_mark_check", source, lines[0], mechanic_id=identifier,
                                recipient="bearer_base_attack_skill", selector="one_base_attack_skill_on_dashboard",
                                blocked_fields=["eligible_dashboard_skill_choice_and_event"])
    if tag == "SatisfyingEsteemNeeds" and len(lines) == 2:
        for line, fact in zip(lines, ("skill_marked_by_prescript", "target_is_prescript_target"), strict=True):
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=7.5, unit="percent", recipient="bearer",
                                    condition_tree=_fact(fact, True), inputs=(fact,), delivery_scope="outgoing",
                                    blocked_fields=["damage_modifier_layer_and_bonus_overlap"])
    if tag == "VillainMark" and len(lines) == 2:
        yield _supported_clause("eligible_first_marked_target", "status_application", source, lines[1], recipient="target",
                                condition_tree=_fact("first_target_to_receive_this_effect_this_turn", True),
                                inputs=("first_target_to_receive_this_effect_this_turn",))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[0], amount=10, unit="percent", recipient="bearer",
                                condition_tree=_fact("attacker_is_don_quixote", True), inputs=("attacker_is_don_quixote",),
                                delivery_scope="incoming", blocked_fields=["damage_modifier_layer"])
    if tag == "TakeHpHealReduce" and len(lines) == 1:
        yield _supported_clause("reduce_healing_by_effect_value", "healing_check", source, lines[0], recipient="bearer",
                                based_on="value", maximum=5, amount_basis="modifier_operand",
                                condition_tree=_fact("healing_source_kind", ["passive", "skill_effect", "coin_effect"], "in"),
                                inputs=("value", "healing_source_kind"), blocked_fields=["healing_reduction_formula_and_rounding"])
    if tag == "SojiRyoshuEchoPast" and len(lines) == 2 and "to 5 and 9, respectively" in lines[1]:
        yield _supported_clause("set_stage_stock_limits", "source_changes_entanglement_bounds", source, lines[1],
                                mechanic_id=identifier, recipient="bearer", unit="stack", stage_limits={"minimum": 5, "maximum": 9},
                                condition_tree=_fact("eligible_skill_or_passive_effect_resolved", True),
                                inputs=("eligible_skill_or_passive_effect_resolved",),
                                blocked_fields=["binding_to_specific_skill_or_passive_effects"])
    for key, fact, amount in (("SojiRyoshuEchoFuture", "attack_is_base_skill_by_house_of_spiders_ryoshu", 5),
                              ("TeachersPreyRodion", "attack_is_base_skill_by_thumb_nursefather_rodion", 15)):
        if tag == key:
            yield _supported_clause("modify_damage", "attack_hit", source, lines[-1], amount=amount, unit="percent",
                                    recipient="bearer", delivery_scope="incoming", condition_tree=_fact(fact, True), inputs=(fact,),
                                    blocked_fields=["damage_modifier_layer"])
    if tag == "ChickenFightlust" and len(lines) == 3:
        yield _supported_clause("modify_damage", "attack_hit", source, lines[1], based_on="stack", arithmetic={"multiplier": 0.75},
                                unit="percent", recipient="bearer", delivery_scope="outgoing", inputs=("stack",),
                                blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("generate", "next_turn_bonus_check", source, lines[2], mechanic_id="status:Agility", unit="count",
                                based_on="stack", arithmetic={"exact_group_size": 10}, recipient="bearer", at="next_turn",
                                inputs=("stack",), catalog_projection_only=True, blocked_fields=["partial_group_rounding", "activation_check_timing"])
    if tag == "AccumulatedPastSinner" and len(lines) == 2:
        yield _project_steps(source, "turn_start", [lines[1]], [
            {"action": "generate", "mechanic_id": mechanic, "unit": unit, "recipient": "bearer",
             "based_on": "stack", "arithmetic": {"exact_group_size": 3}}
            for mechanic, unit in (("status:ParryingResultUp", "value"), ("status:AttackUp", "potency"))
        ], inputs=("stack",), blocked_fields=["partial_group_rounding"])


def _combat_state_transitions(record):
    tag, lines, source, identifier = record["source_key"], record.get("clauses", ()), record["source"], record["mechanic_id"]
    if tag == "WanderingFootsteps" and len(lines) == 6:
        non_sp = _fact("uses_non_sp_panic_path", True)
        yield _supported_clause("set_combat_state", "status_active", source, lines[0], recipient="bearer", parameter="panic_type",
                                new_state="Ruin", condition_tree={"not": non_sp}, inputs=("uses_non_sp_panic_path",), covered_clauses=[lines[5]])
        yield _supported_clause("modify_heads_probability", "coin_flip", source, lines[2], amount=-10, unit="percent",
                                recipient="bearer", condition_tree=non_sp, inputs=("uses_non_sp_panic_path",),
                                blocked_fields=["chance_modifier_composition"])
        for panic, potency, count, power in (("low_morale", 3, None, -1), ("panic", 5, 3, -2)):
            gate = {"all": [{"not": non_sp}, _fact("panic_state", panic)]}
            yield _supported_clause("modify_stat", "clash_start", source, lines[1], recipient="bearer", amount=power,
                                    parameter="clash_power", condition_tree=gate, inputs=("uses_non_sp_panic_path", "panic_state"))
            axes = [(potency, None), (count, "count")] if count is not None else [(potency, None)]
            yield _project_steps(source, "turn_end", [lines[1]], [
                {"action": "generate", "mechanic_id": "status:Sinking", "recipient": "bearer", "unit": axis, "amount": amount}
                for amount, axis in axes
            ], condition_tree=gate, inputs=("uses_non_sp_panic_path", "panic_state"), blocked_fields=["unqualified_sinking_axis"])
        yield _supported_clause("decrease", "turn_end", source, lines[3], amount=1, mechanic_id=identifier, recipient="bearer",
                                blocked_fields=["decay_axis"])
        yield _supported_clause("replace_stock", "same_status_reapplied", source, lines[4], based_on="incoming_effect_value",
                                mechanic_id=identifier, recipient="bearer", inputs=("incoming_effect_value",), blocked_fields=["replacement_axis"])
    if tag == "WildHunt" and len(lines) == 4:
        first_turn = _fact("first_wild_hunt_gain_was_this_turn", True)
        yield _supported_clause("enforce_hp_floor", "hp_damage_resolution", source, lines[0], amount=1, unit="hp", recipient="bearer",
                                condition_tree=first_turn, inputs=("first_wild_hunt_gain_was_this_turn",))
        yield _project_steps(source, "turn_end", [lines[0]], [
            {"action": "revive", "unit": "percent_hp", "amount": 50, "recipient": "bearer"},
            {"action": "set_value", "parameter": "sp", "unit": "sp", "amount": 0, "recipient": "bearer"},
        ], condition_tree=first_turn, inputs=("first_wild_hunt_gain_was_this_turn",), blocked_fields=["revival_hp_basis_and_rounding"])
        yield _supported_clause("generate", "bearer_defeated", source, lines[1], amount=1, unit="value", resource_id="combat:sin_resource",
                                lowest_stock_fact="team_sin_stock", selector="least_owned_sin", recipient="team_sin_stock",
                                inputs=("team_sin_stock",), catalog_projection_only=True)
        yield _supported_clause("apply", "bearer_defeated", source, lines[2], amount=3, mechanic_id="status:Sinking", recipient="last_attacker",
                                condition_tree=_fact("defeated_by_attack", True), inputs=("defeated_by_attack",),
                                catalog_projection_only=True, blocked_fields=["sinking_application_axis"])
        yield _supported_clause("defeat_bearer", "turn_end_after_revive", source, lines[3], recipient="bearer",
                                condition_tree=_fact("revived_by_wild_hunt_this_turn", True), inputs=("revived_by_wild_hunt_this_turn",),
                                blocked_fields=["priority_of_revive_and_death_at_turn_end"])
    if tag == "YesdragonNodie" and len(lines) == 3:
        yield _project_steps(source, "lethal_hp_damage_check", [lines[0]], [
            {"action": "enforce_hp_floor", "unit": "hp", "amount": 1, "recipient": "bearer"},
            {"action": "recover_from_stagger", "recipient": "bearer", "condition_tree": _fact("stagger_due_to_damage", True)},
        ], condition_tree=_fact("hp_would_reach_zero", True), inputs=("hp_would_reach_zero", "stagger_due_to_damage"))
        yield _supported_clause("defeat_bearer", "turn_end", source, lines[1], recipient="bearer",
                                condition_tree=_fact("denial_triggered_this_turn", True), inputs=("denial_triggered_this_turn",))
        for event in ("bearer_defeated", "retreat", "turn_end"):
            yield _supported_clause("expire", event, source, lines[2], recipient="bearer")
    if tag == "RunSinclair" and len(lines) == 4:
        yield _supported_clause("enforce_hp_floor", "hp_damage_resolution", source, lines[0], amount=10, unit="hp", recipient="bearer",
                                duration="rest_of_turn", condition_tree=_fact("damage_reaches_escape_hp_threshold", True),
                                inputs=("damage_reaches_escape_hp_threshold",))
        gate = _fact("escape_safeguard_triggered_this_turn", True)
        retreat = _fact("retreat_allowed_by_encounter", True)
        yield _project_steps(source, "turn_end", [lines[1]], [
            {"action": "recover_from_stagger", "recipient": "bearer", "condition_tree": _fact("forced_stagger", False)},
            {"action": "retreat", "recipient": "bearer"},
        ], condition_tree={"all": [gate, retreat]}, inputs=("escape_safeguard_triggered_this_turn", "retreat_allowed_by_encounter", "forced_stagger"),
                             blocked_fields=["forced_stagger_effect_on_retreat", "recovery_vs_retreat_resolution"])
        yield _supported_clause("expire", "turn_end", source, lines[1], recipient="bearer",
                                condition_tree={"all": [gate, {"not": retreat}]}, inputs=("escape_safeguard_triggered_this_turn", "retreat_allowed_by_encounter"))
        yield _project_steps(source, "return_after_retreat", [lines[3]], [
            {"action": "set_value", "parameter": "hp", "unit": "hp", "based_on": "hp_at_retreat", "recipient": "bearer"},
            {"action": "set_value", "parameter": "sp", "unit": "sp", "based_on": "sp_at_retreat", "minimum_amount": 0, "recipient": "bearer"},
        ], inputs=("hp_at_retreat", "sp_at_retreat"), blocked_fields=["retained_effects_while_returning"])
        yield _project_steps(source, "chain_battle_retreat", [lines[2]], [
            {"action": "give_slots_to_substitute", "recipient": "substitute"},
            {"action": "move_to_end_of_backup_order", "recipient": "bearer"},
        ], condition_tree=_fact("substitute_available_next_turn", True), inputs=("substitute_available_next_turn",),
                             blocked_fields=["return_queue_timing"])
        yield _supported_clause("exit_encounter", "chain_battle_retreat", source, lines[2], recipient="bearer",
                                condition_tree=_fact("substitute_available_next_turn", False), inputs=("substitute_available_next_turn",))
    if tag == "ChargeForceField" and len(lines) == 4 and "x 3" in lines[0]:
        amount = "charge_barrier_units"
        for employee, multiplier in ((False, 3), (True, 5)):
            faction = _fact("bearer_is_w_corp_employee", employee)
            yield _supported_clause("generate", "barrier_granted", source, lines[0], based_on=amount, arithmetic={"multiplier": multiplier},
                                    mechanic_id="combat:shield", granted_by=identifier, unit="hp", recipient="bearer", condition_tree=faction,
                                    inputs=(amount, "bearer_is_w_corp_employee"), covered_clauses=[lines[2]], catalog_projection_only=True)
            threshold = {"all": [faction, _fact("barrier_units", 0, "gt"),
                                 _fact("shield_from_this_barrier_lost_since_last_debit", multiplier, "ge")]}
            yield _supported_clause("decrease", "barrier_shield_loss_resolved", source, lines[1], amount=1, mechanic_id=identifier,
                                    recipient="bearer", condition_tree=threshold, inputs=("bearer_is_w_corp_employee",
                                    "barrier_units", "shield_from_this_barrier_lost_since_last_debit"),
                                    blocked_fields=["simultaneous_multi_unit_loss_and_barrier_counter_axis"])
        yield _supported_clause("generate", "turn_end", source, lines[3], based_on=amount, mechanic_id="status:Charge", unit="count",
                                recipient="bearer", inputs=(amount,), catalog_projection_only=True)
        yield _project_steps(source, "charge_barrier_expiry_next_turn", [lines[3]], [
            {"action": "expire", "mechanic_id": identifier, "recipient": "bearer"},
            {"action": "expire_granted_shield", "mechanic_id": "combat:shield", "granted_by": identifier, "recipient": "bearer"},
        ], blocked_fields=["expiry_phase_within_next_turn"])


def _variable_stock_interactions(record, dictionary):
    tag, lines, source, identifier = record["source_key"], record.get("clauses", ()), record["source"], record["mechanic_id"]
    if tag == "VengeanceBookSinclair" and len(lines) == 6:
        yield _supported_clause("modify_damage", "attack_hit", source, lines[1], based_on="stack", maximum_amount=30,
                                recipient="bearer", unit="percent", delivery_scope="outgoing", inputs=("stack",),
                                blocked_fields=["damage_modifier_layer"])
        blunt = dictionary.resolve("Blunt DMG Up")
        if blunt:
            for index, amount, gate in ((3, 1, {"all": [_fact("stack", 10, "ge"), _fact("stack", 30, "lt")]}), (5, 2, _fact("stack", 30))):
                yield _supported_clause("generate", "next_turn_bonus_check", source, lines[index], mechanic_id=blunt["mechanic_id"],
                                        amount=amount, unit=blunt["units"][0] if len(blunt["units"]) == 1 else None, recipient="bearer",
                                        at="next_turn", covered_clauses=[lines[2]], condition_tree=gate, inputs=("stack",),
                                        blocked_fields=["blunt_buff_overlap_at_30", "activation_check_timing"], catalog_projection_only=True)
        yield _project_steps(source, "next_turn_bonus_check", [lines[2], lines[4]], [
            {"action": "modify_stat", "parameter": "max_speed", "amount": 1, "recipient": "bearer", "at": "next_turn"},
            {"action": "generate", "mechanic_id": "status:ResultEnhancement", "amount": 1, "recipient": "bearer", "at": "next_turn"},
        ], condition_tree=_fact("stack", 20, "ge"), inputs=("stack",), blocked_fields=["power_up_axis_and_activation_check_timing"])
    if tag == "IronMaidenPersonality" and len(lines) == 3:
        yield _supported_clause("modify_stat", "aggro_check", source, lines[0], amount=4, parameter="aggro",
                                selector="leftmost_slot", recipient="own_slot", blocked_fields=["aggro_application_timing"])
        yield _project_steps(source, "turn_start", [lines[1]], [
            {"action": "generate", "mechanic_id": "status:Protection", "amount": 1, "recipient": "bearer"},
            {"action": "generate", "mechanic_id": "status:DefenseUp", "amount": 5, "unit": "potency", "recipient": "bearer"},
            {"action": "generate", "mechanic_id": "combat:shield", "unit": "hp", "based_on": "current_hp",
             "amount_basis": "unrounded_formula", "arithmetic": {"divisor": 20}, "recipient": "bearer"},
        ], inputs=("current_hp",), blocked_fields=["protection_axis_and_shield_rounding"])
        cap = {"all": [_fact("last_coin_of_attacker_hit", True), _fact("retaliations_from_this_skill", 1, "lt"),
                       _fact("retaliations_this_turn", 3, "lt")]}
        yield _project_steps(source, "hit_received", [lines[2]], [
            {"action": "status_damage", "based_on": "attacker_coin_damage", "arithmetic": {"divisor": 5}, "parameter": "pierce",
             "unit": "hp", "recipient": "attacker", "amount_basis": "unrounded_formula",
             "remaining_cap": {"maximum": 60, "used_fact": "retaliation_damage_this_turn"}},
            {"action": "apply", "mechanic_id": "status:Laceration", "amount": 2, "unit": "count", "recipient": "attacker"},
        ], condition_tree=cap, inputs=("last_coin_of_attacker_hit", "retaliations_from_this_skill", "retaliations_this_turn",
                            "attacker_coin_damage", "retaliation_damage_this_turn"), blocked_fields=["damage_cap_resolution_stage_and_rounding"])
    if tag == "IntenseColorsRodion" and len(lines) == 5:
        ring = _fact("attacker_factions", "The Ring", "contains")
        fauvism = _fact("attacker_factions", "School of Fauvism", "contains")
        for index, amount, gate in ((1, 2.5, {"not": fauvism}), (2, 5, fauvism)):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[index], recipient="bearer", delivery_scope="incoming",
                                    based_on="stack", unit="percent", arithmetic={"multiplier": amount},
                                    condition_tree={"all": [ring, gate]}, inputs=("attacker_factions", "stack"),
                                    blocked_fields=["damage_modifier_layer"])
        yield _supported_clause("choose_status_application", "combat_start", source, lines[3], based_on="stack", unit="activation",
                                recipient="bearer", random=True, inputs=("stack",), choice_options=[
                                    {"mechanic_id": mechanic, "unit": axis, "amount": 1}
                                    for mechanic in ("status:Laceration", "status:Sinking") for axis in (None, "count")
                                ], blocked_fields=["unqualified_status_axes"])
        yield _project_steps(source, "combat_end", [lines[4]], [
            {"action": "expire", "mechanic_id": identifier, "recipient": "bearer"},
            *({"action": "set_value", "unit": "stack", "arithmetic": {"floor_divisor": 2}, "recipient": "bearer",
               "mechanic_id": mechanic, "based_on": axis} for mechanic, axis in (
                   ("status:BearClawWoundAlly", "bearer_mauled_rouge_stack"), ("status:EagleClawWoundAlly", "bearer_mauled_bleu_stack"),
               )),
        ], inputs=("bearer_mauled_rouge_stack", "bearer_mauled_bleu_stack"), blocked_fields=["decay_and_expiry_order"])
    if tag and tag.startswith("MiddleFatherSword") and tag.endswith("Outis"):
        for line in lines:
            if line == "Turn Start: Inflict 3 Burn on all units on the field":
                yield _supported_clause("apply", "turn_start", source, line, amount=3, mechanic_id="status:Combustion",
                                        recipient="all_field_units", recipient_selection={"scope": "field", "bearer": "include"},
                                        inputs=("recipient_pool",), blocked_fields=["burn_application_axis"], catalog_projection_only=True)
            elif line.startswith("Replace this unit's Base Skills with Lævateinn-exclusive Skills"):
                yield _supported_clause("replace_skill_set", "base_skill_selection", source, line, recipient="bearer",
                                        selector="match_each_rank", destination_label="Lævateinn-exclusive Skills",
                                        blocked_fields=["rank_to_skill_id_mapping"])
            elif match := re.fullmatch(r"Turn End: Gain ([12]) Haste next turn", line, re.I):
                yield _supported_clause("generate", "turn_end", source, line, amount=int(match[1]), unit="count", mechanic_id="status:Agility",
                                        at="next_turn", recipient="bearer", catalog_projection_only=True)
            elif match := re.fullmatch(r"Blunt Base Skills deal \+2% damage for every 4 (\(Burn \+ Bleed\)|Bleed) on target \(max 10%\)", line):
                operand = "burn_plus_bleed_operand" if match[1].startswith("(") else "bleed_operand"
                yield _supported_clause("modify_damage", "attack_hit", source, line, based_on=operand, unit="percent",
                                        arithmetic={"exact_group_size": 4, "group_amount": 2}, maximum_amount=10,
                                        recipient="bearer", delivery_scope="outgoing",
                                        condition_tree={"all": [_fact("is_base_skill", True), _fact("physical_type", "blunt")]},
                                        inputs=(operand, "is_base_skill", "physical_type"),
                                        blocked_fields=["status_operand_axes_and_partial_groups", "damage_modifier_layer"])
            elif match := re.fullmatch(r"On final Coin Hit using Base Skills, if target has 20\+ (\(Burn \+ Bleed\)|Bleed), "
                                       r"deal \(10% of the Coin's final damage\) (Blunt|Pierce|Slash) damage \(rounded down\)", line):
                operand = "burn_plus_bleed_operand" if match[1].startswith("(") else "bleed_operand"
                gate = {"all": [_fact("is_base_skill", True), _fact("final_coin_hit", True), _fact(operand, 20, "ge")]}
                yield _supported_clause("status_damage", "on_hit", source, line, based_on="coin_final_damage", unit="hp",
                                        arithmetic={"floor_divisor": 10}, parameter=match[2].lower(), recipient="target",
                                        condition_tree=gate, inputs=(operand, "coin_final_damage", "is_base_skill", "final_coin_hit"),
                                        blocked_fields=["status_operand_axes", "additional_damage_resolution_stage"])
    if tag == "DriftingDimensionYisang" and len(lines) == 2:
        yield _supported_clause("generate_shield_based_on_hp", "before_getting_hit", source, lines[1], based_on="stack",
                                unit="percent_hp", mechanic_id="combat:shield", recipient="bearer", limit=3, limit_period="turn",
                                condition_tree=_fact("shield_activations_this_turn", 3, "lt"),
                                inputs=("stack", "shield_activations_this_turn"), blocked_fields=["shield_hp_basis_and_rounding"])
    if tag == "ThreeMirrorpartYiSang" and len(lines) == 4:
        yield _supported_clause("expire", "turn_end", source, lines[1], recipient="bearer")
        yield _supported_clause("scale_status_damage", "burn_damage_resolution", source, lines[2], based_on="burn_damage_before_modifier",
                                arithmetic={"multiplier": 6, "floor_divisor": 5}, unit="hp", recipient="bearer",
                                condition_tree=_fact("damage_source_status_id", "status:Combustion"),
                                inputs=("burn_damage_before_modifier", "damage_source_status_id"))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[3], amount=10, unit="percent",
                                recipient="bearer", delivery_scope="incoming", condition_tree={"all": [
                                    _fact("attacker_is_yi_sang", True), _fact("is_base_attack_skill", True), _fact("sin_affinity", ["wrath", "gloom"], "in"),
                                ]}, inputs=("attacker_is_yi_sang", "is_base_attack_skill", "sin_affinity"), blocked_fields=["damage_modifier_layer"])


def _shared_resource_status_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    blood = "status:BloodDinner"
    if tag == "FestivalFeverRodion" and len(lines) == 4:
        actions = "skill_mechanic_actions"
        provides = _mechanic_action(actions, [blood], ["gain", "consume"], ["value"])
        for index, rate, gate, inputs in (
            (2, 1.5, {"all": [{"not": provides}, _fact("target_has_bleed", True)]}, (actions, "target_has_bleed")),
            (3, 3, provides, (actions,)),
        ):
            yield _supported_clause("modify_damage", "attack_hit", source, lines[index], based_on="stack",
                                    arithmetic={"multiplier": rate}, unit="percent", recipient="bearer",
                                    delivery_scope="outgoing", condition_tree=gate, inputs=("stack", *inputs),
                                    blocked_fields=["damage_modifier_layer"])
    if tag != "RoseWedge" or len(lines) != 8:
        return
    key = record["mechanic_id"]
    trigger = _fact("rose_wedge_triggered_by_bleed_from_hit", True)
    activation_gate = {"all": [trigger, _fact("rose_wedge_activations_this_turn", 5, "lt")]}
    yield _project_steps(source, "status_gain_resolved", lines[3:5], [
        {"action": "generate", "mechanic_id": "status:Laceration", "unit": "potency", "amount": 2, "recipient": "bearer"},
        {"action": "apply", "mechanic_id": "status:Laceration", "unit": "potency", "amount": 1, "recipient": "attacker"},
        {"action": "generate", "mechanic_id": "status:Laceration", "unit": "count", "amount": 1, "recipient": "bearer",
         "condition_tree": _fact("potency", 10)},
    ], condition_tree=activation_gate, inputs=("potency", "rose_wedge_triggered_by_bleed_from_hit", "rose_wedge_activations_this_turn"),
                         limit=5, limit_period="turn")
    yield _supported_clause("generate", "bleed_damage_received", source, lines[2], based_on="bleed_damage_crossed_tens",
                            mechanic_id=key, unit="potency", recipient="bearer", inputs=("bleed_damage_crossed_tens",),
                            blocked_fields=["bleed_damage_accumulation_window"])
    yield _project_steps(source, "combat_end", [lines[6]], [
        {"action": "expire", "mechanic_id": key, "recipient": "bearer"},
        {"action": "status_damage", "unit": "hp", "recipient": "bearer", "affinity": "lust",
         "based_on": "potency", "arithmetic": {"multiplier": 10}},
    ], condition_tree={"any": [_fact("potency", 10), _fact("count", 1)]}, inputs=("potency", "count"),
                         blocked_fields=["combat_end_expiry_and_damage_order"])
    pool_change = _shared_stock_change(dictionary.records[blood], "gain", "rose_wedge_termination",
                                      "rose_wedge_instance_id", required=True)
    for event in ("bearer_defeated", "expiry"):
        yield _supported_clause("credit_terminal_status", event, source, lines[7], mechanic_id=blood, unit="value",
                                recipient="shared_battlefield", based_on="potency", arithmetic={"multiplier": 10},
                                stock_change=pool_change, credit_scope="once_per_status_instance",
                                operations=[{"action": "status_damage", "unit": "hp", "recipient": "bearer_allies",
                                             "affinity": "lust", "based_on": "potency", "arithmetic": {"multiplier": 2},
                                             "minimum_amount": 1, "recipient_selection": {"scope": "ally", "bearer": "exclude"}}],
                                inputs=("potency", "rose_wedge_instance_id", "shared_stocks", "bearer_id", "recipient_pool"),
                                blocked_fields=["focused_encounter_ally_scope"])


def _skill_resource_bonus_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag not in {"MagicalGirlResponse", "BlackWingHole", "DespairKnightEGOSword", "AlcoholKimPersonal"}:
        return
    actions = "skill_mechanic_actions"
    charge, poise = "status:Charge", "status:Breath"
    charge_action = _mechanic_action(actions, [charge], ["gain", "consume"])
    if tag == "MagicalGirlResponse":
        gate = {"all": [_fact("is_attack_skill", True), _mechanic_action(actions, [charge], ["gain", "consume"], ["count"])]}
        line = next(line for line in lines if "Attack Skills that gain or consume" in line)
        yield _supported_clause("modify_stat", "skill_roll", source, line, parameter="final_power", amount=1,
                                recipient="bearer", condition_tree=gate, inputs=(actions, "is_attack_skill"))
        yield _supported_clause("modify_damage", "attack_hit", source, line, amount=10, unit="percent",
                                recipient="bearer", delivery_scope="outgoing", condition_tree=gate,
                                inputs=(actions, "is_attack_skill"), blocked_fields=["damage_modifier_layer"])
    elif tag == "AlcoholKimPersonal":
        gate = {"all": [_fact("is_base_skill", True), *[_mechanic_action(actions, [poise], ["gain"], [axis])
                                                      for axis in ("potency", "count")]]}
        yield _supported_clause("modify_stat", "skill_roll", source, lines[4], parameter="clash_power", amount=1,
                                recipient="bearer", condition_tree=gate, inputs=(actions, "is_base_skill"))
    else:
        gate = charge_action
        if tag == "BlackWingHole":
            gate = {"any": [gate, _mechanic_action(actions, [poise], ["gain", "consume"])]}
        axis, scale, maximum, index = ("stack", 1, 12, 3) if tag == "BlackWingHole" else ("charge_potency", 2, 10, 1)
        yield _supported_clause("modify_damage", "attack_hit", source, lines[index], based_on=axis,
                                arithmetic={"multiplier": scale}, maximum_amount=maximum, unit="percent", recipient="bearer",
                                delivery_scope="outgoing", condition_tree=gate, inputs=(actions, axis),
                                blocked_fields=["damage_modifier_layer", "unique_charge_qualification"])


def _residual_synergy_rules(record, dictionary):
    tag, source, lines = record["source_key"], record["source"], record.get("clauses", ())
    if tag == "SinkingWhite":
        heal, damage = lines[3:5]
        yield _supported_clause("heal", "hit_received", source, heal, based_on="potency", unit="sp", recipient="attacker",
                                arithmetic={"floor_divisor": 4}, minimum_amount=1, inputs=("potency",))
        for has_sp in (True, False):
            gates = [_fact("has_sp", has_sp)]
            if has_sp:
                gates.append(_fact("current_sp", 0, "lt"))
            yield _supported_clause("status_damage", "hit_received", source, damage, recipient="bearer", affinity="gloom",
                                    unit="hp", based_on="count", maximum_amount=30,
                                    arithmetic={"multiplier_formula": {"based_on": "sinking_potency", "multiplier": 1},
                                                "floor_divisor": 5}, **({} if has_sp else {"post_cap_divisor": 2}),
                                    condition_tree={"all": gates}, inputs=("count", "sinking_potency", *[gate["fact"] for gate in gates]),
                                    blocked_fields=["butterfly_sp_check_relative_to_sinking", "non_sp_damage_final_rounding"])
    if tag == "EntangledCurseTalisman":
        yield _project_steps(source, "skill_damage_received", [lines[2]], [
            {"action": "generate", "mechanic_id": "status:Burst", "unit": "count", "amount": 1, "recipient": "bearer"},
            {"action": "status_damage", "based_on": "rupture_potency", "unit": "hp", "affinity": "gluttony", "recipient": "bearer", "after": 0},
        ], condition_tree={"all": [_fact("stack", 10, "ge"), _fact("resolved_skill_damage", 30, "ge"),
                                    _fact("talisman_damage_activations_this_turn", 0)]},
                             limit=1, limit_period="turn",
                             inputs=("stack", "resolved_skill_damage", "talisman_damage_activations_this_turn", "rupture_potency"))
    if tag == "VibrationSpring":
        tremor, key = "status:Vibration", record["mechanic_id"]
        gate = {"all": [_fact("applied_status_id", tremor), _fact("status_application_origin", ["skill", "coin"], "in"),
                        _fact("application_owner_id", "bearer_id", "same_as")]}
        spent = {**_resource_change("spring_tremor_spent", key, "count", "consume", origin="vibration_spring"),
                 "execution_fact": "status_application_id", "maximum_amount": 1}
        yield _supported_clause("request_spend", "before_status_application", source, lines[1], mechanic_id=key, unit="count",
                                recipient="bearer", amount=1, condition_tree=gate,
                                inputs=("applied_status_id", "status_application_origin", "application_owner_id", "bearer_id"),
                                supporting_source={"url": "https://limbusdeck.com/ko/status-dictionary", "section": "Tremor - Clockwinding"})
        for axis in ("potency", "count"):
            yield _supported_clause("amplify_application", "status_application", source, lines[1], mechanic_id=tremor, unit=axis,
                                    amount=1, recipient="application_recipient",
                                    condition_tree={"all": [gate, _fact("applied_status_axis", axis), _resolved_gate(spent)]},
                                    inputs=("applied_status_id", "status_application_origin", "application_owner_id", "bearer_id",
                                            "applied_status_axis", "status_application_id", "spring_tremor_spent"))
    if tag == "ShieldManagerCryingToad":
        yield _supported_clause("apply_random_status_split", "shield_broken", source, lines[3], mechanic_id="status:Sinking",
                                amount=4, unit="potency_count_total", recipient="attacker", random=True,
                                output_axes=["potency", "count"], status_split_fact="observed_sinking_split",
                                condition_tree={"all": [_fact("blubberbubble_affected_shield", True), _fact("broken_by_damage", True)]},
                                inputs=("blubberbubble_affected_shield", "broken_by_damage", "observed_sinking_split"),
                                blocked_fields=["sinking_split_outcomes_and_probabilities"])
    if tag in {"DawnGregor", "DawnGregorDying"}:
        gates = [_fact("staggered", True), _fact("forced_stagger", False), _fact("dawn_recoveries_this_encounter", 0)]
        yield _project_steps(source, "turn_end", lines[1:3], [
            {"action": "recover_stagger", "recipient": "bearer"},
            {"action": "replace_skill", "selector": "lowest_rank_base_skill", "skill_slot": 3,
             "recipient": "bearer", "after": 0, "condition_tree": _fact("uptie", 3, "ge")},
        ], condition_tree={"all": gates}, inputs=("staggered", "forced_stagger", "dawn_recoveries_this_encounter", "uptie", "eligible_base_skill_slots"),
                             limit=1, limit_period="encounter", blocked_fields=["lowest_rank_skill_slot_tie"])
    if tag in {"Retreat", "Retreat_FullStop", "RetreatForCommon"}:
        yield _project_steps(source, "turn_end", [lines[0]], [
            {"action": "recover_stagger", "recipient": "bearer", "condition_tree": _fact("staggered", True)},
            {"action": "retreat", "recipient": "bearer", "counts_as_death": False},
        ], condition_tree=_fact("forced_stagger", False), inputs=("staggered", "forced_stagger"),
                             blocked_fields=["forced_stagger_effect_on_retreat"])
    if tag in {"BulletPropellantAlly", "BulletPropellantSpecialAlly"}:
        slug = "the-thumb-east-capo-iiii-meursault"
        pinned = _identity_sample(slug, "passives:0", "f7ebfd94ff16593ed2360a4884de68e5cf7050c75c90f30e16a67c4a153debf9")
        line = ("Activates the same way as Tigermark Round does" if tag == "BulletPropellantSpecialAlly"
                else "When flipping a Coin that consumes Tigermark Round or Savage Tigermark Round")
        gates = [_fact("bearer_identity_slug", slug), _fact("coin_spend_resource_id", record["mechanic_id"]),
                 _fact("rounds_before_coin", 0)]
        yield _supported_clause("suppress_burn_on_hit", "coin_flip", source, line, mechanic_id="status:Combustion",
                                resource_id=record["mechanic_id"], output_axes=["potency", "count"], recipient="target",
                                condition_tree={"all": gates}, inputs=tuple(gate["fact"] for gate in gates),
                                supporting_source=pinned, blocked_fields=["tigermark_inheritance_outside_named_passive"])
    if tag == "Bullet_LogicAtelier" and len(lines) == 3:
        yield _supported_clause("identify_resource", "resource_lookup", source, lines[1], mechanic_id=record["mechanic_id"],
                                recipient="bearer", covered_clauses=[lines[0]], resource_id=record["mechanic_id"])
    if tag in {"ThePowerOfLoveAndHate", "BlackTearsAlly"}:
        yield from _form_resource_projections(record)
    if tag == "BulletLament":
        slug = "lobotomy-ego-solemn-lament-yi-sang"
        pinned = _identity_sample(slug, "passives:0", "9e9266a25d78f6f7899b84a6ece140f398849fa1c4cd323bf38b9baeaa4781c4")
        gates = [_fact("bearer_identity_slug", slug), _fact("the_living_after_spend", 0), _fact("the_departed_after_spend", 0),
                 _fact("coins_remaining_in_skill", 0, "gt")]
        spent = {**_resource_change("lament_ammo_spent", record["mechanic_id"], "round", "consume"),
                 "execution_fact": "skill_execution_id"}
        yield _project_steps(source, "mid_skill_exhaustion", [lines[-1]], [
            {"action": "cancel_subsequent_coins", "recipient": "bearer"},
            {"action": "reload", "recipient": "bearer", "mechanic_id": "status:ReloadLament", "after": 0},
        ], condition_tree={"all": [*gates, _resolved_gate(spent)]},
                             inputs=(*[gate["fact"] for gate in gates], "lament_ammo_spent", "skill_execution_id", "bearer_id"),
                             supporting_source=pinned, blocked_fields=["partial_payment_and_empty_stock_before_skill"])
    if tag in {"MeursaultSporeBulletLong", "MeursaultSporeBulletShort"}:
        slug = "lobotomy-ego-hornet-alteration-meursault"
        pinned = _identity_sample(slug, "passives:0", "d159fae261a4155ac7d28bae46eab16cbd380a8bd440c5fc7989137b293a3f19")
        shortage = next(line for line in lines if line.startswith("Some attacks cancel"))
        gates = [_fact("bearer_identity_slug", slug), _fact("coin_spend_resource_id", record["mechanic_id"]),
                 _fact("pool_exhaustion_confirmed", True), _fact("coins_remaining_in_skill", 0, "gt")]
        yield _project_steps(pinned, "mid_skill_exhaustion", [shortage], [
            {"action": "cancel_subsequent_coins", "recipient": "bearer"},
            {"action": "reload", "recipient": "bearer", "mechanic_id": "status:MeursaultSporeBulletReloading", "after": 0},
        ], condition_tree={"all": gates}, inputs=tuple(gate["fact"] for gate in gates),
                             supporting_source=source, blocked_fields=["spore_pools_exhaustion_rule_relative_to_conversion"])
    if tag == "LCA_Bullet":
        slug = "lca-udjat-vanguard-team-3-leader-outis"
        pinned = _identity_sample(slug, "skills:2", "dc2827cd046bf94cba26ca74d7e89dac5f231f29a51194d64ca7d4ac669b075c")
        scope = _fact("resolved_source_component_key", pinned["source_component_key"])
        spend = {**_resource_change("lca_rounds_spent", record["mechanic_id"], "round", "consume"),
                 "execution_fact": "skill_execution_id", "coin_fact": "coin_index", "maximum_amount": 2}
        yield _supported_clause("modify_damage", "attack_hit", pinned, "Deal +(LCA Fracture Round spent x 30)% damage",
                                recipient="bearer", unit="percent", delivery_scope="outgoing", based_on_resolved_change=spend,
                                arithmetic={"multiplier": 30},
                                condition_tree={"all": [scope, _fact("coin_index", [1, 3], "in"), _resolved_gate(spend)]},
                                inputs=("resolved_source_component_key", "coin_index", "skill_execution_id", "bearer_id", "lca_rounds_spent"),
                                component_only_gap=True, blocked_fields=["damage_modifier_layer"])
    if tag == "SojiRyoshuEntangle":
        slug = "blade-of-the-house-of-spiders-ryoshu"
        pinned = _identity_sample(slug, "passives:0", "b72d4653fd749e02efa3eee9f4a67607f9121db43e933650da35b4a130865b4b")
        yield _supported_clause("generate", "ally_defeated", source, lines[1], amount=1, unit="stack",
                                mechanic_id=record["mechanic_id"], recipient="bearer",
                                condition_tree=_fact("defeated_ally_is_house_of_spiders_nursefather", True),
                                inputs=("defeated_ally_is_house_of_spiders_nursefather",), maximum=4)
        roster = (
            ("the-house-of-spiders-the-index-nursefather-yi-sang", "on_use", "convert_coins",
             {"selector": "final_coin", "mechanic_id": "status:SuperCoin"}, {"is_base_attack_skill": True}),
            ("the-house-of-spiders-the-index-nursefather-yi-sang", "attack_hit", "modify_damage",
             {"amount": 10, "unit": "percent", "delivery_scope": "outgoing"}, {"is_base_attack_skill": True, "coin_is_unbreakable": True}),
            ("the-index-proxy-effloresced-ego-procuration-don-quixote", "on_use", "generate",
             {"mechanic_id": "status:Breath", "amount": 2, "unit": "potency"}, {"is_base_attack_skill": True}),
            ("the-index-proxy-effloresced-ego-procuration-don-quixote", "on_crit", "apply",
             {"mechanic_id": "status:Sinking", "amount": 1, "unit": "potency", "recipient": "target"}, {"is_base_attack_skill": True}),
            ("the-house-of-spiders-the-middle-apprentice-ishmael", "stat_check", "modify_stat",
             {"parameter": "defense_level", "amount": 2}, {}),
            ("the-house-of-spiders-the-middle-apprentice-ishmael", "status_application", "amplify_status_application",
             {"mechanic_id": "status:Combustion", "amount": 1, "unit": "potency", "recipient": "application_recipient"},
             {"from_bearer_base_skill": True, "applied_status_id": "status:Combustion", "applied_status_axis": "potency"}),
            ("the-house-of-spiders-the-ring-nursefather-hong-lu", "ally_defeated", "generate",
             {"mechanic_id": "status:MelodyBodyArt", "amount": 1}, {}),
            ("the-house-of-spiders-the-ring-apprentice-faust", "turn_start", "generate",
             {"mechanic_id": "combat:shield", "unit": "hp", "based_on": "max_hp", "arithmetic": {"divisor": 10}}, {}),
            ("the-house-of-spiders-the-pinky-apprentice-sinclair", "turn_start", "generate",
             {"mechanic_id": "status:Breath", "amount": 1, "unit": "count"}, {}),
            ("the-house-of-spiders-the-pinky-apprentice-sinclair", "turn_start", "generate",
             {"mechanic_id": "status:CriticalDamageUp", "amount": 1, "unit": "stack"}, {}),
        )
        for partner, event, action, fields, requirements in roster:
            defeated = (_fact("defeated_ally_identity_slug", partner) if event == "ally_defeated"
                        else _fact("defeated_allied_identity_slugs", partner, "contains"))
            gates = [_fact("bearer_identity_slug", slug), _fact("saikai_active", True), defeated,
                     *[_fact(fact, value) for fact, value in requirements.items()]]
            operation = {"recipient": "bearer", **fields}
            inputs = [gate["fact"] for gate in gates]
            if operation.get("based_on"):
                inputs.append(operation["based_on"])
            yield _rule(action, event, source=pinned, source_text=lines[2], executable=project_status_rule,
                        period="encounter", **operation, condition_tree={"all": gates}, inputs=inputs,
                        blocked_fields=["attribution_to_string_severance_vs_saikai"],
                        component_only_gap=True, supporting_source=source)


def _form_resource_projections(record):
    key, lines = record["mechanic_id"], record["clauses"]
    love = record["source_key"] == "ThePowerOfLoveAndHate"
    slug, digest, form, unit = (
        ("lobotomy-ego-in-the-name-of-love-and-hate-don-quixote", "03e9de75db53dd5a207c1bfd934e6cf663e55b323139018757f596d3b397b4ca",
         "Regressive Transformation - Reversed", "count") if love else
        ("lobotomy-ego-the-sword-sharpened-with-tears-rodion", "baa11e8670695c2f5a378033cdbd56d9a3d20b51be3bcb65ffc4d5cc0660847a",
         "Despair", "stack")
    )
    if love:
        yield _supported_clause("decrease", "turn_end", record["source"], lines[2], amount=1, unit=unit,
                                mechanic_id=key, recipient="bearer",
                                blocked_fields=["skill_specific_love_hate_partial_payment_and_s3_spend_quantity"])
    else:
        yield _supported_clause("identify_resource", "resource_lookup", record["source"], lines[1], unit=unit,
                                mechanic_id=key, recipient="bearer", blocked_fields=["fixed_deep_tears_potency_value"])
    for alternative in (False, True):
        for slot in ((0, 1, 2) if love else (1, 2)):
            component = f"{'alternative_skills' if alternative else 'skills'}:{slot}"
            source = _identity_sample(slug, component, digest)
            gate = [_fact("resolved_source_component_key", source["source_component_key"])]
            if alternative:
                gate.append(_fact("active_skill_form", form))
            spend = {**_resource_change("resolved_form_skill_spend", key, unit, "consume",
                                       source_component_key=source["source_component_key"]),
                     "execution_fact": "skill_execution_id"}
            amount = (5 + slot if slot != 2 else None) if love else (5 if slot == 1 else None)
            if love:
                parameter = ("clash_power" if slot == 2 else "base_power") if alternative else "coin_power"
                power = parameter.replace("_", " ").title()
                line = (f"[On Use] Consume {amount} Love-Hate Count on self to gain {power} +1" if amount else
                        f"[On Use] Consume Love-Hate Count to gain {power} ({power} +1 for every 5 Count consumed, max 4)")
                spend["maximum_amount"] = amount or 20
                bonus = {"parameter": parameter, "amount": 1} if amount else {
                    "parameter": parameter, "based_on_resolved_change": spend, "arithmetic": {"floor_divisor": 5}, "maximum_amount": 4,
                }
                bonuses = [("modify_stat", bonus, line)]
            else:
                rate = (20 if alternative else 15) if amount else (3 if alternative else 1.5)
                line = (f"[On Use] At 15+ Deep Tears, consume 5 Deep Tears to deal +{rate}% damage" if amount else
                        "[On Use] At 10+ Deep Tears, consume up to 20 Deep Tears")
                spend["maximum_amount"] = amount or 20
                bonuses = [("modify_damage", {"unit": "percent", "delivery_scope": "outgoing", **(
                    {"amount": rate} if amount else {"based_on_resolved_change": spend, "arithmetic": {"multiplier": rate}})},
                    line if amount else f"- Deal +(Stack consumed x {rate})% damage")]
                if not amount:
                    bonuses.append(("modify_stat", {"parameter": "base_power", "based_on_resolved_change": spend,
                                                    "arithmetic": {"floor_divisor": 5}}, "- Base Power +1 for every 5 Stack consumed"))
            requests = gate if love else [*gate, _fact("stock_before_skill", 15 if amount else 10, "ge")]
            yield _supported_clause("request_spend", "on_use", source, line, mechanic_id=key, unit=unit,
                                    amount=amount, maximum=20 if not love and amount is None else None, recipient="bearer",
                                    condition_tree={"all": requests}, inputs=tuple(item["fact"] for item in requests))
            for action, fields, effect_text in bonuses:
                yield _supported_clause(action, "resource_consumption_resolved", source, effect_text, recipient="bearer",
                                        condition_tree={"all": [*gate, _resolved_gate(spend, minimum=amount or 1)]},
                                        inputs=(*[item["fact"] for item in gate], "resolved_form_skill_spend", "skill_execution_id", "bearer_id"),
                                        **fields, component_only_gap=True,
                                        blocked_fields=["damage_modifier_layer"] if action == "modify_damage" else [])
            if not love and slot == 2:
                yield _supported_clause("generate", "attack_end", source, "[Attack End] If target is defeated, regain half of Deep Tears consumed by this Skill",
                                        recipient="bearer", mechanic_id=key, unit=unit, based_on_resolved_change=spend,
                                        arithmetic={"exact_group_size": 2},
                                        condition_tree={"all": [*gate, _fact("skill_target_defeated", True), _resolved_gate(spend)]},
                                        inputs=(*[item["fact"] for item in gate], "resolved_form_skill_spend",
                                                "skill_execution_id", "bearer_id", "skill_target_defeated"),
                                        component_only_gap=True, blocked_fields=["odd_deep_tears_refund_rounding"])


def _acceptance_quantitative_rules(record, dictionary):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    korean = {"url": "https://limbusdeck.com/ko/status-dictionary", "basis": "source_language_crosscheck"}
    if tag == "RetaliationBookSpiderOutis":
        members = ("the-house-of-spiders-the-middle-nursefather-outis", "the-house-of-spiders-the-middle-apprentice-ishmael")
        uses_skill = _fact("hit_from_skill", True)
        once = _fact("grudge_grants_in_skill_to_this_identity", 0)
        cap = _fact("grudge_grants_to_this_identity_this_turn", 2, "lt")
        for index, (member, mechanic) in enumerate(zip(members, ("status:ResentmentSpiderOutis", "status:ResentmentIshmael"), strict=True), 1):
            gates = [uses_skill, _fact("hit_target_identity_slug", member), once, cap]
            yield _supported_clause("generate", "on_hit", source, lines[index], amount=1, unit="stack", recipient="target",
                                    mechanic_id=mechanic, condition_tree={"all": gates}, inputs=tuple(fact["fact"] for fact in gates),
                                    limit=2, limit_period="turn_per_identity", supporting_source=korean)
        gates = [uses_skill, _fact("attacker_identity_slug", members, "in"), _fact("hit_bearer", True),
                 _fact("book_heals_this_skill", 0), _fact("book_heals_this_turn", 2, "lt")]
        yield _supported_clause("heal", "on_hit", source, lines[0], amount=5, unit="sp", recipient="attacker",
                                condition_tree={"all": gates}, inputs=tuple(fact["fact"] for fact in gates),
                                limit=2, limit_period="turn", blocked_fields=["book_sp_heal_limit_shared_or_per_identity"])
    if tag == "SojiRyoshuShin":
        yield _project_damage_modifier(source, lines[2], "outgoing", amount=10,
                                       gates=(_fact("is_base_attack_skill", True), _fact("critical_hit", True)))
        yield _supported_clause("modify_damage", "attack_hit", source, lines[3], amount=-20, unit="percent", recipient="bearer",
                                condition_tree={"any": [_fact("is_unopposed_attack", True), _fact("coin_is_unbreakable", True)]},
                                inputs=("is_unopposed_attack", "coin_is_unbreakable"), delivery_scope="incoming",
                                supporting_source=korean, blocked_fields=["damage_modifier_layer"])
    if tag == "BlackCloud":
        skill = _fact("is_base_attack_skill", True)
        yield _supported_clause("convert_coins", "on_use", source, lines[1], mechanic_id="status:SuperCoin", selector="all_coins",
                                condition_tree=skill, recipient="bearer", inputs=("is_base_attack_skill",), duration="turn")
        protection = [skill, _fact("affected_skill_in_progress", True), _fact("stagger_cause", "damage")]
        yield _supported_clause("prevent_stagger", "stagger_check", source, lines[1], recipient="bearer",
                                condition_tree={"all": protection}, inputs=tuple(item["fact"] for item in protection))
        for axis in ("potency", "count"):
            gates = [skill, _fact("application_from_coin", True), _fact("application_target_is_enemy", True),
                     _fact("applied_status_id", "status:Laceration"), _fact("applied_status_axis", axis)]
            yield _supported_clause("amplify_status_application", "status_application", source, lines[1],
                                    mechanic_id="status:Laceration", amount=1, unit=axis, recipient="application_recipient",
                                    condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates),
                                    supporting_source=korean, blocked_fields=["black_cloud_unique_bleed_applicability"])
    if tag in {"BurstVulnerableZilu", "BoldBrushstrokesRodion", "ConcussionYisang"}:
        if tag == "BurstVulnerableZilu":
            yield _supported_clause("modify_damage", "status_damage_received", source, lines[2], amount=10, unit="percent",
                                    recipient="bearer", delivery_scope="incoming", condition_tree=_fact("damage_is_from_deathrite", True),
                                    inputs=("damage_is_from_deathrite",), blocked_fields=["deathrite_phase_and_variant_attribution"])
        elif tag == "BoldBrushstrokesRodion":
            yield _supported_clause("modify_damage", "status_damage_received", source, lines[1], unit="percent",
                                    based_on="stack", arithmetic={"multiplier": 10}, maximum_amount=20,
                                    recipient="bearer", delivery_scope="incoming",
                                    condition_tree={"all": [_fact("damage_source_status_id", ["status:Laceration", "status:Sinking"], "in"),
                                                            _fact("resolved_damage_unit", ["hp", "sp"], "in")]},
                                    inputs=("stack", "damage_source_status_id", "resolved_damage_unit"),
                                    blocked_fields=["status_damage_rounding_layer_and_unique_variants"])
        else:
            line = next(line for line in lines if line.startswith("Multiply the amount"))
            for event, action, operand, unit in (
                ("tremor_burst", "raise_stagger_threshold", "base_stagger_raise", None),
                ("rupture_damage_received", "status_damage", "base_rupture_damage", "hp"),
            ):
                yield _supported_clause(action, event, source, line, based_on=operand, unit=unit,
                                        arithmetic={"multiplier": 6, "floor_divisor": 5}, recipient="bearer",
                                        inputs=(operand,), blocked_fields=["concussion_damage_layer"])
    if tag in {"DelusionGregBigBird", "CrushMarks", "BlueSand"}:
        panic, stats = {"DelusionGregBigBird": ("dazzle", {"defense_level": -2}),
                        "CrushMarks": ("shattermark", {"clash_power": -1}), "BlueSand": ("blue_sand", {"speed_bounds": -1})}[tag]
        can_change = [_fact("has_sp", True), _fact("panic_type_changeable", True)]
        not_changeable = {"any": [_fact("has_sp", False), _fact("eligible_non_sp_proxy", True)]}
        sp_line = next(line for line in lines if line.startswith("SP Units:"))
        non_sp_line = next(line for line in lines if line.startswith("Non-SP Units:"))
        yield _supported_clause("set_panic_type", "panic_type_check", source, sp_line, new_state=panic,
                                recipient="bearer", condition_tree={"all": can_change},
                                inputs=("has_sp", "panic_type_changeable"))
        for stat, delta in stats.items():
            yield _supported_clause("modify_stat", "skill_roll" if stat == "clash_power" else "stat_check", source, non_sp_line,
                                    parameter=stat, amount=delta, recipient="bearer", condition_tree=not_changeable,
                                    inputs=("has_sp", "eligible_non_sp_proxy"))
        if tag == "DelusionGregBigBird":
            yield _supported_clause("modify_damage", "attack_hit", source, lines[0], unit="percent",
                                    recipient="bearer", delivery_scope="incoming", based_on="dazzle_applicable_burn_sinking_total",
                                    arithmetic={"multiplier": .5}, maximum_amount=10, condition_tree=_fact("is_base_attack_skill", True),
                                    inputs=("dazzle_applicable_burn_sinking_total", "is_base_attack_skill"),
                                    blocked_fields=["dazzle_status_sum_axes", "damage_modifier_layer"])
        else:
            for amount, state, label in ((1, "low_morale", "Low Morale"), (2, "panic", "Panic")):
                line = next(line for line in lines if line.startswith(label + ":"))
                gates = [_fact("panic_type", panic), _fact("morale_state", state)]
                for parameter, delta in (("clash_power", -amount), *((stats.items() if tag == "BlueSand" else
                    [("defense_level", -2 if state == "low_morale" else -3)]))):
                    yield _supported_clause("modify_stat", "skill_roll" if parameter == "clash_power" else "stat_check",
                                            source, line, parameter=parameter, amount=delta, recipient="bearer",
                                            condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates))
    if tag == "StigmaWorkshopHandStep1":
        yield _supported_clause("generate", "on_hit", source, lines[3], mechanic_id=key, unit="stack", recipient="bearer",
                                based_on="target_burn_potency", arithmetic={"offset": 3, "exact_group_size": 3},
                                maximum_amount=3, remaining_cap={"maximum": 20, "used_fact": "stigma_gained_this_turn"},
                                condition_tree=_fact("is_base_attack_skill", True),
                                inputs=("target_burn_potency", "stigma_gained_this_turn", "is_base_attack_skill"),
                                covered_clauses=[lines[1]], supporting_source=korean, blocked_fields=["stigma_burn_division_rounding"])
    if tag == "MatchesPersonality":
        yield _supported_clause("modify_stat", "skill_roll", source, lines[1], amount=2, parameter="final_power", recipient="bearer",
                                condition_tree=_fact("is_first_base_attack_this_turn", True), inputs=("is_first_base_attack_this_turn",))
        gates = [_fact("is_first_base_attack_this_turn", True), _fact("matched_skill_hits_already_counted", 5, "lt")]
        yield _supported_clause("request_hp_cost", "on_hit", source, lines[2], based_on="max_hp", unit="hp", recipient="bearer",
                                arithmetic={"divisor": 50}, prevents_stagger=True, parameter="minimum_hp_after_loss",
                                minimum_remaining_hp=1, limit=5, limit_period="affected_skill",
                                condition_tree={"all": gates}, inputs=("max_hp", *[item["fact"] for item in gates]),
                                supporting_source=korean, blocked_fields=["matches_hp_rounding_on_each_hit"])
    yield from _remaining_acceptance_amounts(record)


def _remaining_acceptance_amounts(record):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    # Only explicit numeric bounds from these pinned descriptions, with their parent scopes retained.
    stat_groups = {
        "FourDimensionYisang": [("1+: Offense Level +1", "offense_level", 1, 1), ("2+: Defense Level +2", "defense_level", 2, 2)],
        "DuelSousTemoinsEast": [("Offense Level +(Stack)", "offense_level", None, None)],
        "BladelineagePride": [("Gain Offense Level for every Stack", "offense_level", None, None)],
        "NiddlePinnedAlly": [("Skill Final Power -1", "final_power", -1, None)],
        "LookingFutureRodion": [("At 5 Stacks, Base Skill Coin Power +1", "coin_power", 1, 5)],
        "RougeIshmaelEclose": [("Max HP increased by 25%", "max_hp_percent", 25, None)],
        "RougeIshmaelCocoon": [("Fix this unit's Speed to 1", "fixed_speed", 1, None)],
    }
    for line, parameter, amount, threshold in stat_groups.get(tag, ()):
        if line not in lines:
            continue
        gates = []
        if threshold:
            gates.append(_fact("stack", threshold, "eq" if tag == "LookingFutureRodion" else "ge"))
        if tag == "LookingFutureRodion":
            gates.append(_fact("is_base_skill", True))
        if tag == "BladelineagePride":
            # The description leaves the per-Stack coefficient implicit.
            continue
        fields = {"amount": amount} if amount is not None else {"based_on": "stack"}
        yield _supported_clause("modify_stat", "skill_roll" if parameter.endswith("power") else "stat_check",
                                source, line, parameter=parameter, recipient="bearer", **fields,
                                inputs=tuple([item["fact"] for item in gates] + ([] if amount is not None else ["stack"])),
                                **({"condition_tree": {"all": gates}} if gates else {}),
                                covered_clauses=[lines[1]] if tag == "FourDimensionYisang" else [],
                                blocked_fields=["max_hp_change_and_current_hp_order"] if tag == "RougeIshmaelEclose" else [])
    if tag in {"WindBladeIshmael", "EvolvingManual", "MagicalGirlAppear", "FellBulletPersonality", "Firstlight", "AlcoholKimPersonal"}:
        damage = {
            "WindBladeIshmael": [("Slash Base Attack Skills deal", "stack", 1, 0, 10,
                                  {"is_base_attack_skill": True, "skill_physical_type": "slash"})],
            "EvolvingManual": [("Base Skills deal", "stack", 5, 10, None, {"is_base_skill": True})],
            "MagicalGirlAppear": [("Base Attack Skills deal", "bearer_love_hate_potency", 3, 0, 15, {"is_base_attack_skill": True})],
            "FellBulletPersonality": [("+3% damage on Critical Hit", "bearer_torn_memory_value", 3, 0, 18, {"critical_hit": True})],
            "Firstlight": [('Skill "Eject" deals', "stack", 5, 0, None, {"skill_name": "Eject"}),
                           ('Skills "Eject - High Noon"', "stack", 10, 0, None, {"skill_name": ("Eject - High Noon", "Dismemberment at High Noon")})],
            "AlcoholKimPersonal": [("Base Skills deal", "bearer_poise_potency", 1.5, 0, 15, {"is_base_skill": True, "critical_hit": True})],
        }[tag]
        for prefix, fact, scale, offset, cap, conditions in damage:
            if not (line := next((line for line in lines if line.startswith(prefix)), None)):
                continue
            gates = [_fact(name, value, "in" if isinstance(value, tuple) else "eq") for name, value in conditions.items()]
            yield _project_damage_modifier(source, line, "outgoing", based_on=fact,
                                           arithmetic={"multiplier": scale, "offset": offset}, inputs=(fact,),
                                           gates=gates, **({"maximum_amount": cap} if cap is not None else {}))
    if tag == "WindBladeIshmael":
        line = next(line for line in lines if line.startswith("Defense Skills lose"))
        yield _supported_clause("modify_stat", "skill_roll", source, line, parameter="clash_power", direction="decrease",
                                based_on="stack", arithmetic={"floor_divisor": 2}, maximum_amount=5, recipient="bearer",
                                condition_tree=_fact("is_defense_skill", True), inputs=("stack", "is_defense_skill"))
    if tag == "RealisationAlly":
        line = next(line for line in lines if line.startswith("Offense Level +1 and Defense Level +1"))
        yield _project_steps(source, "stat_check", [line], [
            {"action": "modify_stat", "parameter": parameter, "recipient": "bearer",
             "based_on": "stack", "arithmetic": {"floor_divisor": 25}}
            for parameter in ("offense_level", "defense_level")
        ], inputs=("stack",))
    if tag in {"NailPersonality", "BirdCage"}:
        axis = "count" if tag == "NailPersonality" else "stack"
        line = next(line for line in lines if "halve" in line.lower())
        yield _supported_clause("set_value", "turn_end", source, line, unit=axis, mechanic_id=key, recipient="bearer",
                                based_on=axis, arithmetic={"floor_divisor": 2}, inputs=(axis,))
    if tag == "TiedWithRopeID":
        line = next(line for line in lines if line.startswith("In a Clash"))
        yield _supported_clause("modify_stat", "skill_roll", source, line, amount=1, parameter="clash_power", recipient="bearer",
                                condition_tree=_fact("enemy_clash_target_has_trussed_hong_lu", True),
                                inputs=("enemy_clash_target_has_trussed_hong_lu",))
    if tag == "UnstableFeeling":
        line = next(line for line in lines if "turns spent in Volatile E.G.O state" in line)
        yield _supported_clause("lose", "turn_end", source, line, based_on="turns_in_volatile_ego_state", unit="sp",
                                arithmetic={"multiplier": 5}, maximum_amount=40, recipient="bearer",
                                inputs=("turns_in_volatile_ego_state",), blocked_fields=["volatile_ego_elapsed_turn_check_phase"])
    if tag == "ThatIsRhythm":
        line = next(line for line in lines if line.startswith("Defense Level -1"))
        yield _supported_clause("modify_stat", "stat_check", source, line, based_on="stack", maximum_amount=5,
                                direction="decrease", parameter="defense_level", recipient="bearer", inputs=("stack",))
    if tag == "HighVoltageExoshell":
        yield _supported_clause("shield_loss_threshold", "shield_loss_check", source, lines[1], based_on="stack",
                                arithmetic={"multiplier": 5}, unit="hp", recipient="bearer", inputs=("stack",),
                                blocked_fields=["shield_loss_accumulation_window_and_excess"])
        yield _supported_clause("decrease", "shield_loss_resolved", source, lines[1], amount=1, unit="stack", mechanic_id=key,
                                recipient="bearer", condition_tree=_fact("exoshell_loss_threshold_reached", True),
                                inputs=("exoshell_loss_threshold_reached",))
    if tag == "KnowledgeTraining":
        line = next(line for line in lines if line.startswith("Reduced by 1 when taking HP damage"))
        gates = [_fact("hit_from_enemy_attack_skill", True), _fact("resolved_hp_damage_taken", 0, "gt")]
        yield _supported_clause("decrease", "skill_hp_damage_resolved", source, line, amount=1, unit="value", mechanic_id=key,
                                recipient="bearer", condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates))
    if tag == "SinkingWhite":
        line = lines[6]
        for axis in ("potency", "count"):
            gates = [_fact("applied_status_id", key), _fact("applied_status_axis", axis),
                     _fact("amplification_source_external_to_butterfly", True)]
            yield _supported_clause("prevent_external_amplification", "status_amplification", source, line,
                                    mechanic_id=key, unit=axis, recipient="application_recipient",
                                    condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates))
            gates.append(_fact("bonus_for_normal_sinking", True))
            yield _supported_clause("apply", "status_amplification", source, line, mechanic_id="status:Sinking", unit=axis,
                                    recipient="application_recipient", based_on="resolved_additional_sinking_amount",
                                    condition_tree={"all": gates}, inputs=(*[item["fact"] for item in gates], "resolved_additional_sinking_amount"),
                                    blocked_fields=["external_butterfly_amplification_attribution_for_other_unique_sinking"])
    if tag == "BirdCage":
        line = next(line for line in lines if line.startswith("If this unit has Burn"))
        yield _supported_clause("set_value", "resistance_check", source, line, recipient="bearer", parameter="wrath_resistance",
                                based_on_sum=({"fact": "current_wrath_resistance"}, {"fact": "stack", "divisor": 10}),
                                maximum_amount=2, condition_tree={"all": [_fact("bearer_has_burn", True),
                                                                          _fact("current_wrath_resistance", 2, "lt")]},
                                inputs=("stack", "current_wrath_resistance", "bearer_has_burn"))
    if tag == "DefensiveStance":
        scope = _fact("defensive_stance_next_turn_effects_active", True)
        yield _supported_clause("set_value", "speed_roll", source, lines[4], based_on="bearer_min_speed", parameter="speed",
                                recipient="bearer", condition_tree=scope,
                                inputs=("bearer_min_speed", "defensive_stance_next_turn_effects_active"))
        yield _supported_clause("allow_redirect", "chaining_phase", source, lines[7], recipient="bearer",
                                condition_tree={"all": [scope, _fact("focused_encounter", True)]},
                                inputs=("defensive_stance_next_turn_effects_active", "focused_encounter"),
                                blocked_fields=["redirect_eligibility_of_special_attacks"])
        yield _supported_clause("extend_duration", "same_status_reapplied", source, lines[1], recipient="bearer",
                                mechanic_id=key, preserves_upcoming_skills=None, blocked_fields=["duration_extension_amount_and_cap"])
    if tag == "HanafudaCombo":
        for index, axis, start, ceiling in ((0, "potency", 0, 5), (1, "count", 3, 3)):
            yield _supported_clause("initial_status_axis", "status_initialization", source, lines[index], recipient="bearer",
                                    mechanic_id=key, unit=axis, amount=start, maximum=ceiling)
    if tag == "ReadyToListenHonglu":
        yield _supported_clause("limit_gain", "status_gain_check", source, lines[3], recipient="bearer", mechanic_id=key,
                                unit="stack", based_on="requested_stack_gain",
                                remaining_cap={"maximum": 1, "used_fact": "ready_to_narrate_gain_this_turn"}, limit=1, limit_period="turn",
                                inputs=("requested_stack_gain", "ready_to_narrate_gain_this_turn"))
    if tag == "TimeToListenHonglu":
        for index, coin_type, threshold, comparator in ((3, "plus", 40, "ge"), (4, "minus", -40, "le")):
            gate = [_fact("recipient_leftmost_coin_type", coin_type), _fact("recipient_listening_sp_activations_this_turn", 0)]
            if coin_type == "plus":
                fields = {"amount": 4}
            else:
                fields = {"based_on": "recipient_current_sp", "arithmetic": {"offset": 40}, "minimum_amount": 0, "maximum_amount": 4}
            yield _supported_clause("heal" if coin_type == "plus" else "lose", "combat_start", source, lines[index],
                                    recipient="eligible_identity", unit="sp", condition_tree={"all": gate},
                                    inputs=("recipient_current_sp", *[fact["fact"] for fact in gate]),
                                    limit=1, limit_period="turn_per_sinner", covered_clauses=[lines[2]], **fields)
            gate = [_fact("recipient_leftmost_coin_type", coin_type), _fact("recipient_sp_at_damage_bonus_check", threshold, comparator),
                    _fact("recipient_listening_damage_activations_this_turn", 0)]
            for noir in (False, True):
                qualified = [*gate, _fact("recipient_is_le_noir", noir)]
                operations = [{"action": "grant_status", "parameter": "sloth_damage_up", "amount": 1,
                               "recipient": "eligible_identity"}]
                if noir:
                    operations.append({"action": "grant_status", "parameter": "base_power_up", "amount": 1,
                                       "recipient": "eligible_identity"})
                yield _project_steps(source, "combat_start", [lines[index + 3], lines[5]], operations,
                                     condition_tree={"all": qualified}, inputs=tuple(fact["fact"] for fact in qualified),
                                     limit=1, limit_period="turn_per_sinner",
                                     blocked_fields=["sp_change_relative_to_damage_bonus_threshold", "granted_status_canonical_ids_and_axes"])
    if tag == "FreishutzOutisEgoBullet_6th":
        for line, polarity, parameter, amount in zip(lines[3:], ("plus", "minus", "plus", "minus"),
                ("base_power", "base_power", "coin_power", "coin_power"), (-16, -22, -8, -12), strict=True):
            gates = [_fact("active_magic_bullet_variant", key), _fact("skill_coin_type", polarity)]
            yield _supported_clause("modify_stat", "skill_roll", source, line, parameter=parameter, amount=amount,
                                    recipient="bearer", condition_tree={"all": gates}, inputs=tuple(fact["fact"] for fact in gates),
                                    blocked_fields=["signed_coin_power_override_interaction"] if parameter == "coin_power" else [])
    if tag == "FreishutzOutisEgoBullet_7th":
        for locus in ("target", "bearer"):
            gates = [_fact("active_magic_bullet_variant", key), _fact(f"{locus}_pierce_resistance", 2, "lt")]
            yield _supported_clause("set_value", "before_attack", source, lines[2], parameter="pierce_resistance", amount=2,
                                    recipient=locus, duration="attack", condition_tree={"all": gates},
                                    inputs=tuple(fact["fact"] for fact in gates), blocked_fields=["resistance_floor_vs_other_override_order"])
    if tag in {"DawnGregor", "DawnGregorDying"}:
        line = next(line for line in lines if "cannot reduce this unit's SP below" in line)
        yield _supported_clause("set_sp_loss_floor", "sp_loss_check", source, line, parameter="minimum_sp", recipient="bearer",
                                amount=45 if tag == "DawnGregorDying" else 25, unit="sp",
                                condition_tree=_fact("sp_loss_source", ("unstable_shell_of_ego", "base_attack_skill", "volatile_passion"), "in"),
                                inputs=("sp_loss_source",))
        if tag == "DawnGregorDying":
            line = next(line for line in lines if line.startswith("Volatile E.G.O::Waxen Pinion State is maintained"))
            gate = [_fact("waxen_pinion_state_active", True), _fact("current_sp", 0, "le")]
            yield _supported_clause("preserve_state", "turn_start", source, line, new_state="waxen_pinion", recipient="bearer",
                                    condition_tree={"all": gate}, inputs=("waxen_pinion_state_active", "current_sp"))
    if tag == "FourDimensionYisang":
        line = next(line for line in lines if line.startswith("If this unit gains this effect past its max cap"))
        yield _supported_clause("generate", "status_gain_resolved", source, line, mechanic_id=key, unit="stack",
                                based_on="actual_surplus_stack", at="next_turn", recipient="bearer",
                                condition_tree=_fact("actual_surplus_stack", 0, "gt"), inputs=("actual_surplus_stack",),
                                blocked_fields=["surplus_reapplication_at_next_turn_cap"])
    if tag == "OathFieldDonQuixote":
        line = next(line for line in lines if line.startswith("Min & Max Speed -1"))
        for bound in ("min_speed", "max_speed"):
            operand = f"enemy_{bound}"
            yield _supported_clause("set_value", "stat_check", source, line, parameter=bound, based_on=operand,
                                    arithmetic={"offset": -1}, minimum_amount=1, recipient="enemy",
                                    condition_tree=_fact("recipient_is_enemy", True), inputs=(operand, "recipient_is_enemy"))
    if tag in {"BuffetSinclair", "TransformSinclair", "DawnFaustDying", "RootSoupKimPersonal"}:
        if tag == "BuffetSinclair":
            line = next(line for line in lines if line.startswith("Cannot be defeated by Bleed"))
            gates = [_fact("damage_source_status_id", "status:Laceration")]
        elif tag == "RootSoupKimPersonal":
            line = next(line for line in lines if "does not drop below 10" in line)
            gates = [_fact("skill_name", "Yield My Flesh"), _fact("affected_skill_in_progress", True),
                     _fact("hp_floor_activated_this_turn", False)]
        else:
            line = next(line for line in lines if "HP down to 0" in line)
            gates = [_fact("incoming_damage_is_lethal", True), _fact("hp_floor_activated_this_encounter", False)]
        lifetime = "turn" if tag in {"TransformSinclair", "DawnFaustDying"} else None
        yield _supported_clause("prevent_hp_below_floor", "hp_loss_check", source, line,
                                amount=10 if tag == "RootSoupKimPersonal" else 1, parameter="minimum_hp",
                                recipient="bearer", unit="hp", duration=lifetime, condition_tree={"all": gates},
                                inputs=tuple(item["fact"] for item in gates),
                                blocked_fields=["unique_bleed_defeat_scope"] if tag == "BuffetSinclair" else [])
        if tag == "DawnFaustDying":
            gates = [*gates, _fact("stagger_cause", "damage")]
            yield _supported_clause("recover_stagger", "hp_loss_check", source, line, recipient="bearer",
                                    condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates))
    if tag == "ShieldManagerCryingToad":
        yield _supported_clause("identify_resource", "resource_lookup", source, lines[0], mechanic_id="combat:shield",
                                recipient="bearer", effect_scope="shield_management")
        yield _supported_clause("prevent_shield_expiry", "turn_end", source, lines[2], mechanic_id="combat:shield",
                                recipient="bearer", condition_tree={"all": [_fact("blubberbubble_active", True),
                                                                             _fact("shield_is_depleted", False)]},
                                inputs=("blubberbubble_active", "shield_is_depleted"))
        yield _supported_clause("shield_stock_capacity", "shield_gain_check", source, lines[4], based_on="max_hp",
                                arithmetic={"multiplier": 3, "divisor": 5}, mechanic_id="combat:shield", unit="hp",
                                recipient="bearer", condition_tree=_fact("blubberbubble_active", True),
                                inputs=("max_hp", "blubberbubble_active"), blocked_fields=["shield_capacity_rounding"])
    if tag == "AlcoholKimPersonal":
        yield _supported_clause("generate", "turn_start", source, lines[2], mechanic_id="status:Breath", unit="potency",
                                based_on="stack", arithmetic={"multiplier": 2}, recipient="bearer",
                                condition_tree=_fact("is_blade_lineage_mentor_meursault", True),
                                inputs=("stack", "is_blade_lineage_mentor_meursault"))
    if tag == "DragonLance":
        gate = [_fact("attempted_status_id", key), _fact("source_is_own_turn_end_stack_gain", False)]
        yield _supported_clause("prevent_status_gain", "status_gain_attempt", source, lines[6], mechanic_id=key, recipient="bearer",
                                condition_tree={"all": gate}, inputs=tuple(item["fact"] for item in gate))
        lethal = [_fact("incoming_damage_is_lethal", True), _fact("lethal_damage_event_at_turn_end", False)]
        skill = "Tears of the Tarnished Blood - The End"
        yield _project_steps(source, "hp_loss_check", [lines[8]], [
            {"action": "prevent_hp_below_floor", "parameter": "minimum_hp", "unit": "hp", "amount": 1, "recipient": "bearer"},
            {"action": "prevent_stagger", "recipient": "bearer"},
            {"action": "prevent_defeat", "recipient": "bearer"},
            {"action": "schedule_skill", "corresponding_skill": skill, "recipient": "bearer", "at": "end_of_current_turn"},
        ], condition_tree={"all": lethal}, inputs=tuple(item["fact"] for item in lethal),
                             blocked_fields=["lethal_turn_end_overlap_and_scheduled_skill_target"])
        yield _supported_clause("expire", "skill_end", source, lines[8], mechanic_id=key, recipient="bearer",
                                condition_tree=_fact("skill_name", skill), inputs=("skill_name",))
        gates = [_fact("damage_lowered_hp_to_one_at_turn_end", True), _fact("lethal_protection_scheduled_skill", False)]
        yield _supported_clause("schedule_skill", "turn_end_hp_loss_resolved", source, lines[9], corresponding_skill=skill,
                                recipient="bearer", at="next_turn", selector="speed_order",
                                condition_tree={"all": gates}, inputs=tuple(item["fact"] for item in gates),
                                blocked_fields=["lethal_turn_end_overlap_and_scheduled_skill_target"])


def _material_glossary_rules(record, dictionary):
    """Only complete clauses receive credit in the completeness profile."""
    source, tag = record["source"], record["source_key"]
    lines = record.get("clauses", ())
    scoped = any(_SOURCE_SECTION.search(line) for line in lines)
    scope_gate = [_fact("source_subsection_applies", True)] if scoped else []
    scope_input = ("source_subsection_applies",) if scoped else ()
    scope_gap = ["source_subsection_scope"] if scoped else []
    yield from _core_lifecycle(tag, lines, source)
    yield from _reviewed_status_sequences(record, dictionary)
    yield from _gated_glossary_rules(record, dictionary)
    yield from _prescript_rules(record)
    yield from _linked_skill_rules(record)
    yield from _ordered_resource_rules(record)
    yield from _conditional_status_interactions(record)
    yield from _recipient_rules(record, dictionary)
    yield from _cross_mechanic_rules(record, dictionary)
    yield from _linked_mark_rules(record)
    yield from _remaining_source_rules(record, dictionary)
    yield from _remaining_lifecycle_rules(record, dictionary)
    yield from _faction_interaction_rules(record)
    yield from _stage_transition_rules(record)
    yield from _stock_reaction_rules(record)
    yield from _shared_damage_pool_rules(record)
    yield from _bounded_status_rules(record, dictionary)
    yield from _existing_application_modifiers(record)
    yield from _resolved_interaction_rules(record)
    yield from _red_eyes_and_penitence_rules(record)
    yield from _reload_rules(record, dictionary)
    yield from _assist_defense_rules(record)
    yield from _synergy_stock_reactions(record)
    yield from _synergy_status_sequences(record)
    yield from _faction_synergy_projections(record, dictionary)
    yield from _resource_cycle_rules(record, dictionary)
    yield from _component_resource_transitions(record, dictionary)
    yield from _conditioned_stock_bonuses(record)
    yield from _unmodeled_simple_rules(record)
    yield from _combat_state_transitions(record)
    yield from _variable_stock_interactions(record, dictionary)
    yield from _compound_status_rules(record)
    yield from _shared_resource_status_rules(record, dictionary)
    yield from _skill_resource_bonus_rules(record, dictionary)
    yield from _residual_synergy_rules(record, dictionary)
    yield from _acceptance_quantitative_rules(record, dictionary)
    if tag in _CORE_DAMAGE_EVENTS and len(lines) == 2 and "take fixed damage by" in lines[0] and "reduce its Count by 1" in lines[1]:
        yield _rule("fixed_damage", _CORE_DAMAGE_EVENTS[tag], source=source, source_text="\n".join(lines),
                    executable=project_status_rule, inputs=("potency",), based_on="potency", unit="hp",
                    recipient="bearer", then={"action": "decrease", "unit": "count", "amount": 1},
                    account_count=True, covered_clauses=lines)
    if tag == "Sinking" and len(lines) == 3 and "take fixed SP damage" in lines[0] and "Non-SP Units take Gloom damage" in lines[1]:
        for has_sp, key, unit, affinity in ((True, "fixed_sp_damage", "sp", None), (False, "gloom_damage", "hp", "gloom")):
            yield _rule(key, "hit_by_attack", source=source, source_text="\n".join(lines),
                        executable=project_status_rule, inputs=("potency", "has_sp"), based_on="potency", unit=unit,
                        recipient="bearer", requires={"has_sp": has_sp}, affinity=affinity,
                        then={"action": "decrease", "unit": "count", "amount": 1},
                        amount_scope="status_request_before_resolution", account_count=True, covered_clauses=lines)
    if tag == "Breath":
        yield _rule("ordinary_poise_critical_probability", "on_hit",
                    source={"url": "https://limbusdeck.com/en/guides/keyword/poise", "section": "How It Works", "basis": "source_guide"},
                    executable=combat_rules.poise_critical_probability, inputs=("potency",),
                    expression="potency / 20", supported_potency=[0, 20], excludes=["critical_chance_overrides"])
    if tag == "DimensionRift" and lines == ["At the end of the turn, gain Rupture Count by this effect’s Stack. Then, remove this effect."]:
        yield _supported_clause("generate", "turn_end", source, lines[0], recipient="bearer", unit="count",
                                mechanic_id="status:Burst", based_on="stack", then="expire", inputs=("stack",))
    if tag == "VibrationExplosion" and lines == ["Raise target's Stagger Threshold by Tremor Potency on target"]:
        yield _supported_clause("raise_stagger_threshold", "tremor_burst", source, lines[0], recipient="target",
                                unit="hp", based_on="potency", mechanic_id="status:Vibration", inputs=("potency",))
    for line in dict.fromkeys(lines):
        if line.endswith(":") or _BLOCK_HEADER.match(line) or line.endswith("..."):
            break
        if lifecycle := _stack_lifecycle_rule(record, line):
            yield lifecycle
        elif match := _SHIELD_GAIN.fullmatch(line):
            event, first_axis, first_amount, second_amount, second_axis, turn = match.groups()
            axis = (first_axis or second_axis).lower()
            yield _supported_clause("generate", _event_label(event), source, line, based_on=axis, unit="hp",
                                    mechanic_id="combat:shield", recipient="bearer", inputs=(axis,),
                                    arithmetic={"multiplier": int(first_amount or second_amount)},
                                    duration="one_turn" if turn else None, catalog_projection_only=True)
        elif match := _GAIN_BY_AXIS.fullmatch(line):
            event, label, unit, axis, duration = match.groups()
            target = dictionary.resolve(label)
            if target and target["kind"] == "status":
                axis = axis.lower()
                if unit is None and len(target["units"]) == 1:
                    unit = target["units"][0]
                yield _supported_clause("generate", _event_label(event), source, line, based_on=axis, inputs=(axis,),
                                        mechanic_id=target["mechanic_id"], recipient="bearer", unit=unit.lower() if unit else None,
                                        at="next_turn" if duration else None, catalog_projection_only=True,
                                        blocked_fields=[] if unit else ["generated_status_axis"])
        elif match := _SKILL_SLOT_POWER.fullmatch(line):
            yield _supported_clause("modify_stat", "skill_roll", source, line, based_on="count", parameter="final_power",
                                    recipient="bearer", duration="one_turn", inputs=("count", "skill"),
                                    skill_filter={"axis": "base_slot", "value": int(match[1])})
        elif match := _SLOT_DELTA.fullmatch(line):
            yield _supported_clause("modify_stat", "skill_roll", source, line, amount=int(match[3]),
                                    parameter=f"{match[2].lower()}_power", recipient="bearer", inputs=("skill",),
                                    skill_filter={"axis": "base_slot", "value": int(match[1])})
        elif match := _COIN_TYPE.fullmatch(line):
            yield _supported_clause("set_damage_type", "coin_damage_type_check", source, line, parameter=match[1].lower(),
                                    recipient="current_coin")
        elif match := _NO_CRACK_ACTION.fullmatch(line):
            verb, amount, label, duration, cap = match.groups()
            target = dictionary.resolve(label)
            if target and target["kind"] == "status":
                unit = target["units"][0] if len(target["units"]) == 1 else None
                gates = [*scope_gate, *([_fact("source_activations_this_turn", int(cap), "lt")] if cap else [])]
                yield _supported_clause("generate" if verb.lower() == "gain" else "apply", "on_hit_without_cracking", source, line,
                                        amount=int(amount), unit=unit, mechanic_id=target["mechanic_id"],
                                        recipient="bearer" if verb.lower() == "gain" else "target", activation_limit=int(cap) if cap else None,
                                        limit=int(cap) if cap else None, limit_period="turn" if cap else None,
                                        at="next_turn" if duration and duration.strip().lower() == "next turn" else None,
                                        duration="until_next_turn" if duration and duration.strip().lower() == "until next turn" else None,
                                        condition_tree={"all": gates} if gates else None,
                                        inputs=(*scope_input, *(("source_activations_this_turn",) if cap else ())),
                                        blocked_fields=[*scope_gap, *([] if unit else ["generated_status_axis"])], catalog_projection_only=True)
        elif match := _FACTION_DAMAGE.fullmatch(line):
            yield _supported_clause("modify_damage", "attack_hit", source, line, delivery_scope="incoming", recipient="bearer",
                                    amount=float(match[1]), percent=float(match[1]), unit="percent", attacker_filter=match[2],
                                    condition_tree={"all": [*scope_gate, _fact("attacker_unit_labels", match[2], "contains")]},
                                    inputs=("attacker_unit_labels", *scope_input), blocked_fields=["modifier_layer", *scope_gap])
        elif len(lines) == 1 and _COUNT_MODIFIER.fullmatch(line):
            original = next((rule for rule in record["rules"] if rule["action"] == "modify"), None)
            if original:
                yield _supported_clause("modify_stat", "stat_check", source, line, recipient="bearer",
                                        based_on=original["based_on"], direction=original["direction"],
                                        parameter=original["parameter"], duration="one_turn", inputs=(original["based_on"],))
        elif _TYPED_POWER.fullmatch(line):
            existing = next((rule for rule in record["rules"] if rule.get("parameter") == "final_power"), None)
            if existing:
                selector = existing.get("skill_filter")
                if existing.get("scope") in {"attack_skills", "defense_skills"}:
                    selector = {"axis": "skill_kind", "value": existing["scope"].removesuffix("_skills")}
                if selector == {"axis": "skill_kind", "value": "all"}:
                    selector = None
                yield _supported_clause("modify_stat", "skill_roll", source, line, recipient="bearer",
                                        based_on="count", direction=existing["direction"], parameter="final_power",
                                        duration="one_turn", skill_filter=selector or {}, inputs=("count", "skill") if selector else ("count",))
        elif match := _OUTGOING.fullmatch(line):
            affinity = match[2].lower()
            if affinity in _TYPES | _SINS:
                yield _rule("modify_outgoing_damage", "attack_hit", source=source, source_text=line, based_on="count",
                            direction="increase" if match[1].lower() == "more" else "decrease", maximum_count=int(match[3]),
                            percent_per_count=None, skill_filter={"axis": "physical_type" if affinity in _TYPES else "sin_affinity", "value": affinity},
                            duration="one_turn", blocked_fields=["percent_per_count", "modifier_layer"])
        elif match := _FLAT_STAT.fullmatch(line):
            stat = match["stat"].lower().replace(" ", "_")
            yield _supported_clause("modify_stat", "skill_roll" if stat.endswith("power") else "stat_check", source, line,
                                    amount=int(match["delta"].replace(" ", "")), parameter=stat, recipient="bearer")
        elif match := _TIMED_SP.fullmatch(line):
            yield _supported_clause("modify_stat", match[1].lower().replace(" ", "_"), source, line,
                                    amount=int(match[3]) * (-1 if match[2].lower() == "lose" else 1),
                                    parameter="sp", unit="sp", recipient="bearer")
        elif match := _ALLY_DAMAGE_GAIN.fullmatch(line):
            target = dictionary.resolve(match[1])
            if target and target["kind"] == "status" and target["units"] == ["stack"]:
                yield _supported_clause("generate", "ally_or_self_hp_damage", source, line, recipient="bearer",
                                        mechanic_id=target["mechanic_id"], unit="stack", based_on="hp_damage_taken",
                                        inputs=("hp_damage_taken",), source_relation="self_or_ally")
        elif match := _SCALED_LEVEL.fullmatch(line):
            axis, coefficient, group = match[4].lower().rstrip("s"), int(match[2]), int(match[3] or 1)
            cap = {"maximum_amount": int(match[5]), "maximum": int(match[5])} if match[5] else {}
            yield _supported_clause("modify_stat", "stat_check", source, line, recipient="bearer",
                                    parameter=match[1].lower().replace(" ", "_"), amount=coefficient, based_on=axis, per=group,
                                    arithmetic={"exact_group_size": group, "group_amount": abs(coefficient)},
                                    direction="decrease" if coefficient < 0 else None, inputs=(axis, *scope_input),
                                    condition_tree={"all": scope_gate} if scoped else None,
                                    blocked_fields=[*scope_gap, *(["group_rounding"] if group > 1 else [])], **cap)
        elif _TREMOR_THRESHOLD.fullmatch(line):
            yield _supported_clause("raise_stagger_threshold", "tremor_burst_from_skill", source, line, recipient="bearer",
                                    unit="hp", based_on="potency", mechanic_id=record["mechanic_id"], inputs=("potency",))
        elif match := _UNIT_INTERACTION.fullmatch(line):
            parent = dictionary.family_ids.get(match[1].title()) if match[1].casefold() == match[2].casefold() else None
            if parent and parent != record["mechanic_id"]:
                yield _rule("share_unit_interaction", None, source=source, source_text=line, mechanic_id=parent,
                            covered_clauses=[line], axes=["potency", "count"], operations=["increase", "decrease"], same_stock=None)
        elif match := _CONVERSION.fullmatch(line):
            target = dictionary.resolve(match[4])
            if target and target["kind"] == "status":
                if tag == "HurtNightStiletto" and target["mechanic_id"] == "status:CriHurtNightStiletto" and "Base Stack: 3" in target["clauses"]:
                    yield _supported_clause("convert_status", "turn_end", source, line, output_id=target["mechanic_id"],
                                            amount=3, unit="stack", recipient="bearer", at="next_turn",
                                            condition_tree=_fact("stack", 2), inputs=("stack",),
                                            conversion_stock={"destination_quantity": 3, "basis": "destination_base_stack"},
                                            supporting_sources=[{**target["source"], "source_text": "Base Stack: 3"}])
                    continue
                yield _rule("convert_status", match[1].lower().replace(" ", "_"), source=source, source_text=line,
                            recipient="bearer", output_id=target["mechanic_id"], applies="next_turn",
                            minimum=int(match[2]) if "+" in line.split(",", 1)[0] else None,
                            exact=int(match[2]) if "+" not in line.split(",", 1)[0] else None,
                            based_on=match[3].lower().rstrip("s"), blocked_fields=["output_units_and_quantity"])
        elif match := _SCALED_DAMAGE.fullmatch(line):
            skill_type = (match[1] or match[3] or match[4] or "").lower()
            if skill_type in _TYPES | _SINS | {"base", ""}:
                axis, coefficient, group = match[6].lower().rstrip("s"), float(match[2]), int(match[5] or 1)
                fact = "is_base_skill" if skill_type == "base" else "physical_type" if skill_type in _TYPES else "sin_affinity"
                gates = [*scope_gate, *([_fact(fact, True if skill_type == "base" else skill_type)] if skill_type else [])]
                cap = {"maximum_amount": float(match[7]), "maximum_percent": float(match[7])} if match[7] else {}
                yield _supported_clause("modify_damage", "attack_hit", source, line, recipient="bearer", unit="percent",
                                        delivery_scope="incoming" if line.lower().startswith("take ") else "outgoing",
                                        percent_per_group=coefficient, based_on=axis, per=group, skill_type=skill_type or None,
                                        arithmetic={"exact_group_size": group, "group_amount": abs(coefficient)},
                                        direction="decrease" if coefficient < 0 else None,
                                        condition_tree={"all": gates} if gates else None,
                                        inputs=(axis, *scope_input, *((fact,) if skill_type else ())),
                                        blocked_fields=["modifier_layer", *scope_gap, *(["group_rounding"] if match[5] else [])], **cap)
        elif match := _PER_TURN_STACK.fullmatch(line):
            yield _rule("per_turn_stack_limit", None, source=source, source_text=line,
                        operation="lose" if match[1].lower() == "lose" else "gain", unit="stack",
                        maximum=int(match[2]), period="turn", blocked_fields=["reset_phase_within_turn_boundary"])
        elif _CANNOT_STACK.fullmatch(line):
            yield _rule("prevent_stack_gain", "stack_gain_attempt", source=source, source_text=line,
                        unit="stack", condition="already_active", recipient="bearer")
        elif match := _EXPIRE_LIFECYCLE.fullmatch(line):
            for event in match.groups():
                if event:
                    yield _supported_clause("expire", event.lower(), source, line, recipient="bearer")
        elif match := _FIXED_DAMAGE_MOD.fullmatch(line):
            skill_type = match[3].lower()
            if skill_type in _TYPES | _SINS:
                yield _rule("modify_damage", "attack_hit", source=source, source_text=line,
                            direction="incoming" if match[1].lower() == "take" else "outgoing", percent=float(match[2]),
                            skill_filter={"axis": "physical_type" if skill_type in _TYPES else "sin_affinity", "value": skill_type},
                            blocked_fields=["modifier_layer"])
        elif _SCOPED_RESOURCE.fullmatch(line) and "ammunition" not in record["families"]:
            yield _rule("resource_use", "skill_specific", source=source, source_text=line,
                        recipient="bearer", amount=None, blocked_fields=["capacity_or_scope_if_unstated", "resource_lifecycle"])


def _identity_sample(slug, component, sha256):
    return {"url": f"https://limbusdeck.com/en/database/identities/{slug}",
            "path": f"data/external/limbusdeck/html/{slug}.html", "sha256": sha256,
            "basis": "pinned_component_example", "source_component_key": f"{slug}:{component}"}


_EXECUTION_MODELS = {
    "coin_reuse": _rule("reuse_named_coin", "source_specific", executable=assess_execution,
        source=_identity_sample("cinq-assoc-east-section-3-hong-lu", "skills:0", "ee7432d675990e3680dbff59ea3537efa3cbbd28beecad8106ddf2daf5cdb2a2"),
        inputs=("event", "conditions_met", "repeats_in_scope", "resource_instruction_if_applicable", "stock_if_applicable"),
        scope="component_candidate", selectors=["current_coin", "final_coin"], cost="component_specific"),
    "coin_addition": _rule("add_numbered_coin", "source_specific", executable=assess_execution,
        source=_identity_sample("dawn-office-rep-gregor", "skills:0", "fb45afc424cca0c9eca5afd502a7c02521beb6c7b9a78e051c52395b7f07eeb7"),
        inputs=("event", "conditions_met"), scope="component_candidate"),
    "coin_cancellation": _rule("cancel_subsequent_coins_and_reload", "mid_skill_exhaustion", executable=assess_resource_instruction,
        source=_identity_sample("lobotomy-ego-hornet-alteration-meursault", "passives:0", "d159fae261a4155ac7d28bae46eab16cbd380a8bd440c5fc7989137b293a3f19"),
        inputs=("instruction", "stock", "missing_rule", "event"), scope="source_specific_spore_round_policy"),
    "skill_replacement": _rule("replace_with_named_skill", "source_specific", executable=assess_execution,
        source=_identity_sample("dawn-office-fixer-faust", "skills:2", "0be3d85a25b715606cac5fe8e04b696e8403e762588d2300c00ae5e66797f92f"),
        inputs=("event", "conditions_met", "repeats_in_scope", "blocking_condition_met_if_present"), scope="component_candidate"),
    "skill_reuse": _rule("reuse_skill_on_source_condition", "source_specific", executable=assess_execution,
        source=_identity_sample("cinq-assoc-west-section-3-meursault", "skills:2", "5bb7e9b3c6f15bbc8ab62da89b5f59f71b9b778ec4ceca4ff2f86dae702ea97f"),
        inputs=("event", "conditions_met", "is_reused_skill"), scope="component_candidate"),
}

_TEAM_RULES = {"path": "docs/mechanics/team_composition_sources.md", "basis": "registry_with_pinned_component_examples"}
_GENERAL_MODELS = {
    "sin_owned": ("Owned", "sin_resource", ["mixed_requirement_logic_and_check_timing"], [
        _rule("check_stock_threshold", "requirement_check", source=_TEAM_RULES, executable=project_sin_gate,
              inputs=("affinity", "minimum", "stock"), mode="owned", consumes_stock=False),
    ]),
    "sin_resonance": ("Sin Resonance", "skill", ["resonance_offense_modifiers_and_special_skill_eligibility"], [
        _rule("count_selected_affinity", "turn_selection", source=_TEAM_RULES, executable=project_sin_gate,
              inputs=("affinity", "minimum", "selected_skills"), mode="resonance"),
    ]),
    "sin_absolute_resonance": ("Absolute Resonance", "skill", ["eligibility_and_modifiers_for_special_skills"], [
        _rule("count_consecutive_affinity", "turn_selection", source=_TEAM_RULES, executable=project_sin_gate,
              inputs=("affinity", "minimum", "selected_skills"), mode="absolute_resonance"),
    ]),
    "sin_generation": ("Sin Generation", "sin_resource", ["exact_credit_timing_and_defense_or_cancelled_skill_exceptions"], [
        _rule("link_skill_to_affinity_supply", "skill_use", source=_TEAM_RULES,
              scope="potential_supply", inputs=("skill_sin_affinity",)),
    ]),
    "sin_resource": ("Sin Resource", "sin_resource", ["encounter_and_mode_specific_carryover"], [
        _rule("track_stock_by_affinity", "battle", source=_TEAM_RULES, inputs=("stock",),
              affinities=sorted(_SINS), separate_stocks=True),
    ]),
    "combat_passive": ("Combat Passive", None, ["individual_conditions_and_reset_periods"], [
        _rule("require_combat_role", "passive_check", source=_TEAM_RULES, recipient="fielded_identity",
              inputs=("deployment", "requirements", "event"), resource_gates=["combat:sin_owned", "combat:sin_resonance"]),
    ]),
    "support_passive": ("Support Passive", None, ["recipient_selection_for_individual_passives"], [
        _rule("require_support_role", "passive_check", source=_TEAM_RULES, recipient="effect_specific",
              inputs=("deployment", "requirements", "event"), resource_gates=["combat:sin_owned", "combat:sin_resonance"]),
    ]),
    "ego_passive": ("E.G.O Passive", None, ["activation_after_ego_use_and_carryover_exceptions"], [
        _rule("track_ego_passive_separately", "ego_use", source=_TEAM_RULES, scope="ego_owner",
              inputs=("equipped_ego", "relevant_battle_event")),
    ]),
    "ego_cost": ("E.G.O Cost", "sin_resource", ["corrosion_and_overclock_specific_cost_resolution"], [
        _rule("compare_cost_by_affinity", "ego_use", source=_TEAM_RULES, inputs=("costs", "stock", "sp"),
              implementation_reference="src.recommender.ego_recommender.assess_ego_resource_coverage"),
    ]),
    "ego_equipment": ("E.G.O Equipment", None, ["mode_and_default_zayin_exceptions"], [
        _rule("check_owner_grade_and_slot", "roster_validation", source=_TEAM_RULES, inputs=("assignments", "active_sinners_by_slug"),
              implementation_reference="src.recommender.ego_recommender.assess_ego_equipment"),
    ]),
    "negative_status_effects": ("Negative Status Effects", None, ["membership_or_exceptions_for_negative_effect_set"], [
        _rule("count_effect_types_for_requirement", "skill_condition_check", source=_TEAM_RULES,
              inputs=("recipient_negative_effects", "source_counting_mode"),
              modes=["effect_count", "distinct_effect_types"], scope="aggregate_operand"),
    ]),
}

_EVENT_SCOPES = {
    "before_use": ("Before Use", "skill", "before_execution"),
    "on_use": ("On Use", "skill", "skill_use"),
    "before_attack": ("Before Attack", "skill", "before_attack"),
    "attack_end": ("Attack End", "skill", "attack_resolution_complete"),
    "after_attack": ("After Attack", "skill", "after_attack"),
    "skill_end": ("Skill End", "skill", "skill_execution_complete"),
    "coin_start": ("Coin Start", "coin", "before_resolving_coin"),
    "current_coin_attack_end": ("Current Coin Attack End", "coin", "current_coin_attack_resolved"),
    "on_hit": ("On Hit", "coin", "hit_resolved"),
    "heads_hit": ("Heads Hit", "coin", "hit_with_heads"),
    "tails_hit": ("Tails Hit", "coin", "hit_with_tails"),
    "on_hit_without_cracking": ("On Hit without Cracking", "coin", "hit_without_cracking"),
    "on_crit": ("On Crit", "coin", "critical_hit_resolved"),
    "clash_start": ("Clash Start", "clash", "before_clash_resolution"),
    "clash_win": ("Clash Win", "clash", "clash_won"),
    "clash_lose": ("Clash Lose", "clash", "clash_lost"),
    "turn_start": ("Turn Start", "turn", "turn_begins"),
    "turn_end": ("Turn End", "turn", "turn_ends"),
    "combat_start": ("Combat Start", "combat_phase", "combat_phase_begins"),
    "combat_end": ("Combat End", "combat_phase", "combat_phase_ends"),
    "encounter_start": ("Encounter Start", "encounter", "encounter_begins"),
    "encounter_end": ("Encounter End", "encounter", "encounter_ends"),
    "on_ally_kill": ("On Ally Kill", "event", "ally_defeats_target"),
    "on_kill": ("On Kill", "event", "actor_defeats_target"),
    "deployed_ally_heads_hit": ("Deployed Ally Heads Hit", "coin", "selected_deployed_ally_hits_with_heads"),
}


def event_definition_id(trigger):
    if trigger in {"on_clash_win", "on_clash_lose"}:
        trigger = trigger.removeprefix("on_")
    return f"combat:event_{trigger}" if trigger in _EVENT_SCOPES else None


def _glossary_rules(record, dictionary):
    tag = record["source_key"]
    lines = record.get("clauses", ())
    source = record["source"]
    if tag == "SuperCoin" and len(lines) == 3:
        yield _rule("use_unbreakable_coin_after_hit", "after_incoming_hit", source=source,
                    source_text=lines[1], scope="attack_skill_with_unbreakable_coin")
    if tag == "Paralysis" and len(lines) == 1:
        yield _rule("override_coin_power", "coin_flip", source=source, source_text=lines[0], amount=0,
                    duration="one_turn", coins_per_count=1, inputs=("signed_power", "cracked", "paralyzed"),
                    executable=combat_rules.effective_coin_power)
    if tag == "CriticalDamageUp" and lines == ["For this turn: Deal +10% damage on Critical Hit for every Stack"]:
        yield _rule("modify_critical_damage", "critical_hit", source=source, source_text=lines[0], based_on="stack",
                    percent_per_stack=10, duration="one_turn", damage_layer=None)
    if tag == "CanDuelGuard" and len(lines) == 3:
        yield _supported_clause("raise_stagger_threshold", "clash_win", source, lines[0], based_on="guard_clash_power",
                                recipient="target", inputs=("guard_clash_power",))
        yield _supported_clause("reduce_incoming_final_power", "hit_after_clash_loss", source, lines[1], parameter="final_power",
                                based_on="guard_final_power_without_resonance_or_disparity", direction="decrease",
                                recipient="attacker", inputs=("guard_final_power_without_resonance_or_disparity",),
                                covered_clauses=[lines[2]], guard_power_exclusions=["resonance", "level_disparity"], exclusions_text=lines[2])
    if tag == "ChargeForceField" and len(lines) >= 3 and lines[0] == "Gain (Charge Barrier # x 3) Shield." and (
        "unit is a W Corp. employee" in lines[2] and "x 5" in lines[2]
    ):
        yield _rule("gain_shield", None, source=source, source_text=lines[0], unit="hp", based_on="charge_barrier_value",
                    multiplier=3, replacement={"condition": {"unit_faction": "W Corp. employee"}, "multiplier": 5,
                                               "source_text": lines[2]})
    if tag == "ChargeLoad" and len(lines) >= 3 and "consumed Charge Count deal +2.5% damage" in lines[1] and (
        "W Corp. employee" in lines[2] and "+5% damage" in lines[2]
    ):
        yield _rule("modify_outgoing_damage", "attack_hit", source=source, source_text=lines[1], based_on="value",
                    condition={"skill_consumed": "status:Charge", "unit": "count"}, percent_per_value=2.5, max_percent=15,
                    damage_layer=None, replacement={"condition": {"unit_faction": "W Corp. employee"},
                                                    "percent_per_value": 5, "max_percent": 30, "source_text": lines[2]})
    if tag == "RougeIshmaelCocoon":
        for line in lines:
            if line == "Cannot enter E.G.O Corrosion; instead, enters default Panic state (is affected by Panic-changing effects)":
                yield _rule("replace_corrosion_with_panic", "ego_corrosion", source=source, source_text=line,
                            condition="changing_room_active", allows_panic_type_modification=True)
    if tag == "WedgeMarkGreen" and "Turn Start: If there are no enemy \"Wedge Office\" characters on the field, this effect expires" in lines:
        yield _rule("expire", "turn_start", source=source,
                    source_text=next(line for line in lines if line.startswith("Turn Start: If there are no enemy")),
                    condition={"side": "enemy", "faction": "Wedge Office", "presence": False},
                    inputs=("enemy_wedge_office_present",))

    # Stop at a block header. A nested line cannot supply its own gate.
    for line in dict.fromkeys(lines):
        if line.endswith(":") or _BLOCK_HEADER.match(line):
            break
        if match := _TYPED_POWER.fullmatch(line):
            skill_type = (match[1] or "all").strip().lower()
            axis = "physical_type" if skill_type in _TYPES else "sin_affinity" if skill_type in _SINS else "skill_kind"
            if skill_type in _TYPES | _SINS | {"all", "attack", "defense"} and not any(
                rule.get("parameter") == "final_power" for rule in record["rules"]
            ):
                yield _rule("modify", "skill_roll", source=source, source_text=line, parameter="final_power",
                            direction="increase" if match[2].lower() == "gain" else "decrease", based_on="count",
                            skill_filter={"axis": axis, "value": skill_type}, duration="one_turn")
        elif match := _TYPED_FRAGILITY.fullmatch(line):
            skill_type = match[1].lower()
            if skill_type in _TYPES | _SINS:
                yield _rule("modify", "incoming_skill_hit", source=source, source_text=line, parameter="incoming_skill_damage",
                            direction="increase", based_on="count", percent_per_count=None, duration="one_turn",
                            maximum_count=int(match[2]), skill_filter={
                                "axis": "physical_type" if skill_type in _TYPES else "sin_affinity", "value": skill_type})
        elif match := _SPEED.fullmatch(line):
            yield _rule("modify_speed_bounds", None, source=source, source_text=line, amount=int(match[1]),
                        parameter="speed", bounds=["minimum", "maximum"])
        elif match := _EXPIRES.fullmatch(line):
            # Another clause may replace normal expiry (e.g. Gaze → Contempt).
            if not any(re.search(r"\b(?:instead of expir|except|does not expire)", other, re.I) for other in lines):
                yield _rule("expire", (match[1] or match[2]).lower().replace(" ", "_"), source=source, source_text=line)
        elif (match := _SCALED_GAIN.fullmatch(line)) or (match := _GENERATE.fullmatch(line)):
            target = dictionary.resolve(match[3])
            if not target or target["kind"] != "status" or any(
                re.match(rf"^cannot gain {re.escape(match[3])}\b", other, re.I) for other in lines
            ):
                continue
            scaled = match.re is _SCALED_GAIN
            # Leave unspecified Potency/Count and the rounding of scaling explicit.
            fields = {"based_on": "stack", "per": int(match[6] or 1), "maximum_amount": int(match[8]) if match[8] else None,
                      "rounding": None} if scaled else {}
            yield _rule("generate", match[1].lower().replace(" ", "_"), source=source, source_text=line,
                        recipient="bearer", mechanic_id=target["mechanic_id"], amount=int(match[2]),
                        unit=match[4].lower() if match[4] else None, applies="next_turn" if match[5] else "at_event", **fields)


def _definition_profile(record):
    rules = record["rules"]
    inputs = {name for rule in rules for name in rule.get("runtime_inputs", ())}
    source_inputs = inputs & {"base_power", "unit_level", "offset", "instruction", "resource_instruction_if_applicable", "missing_rule"}
    unitless = record["mechanic_id"].startswith("combat:event_") or record["mechanic_id"] in {
        "combat:guard", "combat:evade", "combat:counter", "combat:stagger", "combat:panic", "combat:corrosion",
        "combat:skill_replacement", "combat:skill_reuse", "combat:combat_passive", "combat:support_passive",
        "combat:ego_passive", "combat:ego_equipment",
    }
    clauses = tuple(dict.fromkeys(record.get("clauses", ())))
    covered = {rule["source_text"] for rule in rules if rule.get("clause_complete")}
    covered.update(clause for rule in rules for clause in rule.get("covered_clauses", ()))
    has_action_coverage = bool(covered)
    limits = {(limit.get("source_text") or "").lstrip("-· ") for limit in record["limits"]}
    parents = {related["name"].casefold() for related in record["related"] if isinstance(related, dict)
               and related.get("name") and related.get("mechanic_id")}
    covered.update(line for line in clauses if line.casefold().startswith("unique ") and line[7:].casefold() in parents)
    uncovered = [line for line in clauses if line not in covered and not (_CAP.fullmatch(line) and line in limits)]
    generic = {"structured_behavior", "application_and_stacking_rules", "unmodeled_clauses_and_edge_cases",
               "unreviewed_remaining_clauses_exceptions_and_order"}
    component_gaps = sorted({field for rule in rules if rule.get("component_only_gap") for field in rule.get("blocked_fields", ())})
    blocked = {field for rule in rules if not rule.get("component_only_gap") for field in rule.get("blocked_fields", ())}
    blocked.update(set(record["remaining"]) - generic)
    if record["kind"] == "status" and len(clauses) > 1 and any(rule.get("clause_complete") and rule["event"] in {
        "stat_check", "skill_roll",
    } for rule in rules) and not any(rule.get("clause_complete") and rule["action"] == "expire" for rule in rules):
        blocked.add("status_end_or_refresh_rule")
    complete = bool(clauses and has_action_coverage and not uncovered and not blocked and record["source"].get("sha256"))
    if complete:
        record["readiness"] = "complete"
        record["remaining"] = []
    elif rules and clauses:
        remaining = blocked
        if uncovered:
            remaining.add("unmodeled_source_clauses")
        if not record["source"].get("sha256"):
            remaining.add("pinned_description_missing")
        record["remaining"] = sorted(remaining)
    record["definition_profile"] = {
        "rule_completeness": "complete" if complete else "partial" if rules else "behavior_unknown",
        "units": "known" if record["units"] else "not_applicable" if unitless else "unknown",
        "scope_and_order_gaps": list(record["remaining"]),
        "source_verification": record["source_rule_status"],
        "independent_verification": record["independent_verification"],
        "programmatic_support": "executable_scope" if any(rule.get("implementation") or rule.get("implementation_reference") for rule in rules)
        else "structured" if rules else "none",
        "battle_observation": record["battle_observation"], "runtime_inputs": sorted(inputs - source_inputs),
        "source_inputs": sorted(source_inputs),
        "optional_runtime_inputs": ["count"] if any(rule.get("account_count") for rule in rules) else [],
        "source_standard": "not_applicable" if record["kind"] in {"status", "combat"} else "unknown",
        "uncovered_clauses": uncovered,
    }
    if component_gaps:
        record["definition_profile"]["component_scope_gaps"] = component_gaps


_DIRECT_EVENT = re.compile(r"(Turn Start|Turn End|Combat Start|Combat End|On Clash Win|On Clash Lose|On Critical Hit|On Hit|When hit|"
                           r"On Skill Use|On Base Attack Skill Use)[:,] "
                           r"(gain|inflict|heal) \+?(\d+) (.+?)( next turn)?(?: \((\d+) times? per (turn|skill|encounter)\))?\.?", re.I)
_DIRECT_STAT = re.compile(r"(Gain|Lose) (\d+) (Offense Level|Defense Level|Base Power|Final Power|Coin Power|Clash Power)\.?")
_MAX_HP_SHIELD = re.compile(r"Turn Start: Gain Shield equal to (\d+(?:\.\d+)?)% of (?:this unit's )?max HP\.?", re.I)
_SOURCE_SECTION = re.compile(r"(?:apply|activate|gain) (?:the )?following effects|^at .+:\s*$|^(?:in|when in|if) .+:\s*$|^\[.+\]$", re.I)
_POISE_AXIS_PAIR = re.compile(r"(On Kill|Turn Start|Turn End)[:,] gain (\d+) Poise(?: Potency)? and \+?(\d+) Poise Count"
                             r"( next turn)?(?: \((\d+) times? per turn\))?\.?", re.I)
_SYNERGY_STATUS = r"(?:Burn|Bleed|Tremor|Rupture|Sinking|Poise)"
_BASE_APPLICATION_MODIFIER = re.compile(
    rf"(?:At (\d+)\+ Stack, )?(?:(?:This unit's )?Base Skills inflict|This unit inflicts) \+(\d+) more (?:of )?"
    rf"({_SYNERGY_STATUS})(?: and ({_SYNERGY_STATUS}))? "
    rf"(Potency|Count)(?: and (?:{_SYNERGY_STATUS} )?(Potency|Count))?(?: on enemies| with its Base Skills)?\.?", re.I,
)
_BASE_APPLICATION_SUFFIX = re.compile(
    rf"Inflict \+(\d+) more ({_SYNERGY_STATUS}) and ({_SYNERGY_STATUS}) (Potency|Count) with Base Skills\.?", re.I,
)
_GROUPED_BEARER_GAIN = re.compile(
    rf"(Turn Start|Turn End|When hit)[:,] gain \+?(\d+) ({_SYNERGY_STATUS}) (Potency|Count) for every (\d+) Stack"
    rf"(?: \((once) per turn\))?\.?", re.I,
)
_GROUPED_STATUS_DEBUFF = re.compile(
    rf"Lose (\d+) (Clash Power|Defense Level|Offense Level) for every (\d+) ({_SYNERGY_STATUS}) (Potency|Count) on self"
    rf"(?: \(max (\d+)\))?\.?", re.I,
)
_GROUPED_STATUS_DAMAGE = re.compile(
    rf"Deal \+(\d+)% damage for every (\d+) ({_SYNERGY_STATUS}) (Potency|Count) on self \(max (\d+)%\)\.?", re.I,
)
_ROUNDED_STATUS_GAIN = re.compile(
    r"(Turn Start|Turn End): Gain \((Stack|Count|Value) / (\d+)\) ([\w -]+?) (Potency|Count|Stack) \(rounded down\)\.?", re.I,
)
_NAMED_AMMO_EXCEPTION = re.compile(r'This Ammo cannot be gained or raised due to external effects, excluding the "([^"]+)" E\.G\.O Skill\.?')

_COUNT_DAMAGE = re.compile(
    r"(Take|Deal) (more|less) damage (?:from|with) (?:(\w+) )?skills? based on the effect[’']s Count for one turn\. \(Max (\d+)\)", re.I
)
_FIXED_DAMAGE = re.compile(
    r"(?:(Base(?: Attack)? Skills|This Coin) )?(Deal[s]?|Take) ([+-]\d+(?:\.\d+)?)% damage"
    r"(?: (on Critical Hit|with Base Attack Skill's Unbreakable Coins|from Skills|from (\w+(?: and \w+)?) Skills))?\.?", re.I
)
_STATUS_DAMAGE_SCALE = re.compile(
    r"(?:(Base(?: Attack)? Skills) )?(Deal[s]?|Take) \+?(?:\((Stack|Value) x (\d+(?:\.\d+)?)\)% damage"
    r"|([+-]?\d+(?:\.\d+)?)% damage(?: on Critical Hit)? (?:for every|per) (?:1 )?(Stack|Value))"
    r"(?: \(max (\d+(?:\.\d+)?)%\))?\.?", re.I
)
_SIMPLE_DECAY = re.compile(r"Turn End: (?:Lose|Reduce) (\d+) (Stack|Count|Value)\.?$", re.I)
_CLASH_VALUE = re.compile(r"In a Clash, (gain|lose) Clash Power equal to the value\.?$", re.I)
_MOVE_STATS = re.compile(
    r"(?:At (\d+)\+ Stack, )?(Base (?:Attack )?Skills?|Defense Skills?) (?:gain )?"
    r"(Base Power|Coin Power|Clash Power|Final Power) ([+-]\d+)(?: for every (\d+) Stacks?)?\.?$", re.I
)
_BASED_STATUS_DAMAGE = re.compile(
    r"(Take|Deal) ([+-]\d+(?:\.\d+)?)% damage for every (Bleed|Sinking) on self "
    r"\(max (\d+)%((?:; for Focused Encounters, count Sinking on each Part separately)?)\)\.?", re.I
)
_GROUPED_STAT_GAIN = re.compile(
    r"(?:(Turn Start|Turn End): )?(?:At (\d+)(\+)? Stack, )?(?:[Gg]ain) (\d+) "
    r"(Offense Level(?: Up)?|Defense Level(?: Up| Down)?|Clash Power Up|Poise|Bind)"
    r"( next turn)? (?:for every|per) (?:(\d+) )?(Stacks?|Potency|Value)"
    r"(?: \(max (\d+)\))?\.?"
)
_SOURCE_SPEED = re.compile(r"(?:Raise )?(Min & Max|Min|Max) Speed(?: values by)?\s*([+-]?\s*\d+)\.?", re.I)
_STATUS_THRESHOLD_DAMAGE = re.compile(r"At (\d+)\+ Stack: at Turn End, gain (\d+) Haste next turn", re.I)


def _damage_filter(label):
    if not label or label == "skills":
        return {}
    values = label.casefold().split(" and ")
    axis = "physical_type" if set(values) <= _TYPES else "sin_affinity" if set(values) <= _SINS else None
    if axis is None:
        return None
    if len(values) == 1:
        return {"skill_filter": {"axis": axis, "value": values[0]}}
    fact = f"skill_{axis}"
    return {"condition_tree": _fact(fact, values, "in"), "inputs": (fact,)}


def _numeric_glossary_projections(record):
    source, tag, identifier = record["source"], record["source_key"], record["mechanic_id"]
    covered = {rule["source_text"] for rule in record["rules"] if rule.get("clause_complete")}
    covered.update(line for rule in record["rules"] for line in rule.get("covered_clauses", ()))
    scoped = False
    for line in record.get("clauses", ()):
        if _SOURCE_SECTION.search(line):
            scoped = True
        if line in covered:
            continue
        if match := _COUNT_DAMAGE.fullmatch(line):
            verb, direction, label, cap = match.groups()
            skill_filter = _damage_filter(label)
            if skill_filter is None:
                continue
            incoming = verb.casefold() == "take"
            yield _supported_clause("modify_damage", "incoming_skill_hit" if incoming else "attack_hit", source, line,
                                    recipient="bearer", delivery_scope="incoming" if incoming else "outgoing", unit="percent",
                                    based_on="count", arithmetic={"multiplier": 10}, maximum_amount=10 * int(cap),
                                    **({"direction": "decrease"} if direction.casefold() == "less" else {}),
                                    **skill_filter, inputs=("count",), duration="one_turn", damage_layer="dynamic",
                                    supporting_source={"url": "https://limbuscompany.wiki.gg/wiki/Status_Effects",
                                                       "section": record["name"], "basis": "game_description_transcription"},
                                    layer_source=_DAMAGE, supersedes_actions=["modify"])
        elif match := _SIMPLE_DECAY.fullmatch(line):
            # A nested decay can belong to a particular form.
            if not scoped or tag in {"TheUdjatOutis", "FourDimensionYisang", "OathFieldDonQuixote"}:
                yield _supported_clause("decrease", "turn_end", source, line, amount=int(match[1]),
                                        unit=match[2].lower(), recipient="bearer", mechanic_id=identifier,
                                        supersedes_actions=["decrease"])
        elif not scoped and (match := _FIXED_DAMAGE.fullmatch(line)):
            subject, verb, amount, qualifier, skill_type = match.groups()
            skill_filter = _damage_filter(skill_type)
            if skill_filter is None:
                continue
            incoming = verb.casefold() == "take"
            facts = []
            if subject and subject.lower().startswith("base"):
                facts.append(_fact("is_base_attack_skill" if "attack" in subject.lower() else "is_base_skill", True))
            if subject and subject.lower() == "this coin" or tag in {"BlackNightmareYisang"} or tag.startswith("FreishutzOutisEgoBullet_"):
                facts.append(_fact("source_coin_applies", True))
            if qualifier == "on Critical Hit":
                facts.append(_fact("critical_hit", True))
            if qualifier == "with Base Attack Skill's Unbreakable Coins":
                facts.extend([_fact("is_base_attack_skill", True), _fact("coin_is_unbreakable", True)])
            if qualifier and qualifier.startswith("from ") and not skill_type:
                facts.append(_fact("source_is_skill_damage", True))
            if gate := skill_filter.pop("condition_tree", None):
                facts.append(gate)
                skill_filter.pop("inputs", None)
            condition = {"condition_tree": {"all": facts}} if facts else {}
            yield _supported_clause("modify_damage", "attack_hit", source, line, amount=float(amount), unit="percent",
                                    recipient="bearer", delivery_scope="incoming" if incoming else "outgoing", **condition,
                                    inputs=tuple(fact["fact"] for fact in facts), **skill_filter,
                                    blocked_fields=["damage_modifier_layer"], supersedes_actions=["modify_outgoing_damage"])
        elif not scoped and (match := _STATUS_DAMAGE_SCALE.fullmatch(line)):
            subject, verb, axis, rate, alternate_rate, alternate_axis, cap = match.groups()
            incoming = verb.casefold() == "take"
            operand = (axis or alternate_axis).lower()
            flags = []
            if subject:
                flags.append(_fact("is_base_attack_skill" if "attack" in subject.lower() else "is_base_skill", True))
            if "on Critical Hit" in line:
                flags.append(_fact("critical_hit", True))
            rate = float(rate or alternate_rate)
            condition = {"condition_tree": {"all": flags}} if flags else {}
            yield _supported_clause("modify_damage", "attack_hit", source, line, based_on=operand, unit="percent",
                                    recipient="bearer", delivery_scope="incoming" if incoming else "outgoing",
                                    arithmetic={"multiplier": abs(rate)}, **({"direction": "decrease"} if rate < 0 else {}),
                                    **({"maximum_amount": float(cap)} if cap else {}), **condition,
                                    inputs=(operand, *[flag["fact"] for flag in flags]), blocked_fields=["damage_modifier_layer"])
        elif not scoped and (match := _BASED_STATUS_DAMAGE.fullmatch(line)):
            verb, rate, label, cap, part_scope = match.groups()
            effect = label.lower()
            operand = f"bearer_{effect}_potency"
            yield _supported_clause("modify_damage", "attack_hit", source, line, based_on=operand, unit="percent",
                                    mechanic_id={"bleed": "status:Laceration", "sinking": "status:Sinking"}[effect],
                                    recipient="bearer", delivery_scope="incoming" if verb.casefold() == "take" else "outgoing",
                                    arithmetic={"multiplier": float(rate)}, maximum_amount=int(cap), inputs=(operand,),
                                    effect_scope="bearer_part_in_focused_encounters" if part_scope else "bearer",
                                    blocked_fields=["damage_modifier_layer"])
        elif match := _CLASH_VALUE.fullmatch(line):
            yield _supported_clause("modify_stat", "skill_roll", source, line, based_on="value", parameter="clash_power",
                                    recipient="bearer", inputs=("value",), direction="increase" if match[1].lower() == "gain" else "decrease")
        elif not scoped and (match := _MOVE_STATS.fullmatch(line)):
            threshold, category, stat, amount, group = match.groups()
            flags = [_fact("is_defense_skill" if category.lower().startswith("defense")
                           else "is_base_attack_skill" if "Attack" in category else "is_base_skill", True)]
            if threshold:
                flags.append(_fact("stack", int(threshold), "ge"))
            arithmetic = {"based_on": "stack", "arithmetic": {"floor_divisor": int(group), "group_amount": abs(int(amount))},
                          **({"direction": "decrease"} if int(amount) < 0 else {})} if group else {"amount": int(amount)}
            yield _supported_clause("modify_stat", "skill_roll", source, line, recipient="bearer", parameter=_event_label(stat),
                                    condition_tree={"all": flags}, inputs=(*[flag["fact"] for flag in flags], *(("stack",) if group else ())),
                                    **arithmetic)
        elif (not scoped or tag in {"Coffin", "LanternGregBigBird"}) and (match := _GROUPED_STAT_GAIN.fullmatch(line)):
            event, threshold, plus, amount, label, delayed, group, unit, cap = match.groups()
            axis = unit.lower().removesuffix("s")
            when = _event_label(event) if event else "turn_end" if tag == "Coffin" else "stat_check"
            statuses = {"Offense Level Up": ("status:AttackUp", "potency"), "Defense Level Up": ("status:DefenseUp", "potency"),
                        "Defense Level Down": ("status:DefenseDown", "potency"), "Clash Power Up": ("status:ParryingResultUp", "value"),
                        "Poise": ("status:Breath", "potency"), "Bind": ("status:Binding", "count")}
            condition = [_fact("stack", int(threshold), "ge" if plus else "eq")] if threshold else []
            if tag == "AlcoholKimPersonal":
                condition.append(_fact("is_blade_lineage_mentor_meursault", False))
            gate = {"condition_tree": {"all": condition}} if condition else {}
            status, status_unit = statuses.get(label, (None, None))
            yield _supported_clause("generate" if status else "modify_stat", when, source, line, recipient="bearer",
                                    mechanic_id=status, unit=status_unit, parameter=None if status else _event_label(label),
                                    at="next_turn" if delayed else None, based_on=axis, **gate,
                                    arithmetic={"floor_divisor": int(group or 1), "group_amount": int(amount)},
                                    inputs=(axis, *[fact["fact"] for fact in condition]),
                                    **({"maximum_amount": int(cap)} if cap else {}))
        elif not scoped and (match := _SOURCE_SPEED.fullmatch(line)):
            parameter = {"min & max": "speed_bounds", "min": "min_speed", "max": "max_speed"}[match[1].lower()]
            yield _supported_clause("modify_stat", "stat_check", source, line, amount=int(match[2].replace(" ", "")),
                                    parameter=parameter, recipient="bearer", supersedes_actions=["modify_speed_bounds", "modify_stat"])
        elif not scoped and (match := _STATUS_THRESHOLD_DAMAGE.fullmatch(line)):
            yield _supported_clause("generate", "turn_end", source, line, mechanic_id="status:Agility", unit="count",
                                    amount=int(match[2]), condition_tree=_fact("stack", int(match[1]), "ge"),
                                    recipient="bearer", at="next_turn", inputs=("stack",))


def _project_damage_modifier(source, line, scope, *, inputs=(), gates=(), **fields):
    return _supported_clause("modify_damage", "attack_hit", source, line, recipient="bearer", unit="percent",
                             delivery_scope=scope, inputs=(*inputs, *[gate["fact"] for gate in gates]), **fields,
                             **({"condition_tree": {"all": gates}} if gates else {}),
                             blocked_fields=["damage_modifier_layer"])


def _status_amount_sequences(record):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    if tag == "HeishouSynergy":
        for index, group, cap, amount, parameter, mechanic in (
            (2, 1, 5, 1, "max_speed", None), (3, 2, 2, 1, "min_speed", None),
            (3, 2, 5, 1, None, "status:DefenseUp"), (4, 3, 3, 1, None, "status:AttackUp"),
        ):
            yield _supported_clause("generate" if mechanic else "modify_stat", "turn_start", source, lines[index],
                                    recipient="bearer", based_on="stack", arithmetic={"floor_divisor": group, "group_amount": amount},
                                    maximum_amount=cap, parameter=parameter, mechanic_id=mechanic, unit="potency" if mechanic else None,
                                    inputs=("stack",), covered_clauses=[lines[1]], activation_window="turn_start")
        yield _project_damage_modifier(source, lines[2], "outgoing", based_on="stack",
                                       inputs=("stack",), gates=(_fact("source_is_skill_damage", True),))
    if tag in {"BattlefieldHorse", "MelodyBodyArt"}:
        if tag == "BattlefieldHorse":
            yield _supported_clause("modify_stat", "stat_check", source, lines[0], recipient="bearer", amount=2, parameter="defense_level")
            line, gate = lines[0], {}
        else:
            line = next(line for line in lines if "Clash Power +1" in line)
            gate = {"condition_tree": _fact("is_base_attack_skill", True), "inputs": ("is_base_attack_skill",)}
            yield _project_damage_modifier(source, line, "outgoing", amount=10, gates=(_fact("is_base_attack_skill", True),))
        yield _supported_clause("modify_stat", "skill_roll", source, line, recipient="bearer", amount=1, parameter="clash_power", **gate)
    if tag in {"WornHeartGreg", "CuredFilm", "EntangledCurseTalisman", "MlynarWaiting", "Coffin"}:
        for pattern, event, divisor, parameter, status, axis, cap, delay in {
            "WornHeartGreg": [("At 50%- HP, gain 1 Defense", "stat_check", 3, "defense_level", None, "stack", None, None)],
            "CuredFilm": [("Turn Start: gain (Stack / 3)", "turn_start", 3, None, "status:DefenseUp", "stack", 3, None)],
            "EntangledCurseTalisman": [("When this effect expires, gain", "expiry", 4, None, "status:Reduction", "stack", 2, "next_turn")],
            "MlynarWaiting": [("For every (Stack / 8)", "stat_check", 8, "aggro", None, "stack", 5, None),
                              ("For every (Stack / 20)", "status_amount_query", 20, None, "status:Protection", "stack", 2, None)],
            "Coffin": [("Raise minimum Speed by", "turn_end", 4, "min_speed", None, "value", 2, "next_turn")],
        }[tag]:
            line = next(line for line in lines if line.startswith(pattern))
            gate = {"condition_tree": _fact("bearer_current_hp_percent", 50, "lt"), "inputs": (axis, "bearer_current_hp_percent")} \
                if tag == "WornHeartGreg" else {"inputs": (axis,)}
            recipient = "bearer_leftmost_slot" if parameter == "aggro" else "bearer"
            yield _supported_clause("generate" if status else "modify_stat", event, source, line, recipient=recipient,
                                    based_on=axis, arithmetic={"floor_divisor": divisor}, parameter=parameter, mechanic_id=status,
                                    unit="count" if status in {"status:Reduction", "status:Protection"} else "potency" if status else None,
                                    at=delay, **({"maximum_amount": cap} if cap is not None else {}), **gate,
                                    blocked_fields=["refresh_timing"] if tag == "MlynarWaiting" else [])
    if tag in {"DawnFaust", "DawnFaustDying"}:
        line = next(line for line in lines if "and deal +(" in line and "# of Coins" in line)
        power, damage = (2, 45) if tag == "DawnFaust" else (3, 90)
        yield _project_steps(source, "on_use", [line], [
            {"action": "modify_stat", "parameter": "base_power", "amount": power, "recipient": "bearer"},
            {"action": "modify_damage", "unit": "percent", "amount": damage, "divisor_fact": "coin_count",
             "delivery_scope": "outgoing", "recipient": "bearer"},
        ], condition_tree=_fact("is_base_attack_skill", True), inputs=("is_base_attack_skill", "coin_count"),
                             blocked_fields=["damage_modifier_layer"])
    if tag == "BlackNightmareYisang":
        line = next(line for line in lines if line == "Deal +30% damage")
        yield _project_damage_modifier(source, line, "outgoing", amount=30, gates=(_fact("skill_name", "Furioso-Replica"),))
    if tag == "CriticalDamageUp":
        yield _supported_clause("modify_damage", "attack_hit", source, lines[0], unit="percent", recipient="bearer",
                                based_on="stack", arithmetic={"multiplier": 10}, delivery_scope="outgoing", duration="one_turn",
                                damage_layer="dynamic", layer_source=_DAMAGE,
                                condition_tree=_fact("critical_hit", True), inputs=("stack", "critical_hit"))
    if tag == "ProtectStanceRyoshu":
        yield _project_damage_modifier(source, lines[1], "incoming", based_on="stack", arithmetic={"multiplier": 10},
                                       direction="decrease", inputs=("stack",))
        yield _supported_clause("generate", "turn_start", source, lines[2], mechanic_id="combat:shield", unit="hp",
                                recipient="bearer", based_on="poise_potency", maximum_amount=20, inputs=("poise_potency",))
    if tag == "VendettaMark":
        line = next(line for line in lines if "damage from The Middle" in line)
        yield _project_damage_modifier(source, line, "incoming", based_on="stack", arithmetic={"multiplier": 2},
                                       maximum_amount=20, inputs=("stack",),
                                       gates=(_fact("attacker_factions", "The Middle", "contains"), _fact("attacker_is_enemy", True)))
    if tag in {"GazeRyoshu", "ContemptRyoshu"}:
        line = next(line for line in lines if line.startswith("Take and deal"))
        fields = {"based_on": "stack", "arithmetic": {"multiplier": 10}, "inputs": ("stack",)} if tag == "GazeRyoshu" else {"amount": -50}
        for scope, fact in (("incoming", "attacker_sinner"), ("outgoing", "target_sinner")):
            yield _project_damage_modifier(source, line, scope, gates=(_fact(fact, "Ryoshu"),), **fields)
    if tag in {"HeatingWireIshmael", "TestWaitingMeursault", "NoirScissorShield", "ChickenStance"}:
        clause, event, limit, gates = {
            "HeatingWireIshmael": ("If target hit by Base Skills has Burn", "on_hit", 2,
                                   [_fact("is_base_skill", True), _fact("target_has_burn", True)]),
            "TestWaitingMeursault": ("On Reuse of a Coin", "coin_reuse", 1, [_fact("skill_name", "Critique"),
                                     _fact("skill_owner_identity", "the-ring-fauvist-docent-rodion")]),
            "NoirScissorShield": ("On Skill Use, heal 5 SP", "on_use", 1, [_fact("bearer_is_charge_identity", True)]),
            "ChickenStance": ("While this unit has this effect, heal", "enemy_staggered_or_defeated", 3,
                              [_fact("bearer_caused_enemy_stagger_or_defeat", True)]),
        }[tag]
        gates.append(_fact("source_activations_in_period", limit, "lt"))
        line = next(line for line in lines if line.startswith(clause))
        yield _supported_clause("heal", event, source, line, unit="sp", amount=5 if tag == "NoirScissorShield" else 3,
                                recipient="bearer", limit=limit, limit_period="turn", condition_tree={"all": gates},
                                inputs=tuple(gate["fact"] for gate in gates))
    if tag == "ScarletMothRodion":
        yield _supported_clause("heal", "turn_end", source, lines[1], unit="hp", recipient="bearer", based_on="max_hp",
                                arithmetic={"multiplier_formula": {"based_on": "stack", "multiplier": 1}, "divisor": 100},
                                minimum_amount=1, inputs=("max_hp", "stack"), blocked_fields=["healed_hp_rounding"])
        yield _supported_clause("heal", "turn_end", source, lines[2], unit="sp", recipient="bearer", based_on="stack", inputs=("stack",))
    if tag in {"RedApricotBlossom", "BloomingThornsRodionFirst", "MagicalGirlResponse"}:
        if tag == "RedApricotBlossom":
            yield _project_steps(source, "hit_received", [lines[3]], [
                {"action": "generate", "mechanic_id": "status:Laceration", "based_on": "value", "unit": "potency",
                 "arithmetic": {"divisor": 2}, "recipient": "bearer"},
                {"action": "modify_damage", "based_on": "value", "arithmetic": {"multiplier": 3},
                 "unit": "percent", "delivery_scope": "incoming", "recipient": "bearer"},
            ], condition_tree=_fact("critical_hit", True), inputs=("value", "critical_hit"),
                                 blocked_fields=["damage_modifier_layer", "bleed_gain_rounding"])
        elif tag == "BloomingThornsRodionFirst":
            yield _supported_clause("modify_stat", "stat_check", source, lines[2], recipient="bearer", parameter="defense_level",
                                    based_on="stack", arithmetic={"floor_divisor": 2}, maximum_amount=5, inputs=("stack",))
            yield _project_steps(source, "hit_received", [lines[3]], [
                {"action": "apply", "mechanic_id": "status:Laceration", "amount": 1, "unit": "potency", "recipient": "attacker"},
                {"action": "decrease", "mechanic_id": key, "amount": 1, "unit": "stack", "recipient": "bearer"},
            ], blocked_fields=["loss_vs_application_order"])
        else:
            yield _project_steps(source, "status_gain_resolved", [lines[1]], [
                {"action": "generate", "mechanic_id": mechanic, "amount": 1, "unit": "count", "recipient": "bearer"}
                for mechanic in ("status:Enhancement", "status:AttackDmgUp")
            ], condition_tree=_fact("gained_status_id", key), inputs=("gained_status_id",))


def _damage_and_resource_amounts(record):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    if tag in {"NoirSuitAlly", "NoirBindArmorAlly"}:
        suit = tag == "NoirSuitAlly"
        hit_line = next(line for line in lines if line.startswith("When hit while this unit has Shield"))
        hit_cap, gain = (10, 5) if suit else (5, 1)
        yield _supported_clause("generate", "hit_received", source, hit_line, mechanic_id=key, amount=gain,
                                unit="stack", recipient="bearer",
                                remaining_cap={"used_fact": "shield_hit_stacks_gained_this_turn", "maximum": hit_cap},
                                condition_tree=_fact("had_shield_at_hit", True), limit=hit_cap, limit_period="turn",
                                inputs=("shield_hit_stacks_gained_this_turn", "had_shield_at_hit"))
        if not suit:
            yield _project_steps(source, "turn_end", [lines[-1]], [
                {"action": "generate", "mechanic_id": "combat:shield", "based_on": "stack", "unit": "hp",
                 "arithmetic": {"multiplier": 5}, "recipient": "bearer", "at": "next_turn"},
                {"action": "decrease", "mechanic_id": key, "amount": 1, "unit": "stack", "recipient": "bearer"},
            ], inputs=("stack",), blocked_fields=["shield_snapshot_vs_end_turn_decay_order"])
        else:
            yield _supported_clause("generate", "turn_end", source, lines[4], mechanic_id=key, unit="stack", amount=10,
                                    recipient="bearer", condition_tree=_fact("shield_hp", 0, "gt"), inputs=("shield_hp",))
            for action, event, index, scale in (("gain", "resource_gain_resolved", 6, 1),
                                                ("consume", "resource_consumption_resolved", 7, 2)):
                # The gain branch explicitly counts the requested increase even when the pool clips it.
                origin = ["skill", "passive"]
                receipt_fact = f"preservation_{action}_for_overcoat"
                change = _resource_change(receipt_fact, "status:ChargeNoirAlly", "count", action, origin=origin)
                basis = {"based_on": "preservation_gain_before_cap"} if action == "gain" else {"based_on_resolved_change": change}
                yield _supported_clause("generate", event, source, lines[index], mechanic_id=key, recipient="bearer", unit="stack",
                                        **basis, arithmetic={"multiplier": scale},
                                        remaining_cap={"used_fact": "preservation_stacks_granted_this_turn", "maximum": 30},
                                        condition_tree=_resolved_gate(change, minimum=0 if action == "gain" else 1),
                                        inputs=(receipt_fact, "bearer_id", "preservation_stacks_granted_this_turn",
                                                *(("preservation_gain_before_cap",) if action == "gain" else ())),
                                        limit=30, limit_period="turn", covered_clauses=lines[5:6] + lines[8:9])
    if tag in {"HowlingCocoonAlly", "HowlingCocoonTwoAlly", "GhostKimPersonal", "WornHeartGreg"}:
        line = next(line for line in lines if "heal " in line and ("% of damage" in line or "% HP" in line or "% of damage dealt" in line))
        gates = [_fact("is_base_skill", True)] if tag != "GhostKimPersonal" else []
        if tag.startswith("Howling"):
            rate = 3 if tag == "HowlingCocoonAlly" else 6
            gates.append(_fact("source_activations_in_period", 5, "lt"))
            fields = {"based_on": "max_hp", "arithmetic": {"multiplier": rate, "divisor": 100},
                      "limit": 5, "limit_period": "turn", "inputs": ("max_hp", *(gate["fact"] for gate in gates)),
                      "blocked_fields": ["healed_hp_rounding"]}
        elif tag == "WornHeartGreg":
            gates.append(_fact("bearer_current_hp_percent", 40, "lt"))
            fields = {"based_on": "resolved_damage_dealt", "arithmetic": {
                "multiplier_formula": {"based_on": "stack", "multiplier": 5}, "floor_divisor": 100},
                "minimum_amount": 1, "remaining_cap": {"used_fact": "healed_so_far_by_skill", "maximum": 30},
                "inputs": ("resolved_damage_dealt", "stack", "healed_so_far_by_skill", *(gate["fact"] for gate in gates))}
        else:
            fields = {"based_on": "resolved_damage_dealt", "arithmetic": {"divisor": 10},
                      "remaining_cap": {"used_fact": "healed_so_far_by_skill", "maximum_fact": "half_max_hp_skill_heal_cap"},
                      "inputs": ("resolved_damage_dealt", "healed_so_far_by_skill", "half_max_hp_skill_heal_cap"),
                      "blocked_fields": ["healed_hp_rounding"]}
        yield _supported_clause("heal", "on_hit", source, line, unit="hp", recipient="bearer",
                                **({"condition_tree": {"all": gates}} if gates else {}), **fields)
    if tag in {"BlessingAlly", "DespairAlly"}:
        blessing = tag == "BlessingAlly"
        line = next(line for line in lines if "Sword for every" in line)
        expected_sp = _fact("current_sp", 8 if blessing else -8, "ge" if blessing else "le")
        yield _supported_clause("generate", "turn_start", source, line,
                                mechanic_id="status:ProtectiveSword" if blessing else "status:PenetratingSword",
                                unit="stack", recipient="bearer", based_on="current_sp",
                                arithmetic={"multiplier": 1 if blessing else -1, "floor_divisor": 8},
                                maximum_amount=5, condition_tree=expected_sp, inputs=("current_sp",))
    if tag == "SwordCutwithTear":
        yield _supported_clause("generate", "turn_start", source, lines[1], mechanic_id="status:BlackTearsAlly", amount=5,
                                unit="stack", recipient="bearer", condition_tree=_fact("stack", 3), inputs=("stack",))
        yield _supported_clause("lose", "turn_end", source, lines[2], amount_basis="sp_loss", unit="sp", recipient="bearer",
                                based_on="stack", arithmetic={"multiplier": 15}, inputs=("stack",))
        for index, gate, target, axis in ((4, "has_blessing", "status:ParryingResultUp", "value"),
                                         (5, "has_despair", "status:PenetrateResultUp", "count")):
            yield _supported_clause("generate", "turn_start", source, lines[index], mechanic_id=target, unit=axis,
                                    recipient="bearer", based_on="stack", condition_tree=_fact(gate, True), inputs=("stack", gate))
    if tag == "NoirScissorShield":
        line = next(line for line in lines if line.startswith("On Base Skill Hit, deal Slash"))
        yield _supported_clause("additional_damage", "on_hit", source, line, recipient="target", unit="hp",
                                based_on="coin_final_damage", arithmetic={"divisor": 20}, condition_tree=_fact("is_base_skill", True),
                                inputs=("coin_final_damage", "is_base_skill"), blocked_fields=["additional_damage_rounding"],
                                damage_type="slash")
    if tag in {"BuffetSinclair", "TransformSinclair"}:
        transformed = tag == "TransformSinclair"
        line = next(line for line in lines if "damage from Bleed" in line)
        gates = [_fact("damage_source_status_id", "status:Laceration")]
        if transformed:
            gates.append(_fact("pulsation_potency", 2, "ge"))
        yield _supported_clause("modify_damage", "status_damage_received", source, line, amount=-25 if transformed else -50,
                                unit="percent", recipient="bearer", delivery_scope="incoming", condition_tree={"all": gates},
                                inputs=tuple(gate["fact"] for gate in gates), blocked_fields=["bleed_damage_resolution_order"])
        if not transformed:
            line = next(line for line in lines if line.startswith("On Base Attack Skill Hit"))
            yield _supported_clause("generate", "on_hit", source, line, mechanic_id="status:Laceration", unit="potency",
                                    recipient="bearer", based_on="stack", condition_tree=_fact("is_base_attack_skill", True),
                                    inputs=("stack", "is_base_attack_skill"))
        else:
            yield _supported_clause("modify_stat", "skill_roll", source, lines[3], parameter="base_power",
                                    recipient="bearer", amount=1,
                                    condition_tree={"all": [_fact("pulsation_potency", 4, "ge"), _fact("is_base_skill", True)]},
                                    inputs=("pulsation_potency", "is_base_skill"))


def _scoped_quantitative_projections(record):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    if (tag or "").startswith("FreishutzOutisEgoBullet_"):
        gate = _fact("source_coin_applies", True)
        for line in lines:
            if "raise the target's stagger threshold by damage dealt" in line.lower():
                maximum = int(re.search(r"\(max (\d+)\)", line)[1])
                ops = [{"action": "raise_stagger_threshold", "recipient": "target", "based_on": "resolved_damage_dealt",
                        "maximum_amount": maximum}]
                if "Fragility next turn" in line:
                    ops.append({"action": "apply", "mechanic_id": "status:Vulnerable", "recipient": "target",
                                "amount": 3, "unit": "count", "at": "next_turn", "after": 0})
                yield _project_steps(source, "on_hit", [line], ops, condition_tree=gate,
                                     inputs=("source_coin_applies", "resolved_damage_dealt"))
            elif line.startswith("Deal damage to targets other than the main target"):
                yield _project_steps(source, "before_attack", [line], [
                    {"action": "select_damage_targets", "recipient": "subtargets", "recipient_selection": {
                        "scope": "field", "bearer": "include", "limit": 4, "exclude_fact": "main_target_id",
                        "eligibility": _fact("is_target_of_current_attack", True)}},
                    {"action": "override_damage", "amount": 0, "unit": "hp", "recipient": "main_target"},
                ], condition_tree=gate, inputs=("source_coin_applies", "recipient_pool", "main_target_id"),
                                     blocked_fields=["target_priority_at_cap"])
            elif line.startswith("On Hit, inflict") and "10 Burn" in line:
                ops = [{"action": "apply", "mechanic_id": "status:Combustion", "amount": 10, "unit": "potency", "recipient": "target"}]
                if "2 Attack Power Down" in line:
                    ops.insert(0, {"action": "apply", "mechanic_id": "status:Reduction", "amount": 2,
                                   "unit": "count", "recipient": "target"})
                if "next turn" in line:
                    ops.extend({"action": "apply", "mechanic_id": identifier, "amount": 4, "unit": "potency",
                                "recipient": "target", "at": "next_turn", "after": 0}
                               for identifier in ("status:AttackDown", "status:DefenseDown"))
                yield _project_steps(source, "on_hit", [line], ops, condition_tree=gate, inputs=("source_coin_applies",))
            elif line.startswith("Deal +2.5% damage for every 1% missing HP"):
                yield _project_damage_modifier(source, line, "outgoing", based_on="target_missing_hp_percent",
                                               arithmetic={"multiplier": 2.5}, maximum_amount=200,
                                               inputs=("target_missing_hp_percent",), gates=(gate,))
    if tag in {"DawnGregor", "DawnGregorDying"}:
        dying = tag == "DawnGregorDying"
        gate = _fact("waxen_pinion_state_active", True)
        line = next(line for line in lines if line.startswith("Turn Start: Gain Shield equal to"))
        yield _supported_clause("generate", "turn_start", source, line, mechanic_id="combat:shield", unit="hp",
                                recipient="bearer", based_on="max_hp", arithmetic={"multiplier": 20 if dying else 15, "divisor": 100},
                                condition_tree=gate, inputs=("waxen_pinion_state_active", "max_hp"),
                                blocked_fields=["shield_rounding"])
        line = next(line for line in lines if line.startswith("When hit while this unit has Shield"))
        yield _supported_clause("apply", "hit_received", source, line, mechanic_id="status:Combustion", unit="potency",
                                recipient="attacker", amount=2 if dying else 1, limit=2, limit_period="turn",
                                condition_tree={"all": [gate, _fact("had_shield_at_hit", True),
                                                        _fact("waxen_pinion_burn_activations_this_turn", 2, "lt")]},
                                inputs=("waxen_pinion_state_active", "had_shield_at_hit", "waxen_pinion_burn_activations_this_turn"))
        if dying:
            line = next(line for line in lines if "heal 50% HP" in line)
            yield _project_steps(source, "turn_start", [line], [
                {"action": "enter_state", "new_state": "waxen_pinion", "recipient": "bearer"},
                {"action": "heal", "based_on": "max_hp", "arithmetic": {"divisor": 2}, "unit": "hp", "recipient": "bearer"},
                {"action": "set_value", "based_on": "max_sp", "parameter": "sp", "unit": "sp", "recipient": "bearer"},
            ], condition_tree=_fact("waxen_pinion_activations_this_encounter", 0),
                                 inputs=("waxen_pinion_activations_this_encounter", "max_hp", "max_sp"),
                                 limit=1, limit_period="encounter", blocked_fields=["healed_hp_rounding"])
    if tag == "MiddleFatherGutsOutis":
        yield _project_damage_modifier(source, lines[2], "incoming", based_on="great_sister_tattoo_stack",
                                       arithmetic={"multiplier": 4, "offset": 30, "floor_divisor": 1},
                                       maximum_amount=50, direction="decrease", inputs=("great_sister_tattoo_stack",),
                                       gates=(_fact("source_is_skill_damage", True),))
        yield _supported_clause("heal", "clash_win", source, lines[3], based_on="clash_count",
                                arithmetic={"multiplier": 5}, maximum_amount=15, unit="sp", recipient="bearer", inputs=("clash_count",))
        yield _supported_clause("schedule_damage_modifier", "turn_end", source, lines[4], amount=10, unit="percent",
                                recipient="bearer", at="next_turn", delivery_scope="outgoing", skill_kind="base_skill",
                                condition_tree={"all": [_fact("lost_sp_from_own_skills_this_turn", True),
                                                        _fact("damage_bonus_queued_this_turn", False)]},
                                limit=1, limit_period="turn", inputs=("lost_sp_from_own_skills_this_turn", "damage_bonus_queued_this_turn"),
                                blocked_fields=["damage_modifier_layer"])
    if tag == "KnowledgeTraining":
        gate = _fact("erudition_discard_bonuses_this_turn", 0)
        yield _supported_clause("generate", "skill_discarded", source, lines[1], mechanic_id="combat:shield", unit="hp",
                                recipient="bearer", based_on="max_hp", arithmetic={
                                    "multiplier_formula": {"based_on": "value", "multiplier": 3}, "divisor": 200},
                                condition_tree=gate, limit=1, limit_period="turn",
                                inputs=("max_hp", "value", "erudition_discard_bonuses_this_turn"), blocked_fields=["shield_rounding"])
        yield _supported_clause("modify_stat", "skill_discarded", source, lines[2], parameter="clash_power", amount=1,
                                recipient="bearer", condition_tree={"all": [gate, _fact("insight", 2, "ge")]},
                                limit=1, limit_period="turn", inputs=("erudition_discard_bonuses_this_turn", "insight"),
                                blocked_fields=["clash_bonus_duration_and_timing_of_insight_check"])
    if tag == "RootSoupKimPersonal":
        line = next(line for line in lines if "Clash Power (rounded down)" in line)
        yield _supported_clause("modify_stat", "skill_roll", source, line, parameter="clash_power", direction="decrease",
                                recipient="bearer", based_on="poise_potency", arithmetic={"floor_divisor": 2},
                                condition_tree=_fact("skill_name", "Yield My Flesh"), inputs=("poise_potency", "skill_name"))
        line = next(line for line in lines if "Blade Lineage Salsu, Base Skills" in line)
        yield _project_steps(source, "before_attack", [line], [
            {"action": "modify_stat", "parameter": "final_power", "amount": 1, "recipient": "bearer"},
            {"action": "modify_damage", "recipient": "bearer", "delivery_scope": "outgoing", "unit": "percent",
             "amount": 120, "divisor_fact": "coin_count"},
        ], condition_tree={"all": [_fact("has_true_essence", True), _fact("is_blade_lineage_salsu", True), _fact("is_base_skill", True)]},
                             inputs=("has_true_essence", "is_blade_lineage_salsu", "is_base_skill", "coin_count"),
                             blocked_fields=["damage_modifier_layer"])
    if tag == "DespairKnightEGOSword":
        line = next(line for line in lines if "Coin's final damage" in line)
        gate = {"any": [_fact("skill_physical_type", "pierce"), _fact("skill_sin_affinity", "pride")]}
        yield _supported_clause("additional_damage", "on_hit", source, line, recipient="target", unit="hp", affinity="pride",
                                based_on_sum=({"fact": "stack", "multiplier": 2}, {"fact": "coin_final_damage", "divisor": 20}),
                                condition_tree=gate, inputs=("stack", "coin_final_damage", "skill_physical_type", "skill_sin_affinity"),
                                blocked_fields=["additional_damage_rounding"])
        line = next(line for line in lines if line.startswith("Pierce Skills and Pride Skills"))
        yield _supported_clause("modify_damage", "attack_hit", source, line, recipient="bearer", unit="percent",
                                delivery_scope="outgoing", based_on="stack", arithmetic={"multiplier": 5},
                                condition_tree=gate, inputs=("stack", "skill_physical_type", "skill_sin_affinity"),
                                blocked_fields=["damage_modifier_layer", "pierce_pride_overlap"])
    if tag == "DawnTeam":
        yield _supported_clause("heal", "turn_start", source, lines[2], recipient="bearer", unit="sp", amount=5,
                                condition_tree=_fact("stack", 3), inputs=("stack",), blocked_fields=["expiry_vs_turn_start_heal"])
    if tag == "NightPathfinding":
        for above_floor in (True, False):
            yield _supported_clause("generate" if above_floor else "expire", "turn_end", source, lines[4],
                                    mechanic_id=key, recipient="bearer", unit="value", amount=1 if above_floor else None,
                                    at="next_turn" if above_floor else None, condition_tree=_fact("current_sp", -25, "gt" if above_floor else "le"),
                                    inputs=("current_sp",), blocked_fields=["sp_cost_relative_to_dullahan_loss_check"])
        yield _supported_clause("lose", "turn_end", source, lines[5], based_on="coffin_value", unit="sp", recipient="bearer",
                                arithmetic={"multiplier": -1, "offset": 30, "divisor": 2}, minimum_amount=10,
                                condition_tree=_fact("has_dullahan", True), inputs=("coffin_value", "has_dullahan"),
                                blocked_fields=["sp_loss_rounding_and_order"])
    if tag in {"HeishouDeathCount", "EagleClawWoundAlly", "BlackCloudBlade", "BlackCloud", "DragonLance"}:
        prefix, event, action, amount, param, mechanic, axis, gates = {
            "HeishouDeathCount": ("Gain 1 Attack Power Up at 3+", "status_amount_query", "generate", 1, None,
                                  "status:Enhancement", "count", [_fact("stack", 3, "ge")]),
            "EagleClawWoundAlly": ("Turn End: At 5+ Stack, lose 5 SP", "turn_end", "lose", 5, None, None, "sp", [_fact("stack", 5, "ge")]),
            "BlackCloudBlade": ("Gain 1 Slash Power", "skill_roll", "modify_stat", 1, "final_power", None, "power",
                                [_fact("skill_physical_type", "slash")]),
            "BlackCloud": ("On Clash Lose: gain Final Power", "clash_lose", "modify_stat", 3, "final_power", None, "power",
                           [_fact("is_base_attack_skill", True)]),
            "DragonLance": ("Turn Start: at 3+ Stack", "turn_start", "generate", 1, None,
                            "status:CondensedBlood", "stack", [_fact("stack", 3, "ge"), _fact("tarnished_blood_granted_this_encounter", False)]),
        }[tag]
        line = next(line for line in lines if line.startswith(prefix))
        yield _supported_clause(action, event, source, line, recipient="bearer", amount=amount, parameter=param, mechanic_id=mechanic,
                                unit=axis, condition_tree={"all": gates}, inputs=tuple(gate["fact"] for gate in gates),
                                **({"limit": 1, "limit_period": "encounter"} if tag == "DragonLance" else {}),
                                blocked_fields=["attack_power_up_refresh_timing"] if tag == "HeishouDeathCount" else [])
    if tag == "DefensiveStance":
        yield _supported_clause("generate", "status_applied", source, lines[5], mechanic_id="status:DefenseUp", unit="potency",
                                amount=5, recipient="bearer", at="next_turn", covered_clauses=[lines[3]])
        yield _supported_clause("prevent_stagger", "stagger_check", source, lines[-1], recipient="bearer",
                                condition_tree={"all": [_fact("defensive_stance_next_turn_effects_active", True), _fact("stagger_cause", "damage")]},
                                inputs=("defensive_stance_next_turn_effects_active", "stagger_cause"))
    if tag == "TiedRopeHonglu":
        yield _project_damage_modifier(source, lines[2], "incoming", amount=10, gates=(_fact("damage_affinity", "pride"),))
        yield _supported_clause("decrease", "turn_end", source, lines[-1], recipient="bearer", amount=1, unit="stack", mechanic_id=key,
                                condition_tree=_fact("inflicter_hit_bearer_this_turn", False), inputs=("inflicter_hit_bearer_this_turn",))
    if tag == "DespairKnightEGOProtect":
        line = next(line for line in lines if "take -30% damage" in line)
        yield _project_damage_modifier(source, line, "incoming", amount=-30, gates=(_fact("is_staggered", True),))
        line = next(line for line in lines if line.startswith("If this unit is defeated by an enemy"))
        yield _project_steps(source, "bearer_defeated", [line], [
            {"action": "apply", "mechanic_id": "status:Vulnerable", "unit": "count", "amount": 2, "at": "next_turn", "recipient": "attacker"},
            {"action": "generate", "mechanic_id": "status:Enhancement", "unit": "count", "amount": 2, "at": "next_turn", "recipient": "inflicter"},
            {"action": "generate", "mechanic_id": "status:AttackDmgUp", "unit": "count", "amount": 3, "at": "next_turn", "recipient": "inflicter"},
        ], condition_tree={"all": [_fact("defeated_by_enemy", True), _fact("knights_protection_activations_this_turn", 0)]},
                             limit=1, limit_period="turn", inputs=("defeated_by_enemy", "knights_protection_activations_this_turn"),
                             blocked_fields=["activation_counter_owner_for_multiple_protected_units"])
    if tag == "FaubismMaskMeursault":
        yield _project_damage_modifier(source, lines[0], "outgoing", based_on="target_mauled_color_total",
                                       arithmetic={"floor_divisor": 3, "group_amount": 5}, maximum_amount=15,
                                       inputs=("target_mauled_color_total",))
    if tag == "CondensedBlood":
        line = next(line for line in lines if line.startswith("Turn End: take 20%"))
        yield _supported_clause("status_damage", "turn_end", source, line, based_on="max_hp", recipient="bearer", unit="hp",
                                arithmetic={"multiplier_formula": {"based_on": "stack", "multiplier": 1}, "divisor": 5},
                                inputs=("max_hp", "stack"), prevents_stagger=True, blocked_fields=["hp_damage_rounding"])
    if tag == "YesdragonSelf":
        gain = next(line for line in lines if line == "Gain 1 Stack at Turn End or when hit")
        for event in ("turn_end", "hit_received"):
            yield _supported_clause("generate", event, source, gain, mechanic_id=key, amount=1, unit="stack",
                                    maximum=20, recipient="bearer")
        defeat = next(line for line in lines if line.startswith("If the unit that has this effect dies"))
        enemies = {"scope": "enemy", "bearer": "exclude"}
        yield _project_steps(source, "bearer_defeated", [defeat], [
            {"action": "status_damage", "based_on": "stack", "unit": "hp", "affinity": "gluttony",
             "recipient": "all_enemies", "recipient_selection": enemies},
            {"action": "apply", "amount": 5, "mechanic_id": "status:Burst", "unit": "potency",
             "recipient": "all_enemies", "recipient_selection": enemies},
        ], inputs=("stack", "bearer_id", "recipient_pool"),
                             supporting_source={"url": "https://limbusdeck.com/ko/status-dictionary", "section": "매화침[埋花針]"},
                             blocked_fields=["focused_encounter_enemy_part_scope"])
    if tag == "ChickenStance":
        line = next(line for line in lines if line.startswith("If this unit's SP is at max"))
        yield _project_steps(source, "chicken_stance_heal_activated", [line], [
            {"action": "generate", "mechanic_id": target, "unit": unit, "amount": 1, "recipient": "bearer", "at": "next_turn"}
            for target, unit in (("status:AttackUp", "potency"), ("status:Agility", "count"))
        ], condition_tree=_fact("sp_at_max_at_activation", True), inputs=("sp_at_max_at_activation",),
                             blocked_fields=["max_sp_check_relative_to_heal"])
    if tag == "DelusionGregBigBird":
        for value, amount in (("low_morale", 2), ("panic", 4)):
            line = next(line for line in lines if line.startswith(("Low Morale" if value == "low_morale" else "Panic") + ":"))
            yield _project_steps(source, "turn_end", [line], [
                {"action": "generate", "mechanic_id": "status:Binding", "unit": "count", "amount": 1, "recipient": "bearer", "at": "next_turn"},
                {"action": "generate", "mechanic_id": "status:AttackDown", "unit": "potency", "amount": amount,
                 "recipient": "bearer", "at": "next_turn"},
            ], condition_tree={"all": [_fact("panic_type", "dazzle"), _fact("morale_state", value)]},
                                 inputs=("panic_type", "morale_state"))
    if tag == "SelfChargeAlly":
        line = next(line for line in lines if line.startswith("This unit's HP cannot drop below 1"))
        yield _supported_clause("prevent_hp_below_floor", "hp_loss_check", source, line, recipient="bearer",
                                unit="hp", amount=1, parameter="minimum_hp", condition_tree=_fact("status_active", True),
                                inputs=("status_active",))
    if tag == "RyoshuEGOPF":
        line = next(line for line in lines if "HP damage dealt by" in line)
        yield _supported_clause("generate", "skill_hp_damage_resolved", source, line, mechanic_id=key, unit="stack",
                                based_on="resolved_hp_damage_dealt", maximum=999, recipient="bearer",
                                condition_tree=_fact("skill_is_ryoshu_own_skill", True),
                                inputs=("resolved_hp_damage_dealt", "skill_is_ryoshu_own_skill"))
    if tag == "GlowingLantern":
        gates = [_fact("bearer_current_hp_percent", 50, "lt"), _fact("attacker_rupture_potency", 15, "lt"),
                 _fact("lantern_applications_this_attacker_skill", 3, "lt")]
        yield _supported_clause("amplify_status_application", "hit_received", source, lines[4], mechanic_id="status:Burst",
                                unit="potency", amount=1, recipient="attacker", condition_tree={"all": gates},
                                inputs=tuple(gate["fact"] for gate in gates), limit=3, limit_period="attacker_skill",
                                requires_additional_application=True,
                                supporting_source={"url": "https://limbusdeck.com/ko/status-dictionary", "section": "미끼 요정"})


def _reviewed_quantitative_projections(record, dictionary):
    tag, source, lines, key = record["source_key"], record["source"], record.get("clauses", ()), record["mechanic_id"]
    if tag in {"Paralysis", "SuperCoin"}:
        paralysis = tag == "Paralysis"
        action = "override_coin_power" if paralysis else "set_coin_power"
        yield _supported_clause(action, "coin_flip" if paralysis else "clash_lose",
                                source, lines[0] if paralysis else lines[-1], recipient="coin", unit="power",
                                coin_power_override=True, coins_per_count=1 if paralysis else None,
                                condition_tree=_fact("paralyzed" if paralysis else "cracked", True),
                                inputs=("signed_power", "cracked", "paralyzed"),
                                amount=0 if paralysis else 1, supersedes_action=action,
                                blocked_fields=["coin_override_precedence_and_consumption_order"])
    if tag == "BulletLament":
        axes = {"fact": "lament_ammo", "axis": "amount", "mechanic_ids": ["potency", "count"]}
        yield _supported_clause("read_stock_total", "resource_lookup", source, lines[1], based_on_status_axis_sum=axes,
                                recipient="bearer", unit="round", maximum=20, inputs=("lament_ammo",),
                                blocked_fields=["capacity_overrides_from_component"])
        yield _supported_clause("choose_spend_axis", "shot", source, lines[3], recipient="bearer", random=True,
                                choice_options=["potency", "count"], inputs=("resolved_spend_axis",),
                                choice_fact="resolved_spend_axis", blocked_fields=["axis_probabilities_and_shortfall_behavior"])
    if tag in {"LegStrengthHorseYisang", "Cianjing", "SeniorCianjing", "DragonLance"}:
        if tag == "LegStrengthHorseYisang":
            yield _project_steps(source, "turn_end", [lines[1]], [
                {"action": "generate", "mechanic_id": "status:Agility", "unit": "count", "amount": 2, "recipient": "bearer", "at": "next_turn"},
                {"action": "modify_stat", "parameter": "aggro", "based_on": "stack", "arithmetic": {"multiplier": 2},
                 "recipient": "bearer", "at": "next_turn"},
            ], inputs=("stack",), blocked_fields=["generated_haste_axis_and_aggro_slot"])
        else:
            line = next(line for line in lines if "Offense Level Up and" in line and line.startswith("Turn Start"))
            amount = 1 if tag == "Cianjing" else 2
            fields = {"based_on": "stack", "arithmetic": {"multiplier": amount}} if tag == "DragonLance" else {"amount": amount}
            yield _project_steps(source, "turn_start", [line], [
                {"action": "generate", "recipient": "bearer", "unit": "potency", "mechanic_id": mechanic, **fields}
                for mechanic in ("status:AttackUp", "status:DefenseDown" if tag == "DragonLance" else "status:DefenseUp")
            ], inputs=("stack",) if tag == "DragonLance" else ())
    if tag in {"IrritationAlly", "HugeIrritationAlly", "SilverOpportunity", "Shin_IndexFingerYisang", "Blandishment_Shin"}:
        line = next(line for line in lines if "% damage" in line)
        fields = {"based_on_difference": ("bearer_speed", "target_speed"), "inputs": ("bearer_speed", "target_speed")}
        if tag == "Shin_IndexFingerYisang":
            fields.update(based_on_difference=("bearer_sp", "target_sp_for_damage_rule"),
                          condition_tree=_fact("bearer_sp", "target_sp_for_damage_rule", "gt_fact"),
                          arithmetic={"floor_divisor": 3}, maximum_amount=15,
                          inputs=("bearer_sp", "target_sp_for_damage_rule"),
                          effect_scope="non_sp_target_uses_zero_sp")
        elif tag == "Blandishment_Shin":
            fields = {"based_on": "bearer_missing_hp_percent", "arithmetic": {"divisor": 2}, "maximum_amount": 40,
                      "condition_tree": _fact("is_base_skill", True), "inputs": ("bearer_missing_hp_percent", "is_base_skill")}
        elif tag == "SilverOpportunity":
            fields = {"amount": 20, "condition_tree": {"all": [_fact("is_base_attack_skill", True),
                                       _fact("bearer_speed", "target_speed", "gt_fact")]},
                      "inputs": ("bearer_speed", "target_speed", "is_base_attack_skill")}
        else:
            rate = 2.5 if tag == "IrritationAlly" else 5
            fields.update(arithmetic={"multiplier": rate}, maximum_amount=rate * 8,
                          condition_tree={"difference_at_least": {"facts": fields["based_on_difference"], "amount": 3}})
        yield _supported_clause("modify_damage", "attack_hit", source, line, unit="percent", recipient="bearer",
                                delivery_scope="outgoing", blocked_fields=["damage_modifier_layer"], **fields)


def _remaining_direct_projections(record, dictionary):
    covered = {rule.get("source_text") for rule in record["rules"] if rule.get("clause_complete")}
    covered.update(clause for rule in record["rules"] for clause in rule.get("covered_clauses", ()))
    source, identifier = record["source"], record["mechanic_id"]
    lines = record.get("clauses", ())
    if any(_SOURCE_SECTION.search(line) for line in lines):
        return
    for line in lines:
        if line in covered:
            continue
        if match := _POISE_AXIS_PAIR.fullmatch(line):
            event, potency, count, delivery, cap = match.groups()
            activation = {"condition_tree": _fact("source_activations_in_period", int(cap), "lt"),
                          "inputs": ("source_activations_in_period",), "limit": int(cap), "limit_period": "turn"} if cap else {}
            yield _project_steps(source, _event_label(event), [line], [
                {"action": "generate", "mechanic_id": "status:Breath", "unit": axis, "amount": int(amount),
                 "recipient": "bearer", "at": "next_turn" if delivery else None}
                for axis, amount in (("potency", potency), ("count", count))
            ], **activation)
        elif (match := _BASE_APPLICATION_MODIFIER.fullmatch(line)) or (suffix := _BASE_APPLICATION_SUFFIX.fullmatch(line)):
            if match:
                threshold, amount, first, second, axis, second_axis = match.groups()
                if line.casefold().startswith("this unit inflicts") and not line.rstrip(".").casefold().endswith("with its base skills"):
                    continue
            else:
                amount, first, second, axis = suffix.groups()
                threshold, second_axis = None, None
            for label in filter(None, (first, second)):
                target = dictionary.resolve(label)
                if not target or target["kind"] != "status":
                    continue
                for unit in filter(None, (axis, second_axis)):
                    target_id = target["mechanic_id"]
                    gates = [_fact("from_bearer_base_skill", True), *_application_gate(target_id, unit.lower())]
                    if threshold:
                        gates.append(_fact("stack", int(threshold), "ge"))
                    yield _supported_clause("amplify_status_application", "status_application", source, line, amount=int(amount),
                                            unit=unit.lower(), mechanic_id=target_id, recipient="target", condition_tree={"all": gates},
                                            requires_same_target=True, requires_additional_application=True,
                                            inputs=tuple(dict.fromkeys([*(gate["fact"] for gate in gates), "hit_target_id"])))
        elif match := _GROUPED_BEARER_GAIN.fullmatch(line):
            event, amount, label, axis, group, once = match.groups()
            target = dictionary.resolve(label)
            if target and target["kind"] == "status":
                flags = [_fact("stack", int(group), "ge")]
                if once:
                    flags.append(_fact("source_activations_in_period", 1, "lt"))
                yield _supported_clause("generate", "hit_received" if event.casefold() == "when hit" else _event_label(event),
                                        source, line, unit=axis.lower(), mechanic_id=target["mechanic_id"], recipient="bearer",
                                        based_on="stack", arithmetic={"floor_divisor": int(group), "group_amount": int(amount)},
                                        limit=1 if once else None, limit_period="turn" if once else None,
                                        condition_tree={"all": flags}, inputs=tuple(gate["fact"] for gate in flags))
        elif match := _GROUPED_STATUS_DEBUFF.fullmatch(line):
            amount, stat, group, label, axis, cap = match.groups()
            target = dictionary.resolve(label)
            if target and target["kind"] == "status":
                stock_axis = f"bearer_{label.lower()}_{axis.lower()}"
                cap_fields = {"maximum_amount": int(cap)} if cap else {}
                yield _supported_clause("modify_stat", "stat_check" if stat.endswith("Level") else "skill_roll", source, line,
                                        recipient="bearer", parameter=_event_label(stat), mechanic_id=target["mechanic_id"],
                                        based_on=stock_axis, arithmetic={"floor_divisor": int(group), "group_amount": int(amount)},
                                        direction="decrease", inputs=(stock_axis,), **cap_fields)
        elif match := _GROUPED_STATUS_DAMAGE.fullmatch(line):
            rate, group, label, axis, cap = match.groups()
            stock_axis = f"bearer_{label.lower()}_{axis.lower()}"
            yield _supported_clause("modify_damage", "attack_hit", source, line, recipient="bearer", unit="percent", delivery_scope="outgoing",
                                    based_on=stock_axis, arithmetic={"floor_divisor": int(group), "group_amount": int(rate)},
                                    maximum_amount=int(cap), inputs=(stock_axis,), blocked_fields=["damage_modifier_layer"])
        elif match := _ROUNDED_STATUS_GAIN.fullmatch(line):
            event, source_axis, group, label, axis = match.groups()
            target = dictionary.resolve(label)
            if target and target["kind"] == "status":
                yield _supported_clause("generate", _event_label(event), source, line, recipient="bearer", mechanic_id=target["mechanic_id"],
                                        unit=axis.lower(), based_on=source_axis.lower(), arithmetic={"floor_divisor": int(group)}, inputs=(source_axis.lower(),))
        elif match := _DIRECT_EVENT.fullmatch(line):
            event, verb, amount, label, delivery, cap, period = match.groups()
            base_attack = event.casefold() == "on base attack skill use"
            event = {"on critical hit": "on_crit", "when hit": "hit_received", "on skill use": "on_use",
                     "on base attack skill use": "on_use"}.get(event.casefold(), _event_label(event))
            gates = [_fact("is_base_attack_skill", True)] if base_attack else []
            if cap:
                gates.append(_fact("source_activations_in_period", int(cap), "lt"))
            fields = {"condition_tree": {"all": gates}, "inputs": tuple(gate["fact"] for gate in gates)} if gates else {}
            if cap:
                fields.update(limit=int(cap), limit_period=period.lower())
            if verb.lower() == "heal" and label.upper() in {"SP", "HP"}:
                yield _supported_clause("heal", event, source, line, amount=int(amount), unit=label.lower(), recipient="bearer", **fields)
                continue
            explicit = re.fullmatch(r"(.+?) (Count|Potency|Stack|Value)", label, re.I)
            target = dictionary.resolve(explicit[1] if explicit else label)
            if target and target["kind"] == "status":
                axis = explicit[2].lower() if explicit else target["units"][0] if len(target["units"]) == 1 else None
                yield _supported_clause("grant_status" if verb.lower() == "gain" else "apply", event, source, line,
                                        amount=int(amount), unit=axis, mechanic_id=target["mechanic_id"],
                                        recipient="bearer" if verb.lower() == "gain" else "target", at="next_turn" if delivery else None,
                                        blocked_fields=[] if axis else ["generated_status_axis"], **fields)
        elif match := _DIRECT_STAT.fullmatch(line):
            parameter = match[3].lower().replace(" ", "_")
            event = "skill_roll" if parameter.endswith("power") else "stat_check"
            yield _supported_clause("modify_stat", event, source, line, parameter=parameter, recipient="bearer",
                                    amount=int(match[2]) * (1 if match[1] == "Gain" else -1))
        elif match := _MAX_HP_SHIELD.fullmatch(line):
            raw = match[1]
            numerator, divisor = (int(raw), 100) if "." not in raw else (int(raw.replace(".", "")), 100 * 10 ** len(raw.split(".")[1]))
            yield _supported_clause("grant_status", "turn_start", source, line, based_on="max_hp", unit="hp",
                                    mechanic_id="combat:shield", recipient="bearer", amount_basis="unrounded_formula",
                                    arithmetic={"multiplier": numerator, "divisor": divisor}, inputs=("max_hp",),
                                    blocked_fields=["shield_rounding"])
        elif match := _NAMED_AMMO_EXCEPTION.fullmatch(line):
            exception = {"all": [_fact("source_is_ego_skill", True), _fact("source_ego_name", match[1])]}
            yield _supported_clause("prevent_external_resource_change", "resource_gain_attempt", source, line, mechanic_id=identifier,
                                    recipient="bearer", condition_tree={"all": [_fact("is_external_resource_change", True), {"not": exception}]},
                                    inputs=("is_external_resource_change", "source_is_ego_skill", "source_ego_name"))
        elif line == "This Ammo's count cannot be gained or lost due to external effects":
            yield _supported_clause("prevent_external_stock_change", "ammo_stock_change_check", source, line, mechanic_id=identifier,
                                    recipient="bearer", unit="count", condition_tree={"all": [_fact("external_effect", True),
                                    _fact("changed_pool_id", identifier)]}, inputs=("external_effect", "changed_pool_id"))
        elif line == "This effect is not cumulative; inflicting it will replace the current value with the inflicted value":
            yield _supported_clause("replace_stock", "same_status_reapplied", source, line, mechanic_id=identifier,
                                    based_on="incoming_effect_value", recipient="bearer", inputs=("incoming_effect_value",),
                                    blocked_fields=["replacement_axis"] if len(record["units"]) != 1 else [],
                                    unit=record["units"][0] if len(record["units"]) == 1 else None)


def enrich_glossary_combat(record, dictionary):
    additions = list(_glossary_rules(record, dictionary))
    if record["source_key"] in {"AttackDmgUp", "AttackDmgDown", "Vulnerable", "Protection"} and record.get("clauses"):
        line = record["clauses"][0]
        match = re.search(r"\(Max (\d+)\)$", line)
        rule = next(rule for rule in record["rules"] if rule["action"] == "modify")
        rule.update(source=record["source"], source_text=line, max_count=int(match[1]) if match else None,
                    percent_per_count=None, damage_layer="dynamic" if record["source_key"] in {"Vulnerable", "Protection"} else None,
                    layer_source=_DAMAGE if record["source_key"] in {"Vulnerable", "Protection"} else None)
        record["remaining"] = sorted({*record["remaining"], "percent_per_count_from_applicable_source"})
    if additions:
        if record["source_key"] == "SuperCoin":
            cracked_power = next(rule for rule in record["rules"] if rule["action"] == "set_coin_power")
            cracked_power.update(source=record["source"], runtime_inputs=["signed_power", "cracked", "paralyzed"],
                                 implementation="src.mechanics.combat_rules.effective_coin_power", programmatic_support="executable_scope")
            record["rules"][-1:-1] = additions
        else:
            record["rules"].extend(additions)
        record["readiness"] = "partial"
        if record["source_rule_status"] == "described":
            record["source_rule_status"] = "structured_from_text"
        record["remaining"] = sorted((set(record["remaining"]) - {"structured_behavior"}) |
                                     {"unreviewed_remaining_clauses_exceptions_and_order"})
        for rule in additions:
            if rule.get("based_on") in {"count", "stack"}:
                record["units"] = sorted({*record["units"], rule["based_on"]})
    material = list(_material_glossary_rules(record, dictionary))
    if material:
        replacements = {(rule["supersedes_action"], rule["source_text"]) for rule in material if rule.get("supersedes_action")}
        if replacements:
            record["rules"] = [rule for rule in record["rules"] if (rule["action"], rule.get("source_text")) not in replacements]
            material = [rule for rule in material if rule.pop("supersedes_action", None)
                        or (rule["action"], rule.get("source_text")) not in replacements]
        for rule in material:
            previous = next((item for item in record["rules"] if item["action"] == "trigger_follow_up"), None) if rule["action"] == "trigger_follow_up" else None
            if previous is not None:
                previous.update(rule)
            else:
                record["rules"].append(rule)
        record["readiness"] = "partial"
        if record["source_rule_status"] == "described":
            record["source_rule_status"] = "structured_from_text"
        axes = {rule.get("based_on") for rule in material} & {"count", "potency", "stack", "value"}
        record["units"] = sorted({*record["units"], *axes})
    record["rules"].extend(_remaining_direct_projections(record, dictionary))
    numeric = [*_reviewed_quantitative_projections(record, dictionary), *_status_amount_sequences(record),
               *_damage_and_resource_amounts(record), *_scoped_quantitative_projections(record),
               *_numeric_glossary_projections(record)]
    superseded = set()
    for rule in numeric:
        superseded.update((action, rule["source_text"]) for action in rule.pop("supersedes_actions", ()))
        if action := rule.pop("supersedes_action", None):
            superseded.add((action, rule["source_text"]))
    if superseded:
        record["rules"] = [rule for rule in record["rules"] if (rule["action"], rule.get("source_text")) not in superseded]
    record["rules"].extend(numeric)
    if any(rule.get("damage_layer") == "dynamic" and rule.get("supporting_source", {}).get("basis") == "game_description_transcription"
           for rule in numeric):
        record["remaining"] = [gap for gap in record["remaining"] if gap != "percent_per_count_from_applicable_source"]
    for rule in record["rules"]:
        if rule["action"] == "expire" and _EXPIRES.fullmatch(rule.get("source_text") or ""):
            rule.update(_supported_clause("expire", rule["event"], record["source"], rule["source_text"], recipient="bearer"))
    if record["kind"] == "status":
        families = set(record["families"])
        if any(rule.get("parameter") in {"base_power", "coin_power", "final_power", "clash_power"} for rule in record["rules"]):
            families.add("power_modifier")
        if any(rule["action"] in {"modify_damage", "modify_outgoing_damage"} or
               rule.get("parameter") in {"incoming_skill_damage", "outgoing_skill_damage"} for rule in record["rules"]):
            families.add("damage_modifier")
        if any(((rule.get("mechanic_id") or "").startswith("status:") and rule["mechanic_id"] != record["mechanic_id"])
               or (rule.get("output_id") or "").startswith("status:") for rule in record["rules"]):
            families.add("mechanic_interaction")
        record["families"] = sorted(families)
    _definition_profile(record)


def extend_combat_registry(dictionary):
    """Fill existing IDs and register combat concepts whose scope has a source."""
    records = dictionary.records
    events = {f"event_{key}": (label, None, ["source_context_for_condition_check_and_simultaneous_event_order"], [
        _rule("identify_trigger_phase", key, source=_TEAM_RULES, phase=phase, event_scope=scope,
              scope="source_trigger_label", purpose="event_definition_for_component_condition", runtime_occurrence=None),
    ]) for key, (label, scope, phase) in _EVENT_SCOPES.items()}
    general = {**_GENERAL_MODELS, **events}
    for key in sorted(_COMBAT_MODELS.keys() | _LIMITED_MODELS.keys() | general.keys()):
        identifier = f"combat:{key}"
        if key in _COMBAT_MODELS or key in general:
            name, unit, gaps, rules = (_COMBAT_MODELS | general)[key]
            supporting = None
        else:
            name, unit, supporting_id, action, gaps = _LIMITED_MODELS[key]
            supporting = records.get(supporting_id)
            rules = []
            if action and supporting:
                rules = [_rule(action, None, source=supporting["source"], source_text=supporting["source_text"],
                               scope="linked_example", inputs=("selected_targets",) if key == "attack_weight" else ())]
            if key in _EXECUTION_MODELS:
                rules.append(_EXECUTION_MODELS[key])
        if identifier not in records:
            records[identifier] = {"mechanic_id": identifier, "name": name, "aliases": [], "kind": "combat",
                                   "source_key": None, "source": rules[0]["source"] if rules else {},
                                   "source_text": None, "icon_url": None, "units": [], "rules": [], "limits": [],
                                   "related": [supporting["mechanic_id"]] if supporting else [], "explanation": None,
                                   "families": ["combat_rule"], "independent_verification": "unknown",
                                   "battle_observation": "unknown"}
            if key in events:
                records[identifier]["families"].append("combat_event_or_condition")
            dictionary.names[name.casefold()].add(identifier)
        record = records[identifier]
        families = (set(record["families"]) - {"derived_status", "unique_effect", "faction_effect"}) | {"combat_rule"}
        if key in _GENERAL_MODELS:
            family = "resource" if key.startswith("sin_") or key == "ego_cost" else (
                "mechanic_interaction" if key == "negative_status_effects" else "passive_or_equipment"
            )
            families.add(family)
        record["families"] = sorted(families)
        record["units"] = [unit] if unit else []
        record["rules"].extend(deepcopy(rules))
        record["remaining"] = list(gaps)
        record["readiness"] = "partial" if record["rules"] else "text_only" if record["source_text"] else "insufficient_description"
        record["source_rule_status"] = "registry_model" if record["rules"] else "described"
    for record in records.values():
        enrich_glossary_combat(record, dictionary)
