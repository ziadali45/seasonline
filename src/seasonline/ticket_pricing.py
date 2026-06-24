"""Ticket pricing against declared demand elasticity.

Demand at a price is declared as a reference point -- seats sold at
a reference price -- plus a constant elasticity in basis points
(-8000 means a 10% price rise cuts demand 8%).  Revenue is exact
integer cents; the optimiser scans a declared price ladder and
names the revenue-maximising rung, never interpolating a price the
club did not declare.  Capacity caps sales: demand above capacity
is named as turned away, not silently sold.
"""

from __future__ import annotations

import math
from itertools import pairwise
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("PricePoint", "demand_at", "dynamic_price", "group_price",
           "optimal_price", "revenue_curve", "season_ticket_breakeven")


class PricePoint(NamedTuple):
    """One ladder rung: price, seats sold, turned away, revenue."""

    price_cents: int
    sold: int
    turned_away: int
    revenue_cents: int


def _check(reference_price: int, reference_demand: int,
           elasticity_bp: int, capacity: int) -> None:
    if reference_price <= 0:
        raise RefusalError("pricing_reference", "reference price must be positive")
    if reference_demand < 0:
        raise RefusalError("pricing_demand", "reference demand is negative")
    if not -30_000 <= elasticity_bp <= 0:
        raise RefusalError("pricing_elasticity", "elasticity outside -30000..0 bp")
    if capacity <= 0:
        raise RefusalError("pricing_capacity", "capacity must be positive")


def demand_at(price_cents: int, *, reference_price: int,
              reference_demand: int, elasticity_bp: int) -> int:
    """Seats demanded at ``price_cents``, rounded half-up."""
    _check(reference_price, reference_demand, elasticity_bp, 1)
    if price_cents <= 0:
        raise RefusalError("pricing_price", "price must be positive")
    ratio = price_cents / reference_price
    demand = reference_demand * ratio ** (elasticity_bp / 10_000)
    value: int = math.floor(demand + 0.5)
    return max(0, value)


def revenue_curve(ladder: tuple[int, ...], *, reference_price: int,
                  reference_demand: int, elasticity_bp: int,
                  capacity: int) -> tuple[PricePoint, ...]:
    """Every declared rung judged; ladder must rise strictly."""
    _check(reference_price, reference_demand, elasticity_bp, capacity)
    if not ladder:
        raise RefusalError("pricing_no_ladder", "no prices declared")
    if any(later <= earlier for earlier, later in pairwise(ladder)):
        raise RefusalError("pricing_ladder_order", "ladder must rise strictly")
    points = []
    for price in ladder:
        demand = demand_at(price, reference_price=reference_price,
                           reference_demand=reference_demand,
                           elasticity_bp=elasticity_bp)
        sold = min(demand, capacity)
        points.append(PricePoint(price, sold, demand - sold, sold * price))
    return tuple(points)


def optimal_price(ladder: tuple[int, ...], *, reference_price: int,
                  reference_demand: int, elasticity_bp: int,
                  capacity: int) -> PricePoint:
    """Revenue-maximising rung; the cheaper rung wins revenue ties."""
    curve = revenue_curve(ladder, reference_price=reference_price,
                          reference_demand=reference_demand,
                          elasticity_bp=elasticity_bp, capacity=capacity)
    return max(curve, key=lambda point: (point.revenue_cents, -point.price_cents))


def dynamic_price(base_price_cents: int, *, days_to_match: int,
                  sold_bp: int, floor_bp: int = 7_000,
                  ceiling_bp: int = 15_000) -> int:
    """Price scaled by scarcity and time, bounded by declared rails.

    Scarcity raises the price linearly with the share sold; the last
    week adds a declared urgency step.  The result is clamped to
    the floor/ceiling rails -- clamping here is the declared policy,
    named in the return contract, not a silent correction.
    """
    if base_price_cents <= 0:
        raise RefusalError("pricing_price", "base price must be positive")
    if days_to_match < 0:
        raise RefusalError("pricing_days", "days to match is negative")
    if not 0 <= sold_bp <= 10_000:
        raise RefusalError("pricing_sold_range", "sold_bp outside 0..10000")
    if not 0 < floor_bp <= 10_000 <= ceiling_bp:
        raise RefusalError("pricing_rails", "rails must bracket the base price")
    scale_bp = 10_000 + sold_bp // 2
    if days_to_match <= 7:
        scale_bp += 1_000
    if days_to_match == 0:
        scale_bp += 1_000
    bounded = max(floor_bp, min(ceiling_bp, scale_bp))
    return base_price_cents * bounded // 10_000


def group_price(price_cents: int, group_size: int, *,
                tiers: tuple[tuple[int, int], ...]) -> int:
    """Per-seat price after the best declared group tier.

    Tiers are (minimum size, discount basis points); the largest
    qualifying tier wins and tiers must be declared rising.
    """
    if price_cents <= 0 or group_size <= 0:
        raise RefusalError("pricing_group", "price and group size are positive")
    if any(later[0] <= earlier[0] for earlier, later in pairwise(tiers)):
        raise RefusalError("pricing_tier_order", "tiers must rise by size")
    discount = 0
    for minimum, tier_bp in tiers:
        if not 0 <= tier_bp <= 9_000:
            raise RefusalError("pricing_tier_range", "tier discount outside 0..9000")
        if group_size >= minimum:
            discount = max(discount, tier_bp)
    return price_cents * (10_000 - discount) // 10_000


def season_ticket_breakeven(season_price_cents: int, match_price_cents: int,
                            home_matches: int) -> dict[str, int]:
    """Matches a season ticket must attend to beat paying per match."""
    if season_price_cents <= 0 or match_price_cents <= 0 or home_matches <= 0:
        raise RefusalError("pricing_breakeven", "prices and matches are positive")
    needed = -(-season_price_cents // match_price_cents)
    return {"matches_needed": needed,
            "saving_at_full_cents": home_matches * match_price_cents
            - season_price_cents,
            "per_match_cents": season_price_cents // home_matches,
            "worth_it": int(needed <= home_matches)}
