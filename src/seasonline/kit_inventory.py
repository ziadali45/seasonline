"""Kit inventory planning by size, in integer units and cents.

Each size carries its own stock and weekly demand rate, because a
medium shirt running out is not covered by surplus extra-larges.
Lead-time demand and safety stock (a declared variability share
of lead-time demand) set the reorder point; the order quantity
is the economic order quantity from declared ordering and holding
costs, computed as the exact integer ceiling of the square root
rather than a rounded float.  Stockout risk is a declared
piecewise scale in basis points against lead-time cover.  A size
with no demand is planned as inert -- no cover figure, no risk,
no order -- and unusable inputs are refused, never corrected.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = (
    "KitPlan",
    "SizePlan",
    "SizeStock",
    "days_of_cover",
    "eoq_units",
    "lead_demand_units",
    "plan_kit",
    "plan_size",
    "reorder_point_units",
    "safety_stock_units",
    "size_mix_bp",
    "stockout_risk_bp",
)

WEEKS_PER_YEAR = 52


class SizeStock(NamedTuple):
    """One size: units on hand and units demanded per week."""

    size: str
    stock: int
    demand_per_week: int


class SizePlan(NamedTuple):
    """One size judged: reorder point, order, cover and risk."""

    size: str
    stock: int
    demand_per_week: int
    lead_demand_units: int
    safety_stock_units: int
    reorder_point_units: int
    order_quantity_units: int
    days_of_cover: int | None
    stockout_risk_bp: int
    order_value_cents: int


class KitPlan(NamedTuple):
    """Every size planned, with order totals and worst risk."""

    plans: tuple[SizePlan, ...]
    total_stock_units: int
    total_order_units: int
    total_order_value_cents: int
    sizes_to_reorder: tuple[str, ...]
    highest_risk_bp: int


def _check(value: int, low: int, high: int, code: str, label: str) -> None:
    if not low <= value <= high:
        raise RefusalError(code, f"{label} {value} outside {low}..{high}")


def _check_demand_lead(demand_per_week: int, lead_time_days: int) -> None:
    _check(demand_per_week, 0, 10_000, "kit_demand", "demand_per_week")
    _check(lead_time_days, 1, 90, "kit_lead_time", "lead_time_days")


def _ceil_div(numerator: int, denominator: int) -> int:
    return -(-numerator // denominator)


def lead_demand_units(demand_per_week: int, lead_time_days: int) -> int:
    """Demand expected while an order is in transit, rounded up."""
    _check_demand_lead(demand_per_week, lead_time_days)
    return _ceil_div(demand_per_week * lead_time_days, 7)


def safety_stock_units(demand_per_week: int, lead_time_days: int,
                       variability_bp: int) -> int:
    """Buffer stock: the declared variability share of lead demand."""
    _check(variability_bp, 0, 10_000, "kit_variability", "variability_bp")
    lead = lead_demand_units(demand_per_week, lead_time_days)
    return _ceil_div(lead * variability_bp, 10_000)


def reorder_point_units(demand_per_week: int, lead_time_days: int,
                        variability_bp: int) -> int:
    """Stock level at or below which an order must be placed."""
    lead = lead_demand_units(demand_per_week, lead_time_days)
    return lead + safety_stock_units(demand_per_week, lead_time_days, variability_bp)


def eoq_units(annual_demand_units: int, order_cost_cents: int,
              holding_cost_cents: int) -> int:
    """Economic order quantity, exact integer ceiling of the root.

    The result is the smallest quantity ``q`` with
    ``q * q * holding >= 2 * annual_demand * order_cost``, found
    with integer square root and adjusted, never via floats.
    """
    _check(annual_demand_units, 1, 1_000_000, "kit_demand", "annual_demand_units")
    _check(order_cost_cents, 1, 1_000_000, "kit_order_cost", "order_cost_cents")
    _check(holding_cost_cents, 1, 1_000_000, "kit_holding_cost", "holding_cost_cents")
    doubled = 2 * annual_demand_units * order_cost_cents
    quantity = math.isqrt(doubled // holding_cost_cents)
    while quantity * quantity * holding_cost_cents < doubled:
        quantity += 1
    while quantity > 1 and (quantity - 1) ** 2 * holding_cost_cents >= doubled:
        quantity -= 1
    return quantity


def _check_size_stock(entry: SizeStock) -> None:
    if not entry.size.strip():
        raise RefusalError("kit_size", "size label is empty")
    _check(entry.stock, 0, 100_000, "kit_stock", "stock")
    _check(entry.demand_per_week, 0, 10_000, "kit_demand", "demand_per_week")


def days_of_cover(stock: int, demand_per_week: int) -> int | None:
    """Whole days the stock lasts at the demand rate, floored.

    ``None`` for a size with no demand: cover is unbounded, and a
    made-up large number would read as a measurement.
    """
    _check(stock, 0, 100_000, "kit_stock", "stock")
    _check(demand_per_week, 0, 10_000, "kit_demand", "demand_per_week")
    if demand_per_week == 0:
        return None
    return stock * 7 // demand_per_week


def stockout_risk_bp(stock: int, demand_per_week: int, lead_time_days: int,
                     variability_bp: int) -> int:
    """Stockout risk on a declared piecewise scale, in basis points.

    Empty shelves are 10000 bp; risk falls linearly to 5000 bp at
    exactly lead-time demand, to 1000 bp at the reorder point and
    towards a 100 bp floor one further lead demand above it.  A
    size with no demand carries no risk.
    """
    _check(stock, 0, 100_000, "kit_stock", "stock")
    _check(variability_bp, 0, 10_000, "kit_variability", "variability_bp")
    lead = lead_demand_units(demand_per_week, lead_time_days)
    if lead == 0:
        return 0
    safety = safety_stock_units(demand_per_week, lead_time_days, variability_bp)
    reorder = lead + safety
    if stock < lead:
        return 5_000 + (lead - stock) * 5_000 // lead
    if stock < reorder:
        return 1_000 + (reorder - stock) * 4_000 // safety
    return max(100, 1_000 - (stock - reorder) * 900 // lead)


def plan_size(entry: SizeStock, *, lead_time_days: int, variability_bp: int,
              order_cost_cents: int, holding_cost_cents: int,
              unit_cost_cents: int) -> SizePlan:
    """Plan one size: order the EOQ when at or below reorder point.

    The order is raised above the EOQ when that alone would leave
    stock at or below the reorder point on arrival of the count.
    Sizes above the point, and sizes with no demand, order nothing.
    """
    _check_size_stock(entry)
    _check(unit_cost_cents, 0, 1_000_000, "kit_unit_cost", "unit_cost_cents")
    lead = lead_demand_units(entry.demand_per_week, lead_time_days)
    safety = safety_stock_units(entry.demand_per_week, lead_time_days, variability_bp)
    reorder = lead + safety
    quantity = 0
    if entry.demand_per_week > 0 and entry.stock <= reorder:
        annual = entry.demand_per_week * WEEKS_PER_YEAR
        quantity = max(eoq_units(annual, order_cost_cents, holding_cost_cents),
                       reorder - entry.stock + 1)
    elif entry.demand_per_week > 0:
        # Costs are still judged, so a bad cost refuses even when
        # this size happens not to need an order today.
        eoq_units(entry.demand_per_week * WEEKS_PER_YEAR,
                  order_cost_cents, holding_cost_cents)
    return SizePlan(
        size=entry.size,
        stock=entry.stock,
        demand_per_week=entry.demand_per_week,
        lead_demand_units=lead,
        safety_stock_units=safety,
        reorder_point_units=reorder,
        order_quantity_units=quantity,
        days_of_cover=days_of_cover(entry.stock, entry.demand_per_week),
        stockout_risk_bp=stockout_risk_bp(entry.stock, entry.demand_per_week,
                                          lead_time_days, variability_bp),
        order_value_cents=quantity * unit_cost_cents,
    )


def _check_sizes(sizes: tuple[SizeStock, ...]) -> None:
    if not sizes:
        raise RefusalError("kit_no_sizes", "no sizes declared")
    for entry in sizes:
        _check_size_stock(entry)
    if len({entry.size for entry in sizes}) != len(sizes):
        raise RefusalError("kit_duplicate_size", "size labels repeat")


def plan_kit(sizes: tuple[SizeStock, ...], *, lead_time_days: int,
             variability_bp: int, order_cost_cents: int,
             holding_cost_cents: int, unit_cost_cents: int) -> KitPlan:
    """Plan every declared size under one set of costs and lead time.

    Plans and the reorder list keep declared size order -- S, M, L
    is an ordering alphabetical sorting would destroy.  Totals are
    exact sums of the per-size plans.
    """
    _check_sizes(sizes)
    plans = tuple(plan_size(entry, lead_time_days=lead_time_days,
                            variability_bp=variability_bp,
                            order_cost_cents=order_cost_cents,
                            holding_cost_cents=holding_cost_cents,
                            unit_cost_cents=unit_cost_cents)
                  for entry in sizes)
    return KitPlan(
        plans=plans,
        total_stock_units=sum(plan.stock for plan in plans),
        total_order_units=sum(plan.order_quantity_units for plan in plans),
        total_order_value_cents=sum(plan.order_value_cents for plan in plans),
        sizes_to_reorder=tuple(plan.size for plan in plans
                               if plan.order_quantity_units > 0),
        highest_risk_bp=max(plan.stockout_risk_bp for plan in plans),
    )


def size_mix_bp(sizes: tuple[SizeStock, ...]) -> tuple[tuple[str, int], ...]:
    """Each size's share of weekly demand, in basis points floored.

    Floored shares may sum below 10000 bp; the remainder is
    rounding, named here rather than allocated to a size that did
    not earn it.  A kit with no demand at all is refused.
    """
    _check_sizes(sizes)
    total = sum(entry.demand_per_week for entry in sizes)
    if total == 0:
        raise RefusalError("kit_no_demand", "no size declares weekly demand")
    return tuple((entry.size, entry.demand_per_week * 10_000 // total)
                 for entry in sizes)
