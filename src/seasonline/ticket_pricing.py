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

__all__ = ("PricePoint", "demand_at", "optimal_price", "revenue_curve")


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
