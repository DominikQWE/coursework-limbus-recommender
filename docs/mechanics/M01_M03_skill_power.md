# M01?M03: Skill Power and Coins

Status: PARTIALLY VERIFIED
Date: 2026-11-17

## M01: Base Power

Initial power of a skill before coin modifiers.

Required field:
- skill_N_base_power

Data availability must be checked before calculation.

## M02: Coin Power and Coin Count

Coin Count describes the number of skill coins.

Coin Power describes the power change associated
with a coin outcome.

Positive and negative coin powers must be preserved.

Required fields:
- skill_N_coin_power
- skill_N_coin_count

## Basic conditional model

Under simplified conditions:

P = B + sum(H_i * C_i)

Where:
- P = power after applying coin results
- B = Base Power
- H_i = 1 for Heads, otherwise 0
- C_i = signed Coin Power of coin i

This is NOT a complete damage or clash formula.

## Conditions and limitations

- No additional power modifiers.
- No coin reuse or replacement.
- No special coin effects.
- Each coin outcome is specified.
- Uniform coin power is assumed only when
  the source confirms it.
- Actual damage requires additional mechanics.
- Sanity probability must be specified separately.

## Sources to verify against game client

1. https://limbuscompany.wiki.gg/wiki/Skills
2. https://limbuscompany.wiki.gg/wiki/Battles
3. https://www.prydwen.gg/limbus-company/guides/combat-mechanics

Current provenance:
Community documentation checked at overview level.
Exact formulas and edge cases still require
verification against in-game examples.

## Data quality rules

- UNKNOWN_FROM_SOURCE remains unknown.
- Missing Base Power must not become zero.
- Do not infer Base Power from Coin Power.
- Do not derive damage from power alone.
- Preserve source URL and verification status.

## Next milestone

Collect and verify missing Base Power values.
Confirm special cases and individual coin behavior.
Create independently verified test examples.
