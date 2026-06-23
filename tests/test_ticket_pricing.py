"""Ticket pricing: elasticity demand, capacity cap, ladder optimum."""

import pytest

from seasonline.errors import RefusalError
from seasonline.ticket_pricing import demand_at, optimal_price, revenue_curve

BASE = {"reference_price": 2000, "reference_demand": 10_000,
        "elasticity_bp": -8_000}


def test_demand_at_reference_and_moves() -> None:
    assert demand_at(2000, **BASE) == 10_000
    assert demand_at(2200, **BASE) < 10_000
    assert demand_at(1800, **BASE) > 10_000
    inelastic = {**BASE, "elasticity_bp": 0}
    assert demand_at(9999, **inelastic) == 10_000


def test_revenue_curve_caps_at_capacity() -> None:
    curve = revenue_curve((1000, 2000, 4000), capacity=9_000, **BASE)
    assert curve[0].sold == 9_000 and curve[0].turned_away > 0
    assert curve[0].revenue_cents == 9_000_000
    assert curve[2].sold < 9_000 and curve[2].turned_away == 0


def test_optimal_price_picks_revenue_peak() -> None:
    ladder = tuple(range(1000, 5001, 250))
    best = optimal_price(ladder, capacity=20_000, **BASE)
    curve = revenue_curve(ladder, capacity=20_000, **BASE)
    assert best.revenue_cents == max(point.revenue_cents for point in curve)
    capped = optimal_price(ladder, capacity=5_000, **BASE)
    assert capped.sold <= 5_000
    assert capped.price_cents == 5000


@pytest.mark.parametrize("call,code", [
    (lambda: demand_at(0, **BASE), "pricing_price"),
    (lambda: demand_at(1000, **{**BASE, "elasticity_bp": 1}),
     "pricing_elasticity"),
    (lambda: revenue_curve((), capacity=10, **BASE), "pricing_no_ladder"),
    (lambda: revenue_curve((2000, 2000), capacity=10, **BASE),
     "pricing_ladder_order"),
    (lambda: revenue_curve((1000,), capacity=0, **BASE), "pricing_capacity"),
])
def test_pricing_refusals(call, code) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
