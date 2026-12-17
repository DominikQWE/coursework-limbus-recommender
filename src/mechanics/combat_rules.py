"""Deterministic rules for explicit combat inputs, without encounter state."""

from fractions import Fraction


def nominal_all_heads(base_power, coin_power, coin_count):
    """Nominal value displayed by the import source, including signed coins."""
    return None if None in (base_power, coin_power, coin_count) else base_power + coin_power * coin_count


def skill_level(unit_level, offset):
    return None if None in (unit_level, offset) else unit_level + offset


def clash_level_bonus(own_offense, opposing_offense):
    if None in (own_offense, opposing_offense):
        return None
    return max(0, own_offense - opposing_offense) // 3


def heads_probability(sp):
    """Ordinary SP-controlled flips with no explicit chance override."""
    return Fraction(50 + sp, 100) if type(sp) is int and -45 <= sp <= 45 else None


def skill_power(base_power, coins, *, base_delta, final_delta, phase, clash_delta=None,
                own_offense=None, opposing_offense=None):
    """Compute one known roll. Coins are ordered (Heads/Tails bool, effective signed power) pairs.

    In attack phase supply the prefix through the hitting coin. The caller resolves
    coin selection, active modifiers, overrides and any reuses before calculating.
    """
    if phase not in {"attack", "clash"}:
        raise ValueError("phase must be attack or clash")
    if None in (base_power, base_delta, final_delta, coins) or not coins:
        return None
    rolled = base_power + base_delta + final_delta
    for heads, power in coins:
        if type(heads) is not bool or (heads and power is None):
            return None
        if heads:
            rolled += power
    if phase == "attack":
        return max(0, rolled)
    bonus = clash_level_bonus(own_offense, opposing_offense)
    if clash_delta is None or bonus is None:
        return None
    extra = clash_delta + bonus
    # The order of the floor and a positive clash-only adjustment is unresolved.
    if (rolled < 0 < extra) or (rolled + clash_delta < 0 < bonus) or (rolled + bonus < 0 < clash_delta):
        return None
    return max(0, rolled + extra)


def effective_coin_power(signed_power, *, cracked, paralyzed):
    """Resolve isolated source-backed overrides when actual coin state is known."""
    if type(cracked) is not bool or type(paralyzed) is not bool or cracked and paralyzed:
        return None
    if cracked:
        return 1
    if paralyzed:
        return 0
    return signed_power


def clash_coin_outcome(coin_kind, round_outcome):
    """Outcome for a coin explicitly selected for loss, or for a tied round."""
    if round_outcome == "tie":
        return "reroll_without_loss"
    if round_outcome != "loss":
        return None
    return {"ordinary": "remove_selected_coin", "unbreakable": "retain_selected_coin"}.get(coin_kind)


def damage_level_term(offense, defense):
    if None in (offense, defense):
        return None
    difference = offense - defense
    return Fraction(difference, abs(difference) + 25)


def resistance_term(multiplier):
    """Static contribution of one resistance in the documented normal-hit model."""
    if multiplier is None:
        return None
    multiplier = Fraction(str(multiplier))
    if multiplier < 0:
        return Fraction(-1, 2)
    return (multiplier - 1) / (2 if multiplier < 1 else 1)


def critical_damage_term(critical_hit):
    return Fraction(1, 5) if critical_hit is True else Fraction(0) if critical_hit is False else None


def poise_critical_probability(potency):
    """Ordinary contribution in the supported range, before special overrides."""
    return Fraction(potency, 20) if type(potency) is int and 0 <= potency <= 20 else None


def normal_coin_damage(attack_power, *, offense, defense, physical_resistance, sin_resistance,
                       critical_hit, other_static, dynamic, staggered):
    """Unrounded product for an ordinary hit against a known nonstaggered target.

    Static and dynamic inputs are fractions (e.g. Fraction(1, 10) is +10%).
    Supply explicit zero for no modifiers. HP loss and extra damage are separate.
    """
    if staggered is not False or None in (attack_power, other_static, dynamic):
        return None
    terms = (damage_level_term(offense, defense), resistance_term(physical_resistance),
             resistance_term(sin_resistance), critical_damage_term(critical_hit))
    if None in terms:
        return None
    static_multiplier = max(0, 1 + sum(terms) + Fraction(str(other_static)))
    return attack_power * static_multiplier * (1 + Fraction(str(dynamic)))
