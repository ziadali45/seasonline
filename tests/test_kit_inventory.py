"""Kit inventory: reorder points, EOQ, cover, stockout risk, size plans."""

from collections.abc import Callable

import pytest

from seasonline.errors import RefusalError
from seasonline.kit_inventory import (
    SizeStock,
    days_of_cover,
    eoq_units,
    lead_demand_units,
    plan_kit,
    plan_size,
    reorder_point_units,
    safety_stock_units,
    size_mix_bp,
    stockout_risk_bp,
)


def test_lead_demand_and_safety_stock_round_up() -> None:
    assert lead_demand_units(70, 7) == 70
    assert lead_demand_units(10, 3) == 5
    assert lead_demand_units(0, 30) == 0
    assert safety_stock_units(70, 7, 5_000) == 35
    assert safety_stock_units(10, 3, 3_333) == 2
    assert safety_stock_units(70, 7, 0) == 0
    assert reorder_point_units(70, 7, 5_000) == 105


def test_eoq_is_exact_integer_ceiling() -> None:
    assert eoq_units(5_200, 5_000, 200) == 510
    assert eoq_units(100, 1_000, 500) == 20
    assert eoq_units(3_640, 5_000, 200) == 427
    quantity = eoq_units(999, 333, 77)
    assert quantity * quantity * 77 >= 2 * 999 * 333
    assert (quantity - 1) ** 2 * 77 < 2 * 999 * 333


COSTS = {"lead_time_days": 7, "variability_bp": 5_000,
         "order_cost_cents": 5_000, "holding_cost_cents": 200,
         "unit_cost_cents": 1_500}


def test_days_of_cover_and_risk_scale() -> None:
    assert days_of_cover(40, 70) == 4
    assert days_of_cover(200, 70) == 20
    assert days_of_cover(10, 0) is None
    assert stockout_risk_bp(0, 70, 7, 5_000) == 10_000
    assert stockout_risk_bp(35, 70, 7, 5_000) == 7_500
    assert stockout_risk_bp(70, 70, 7, 5_000) == 5_000
    assert stockout_risk_bp(87, 70, 7, 5_000) == 3_057
    assert stockout_risk_bp(105, 70, 7, 5_000) == 1_000
    assert stockout_risk_bp(140, 70, 7, 5_000) == 550
    assert stockout_risk_bp(175, 70, 7, 5_000) == 100
    assert stockout_risk_bp(0, 0, 7, 5_000) == 0


def test_plan_size_orders_eoq_at_reorder_point() -> None:
    plan = plan_size(SizeStock("M", 40, 70), **COSTS)
    assert plan.lead_demand_units == 70 and plan.safety_stock_units == 35
    assert plan.reorder_point_units == 105
    assert plan.order_quantity_units == 427
    assert plan.order_value_cents == 427 * 1_500
    assert plan.days_of_cover == 4 and plan.stockout_risk_bp == 7_142
    stocked = plan_size(SizeStock("M", 200, 70), **COSTS)
    assert stocked.order_quantity_units == 0
    assert stocked.order_value_cents == 0 and stocked.stockout_risk_bp == 100
    inert = plan_size(SizeStock("XXL", 0, 0), **COSTS)
    assert inert.order_quantity_units == 0 and inert.days_of_cover is None
    assert inert.stockout_risk_bp == 0


def test_plan_kit_totals_and_declared_order() -> None:
    sizes = (SizeStock("S", 200, 35), SizeStock("M", 40, 70),
             SizeStock("L", 0, 35))
    kit = plan_kit(sizes, **COSTS)
    assert [plan.size for plan in kit.plans] == ["S", "M", "L"]
    assert kit.sizes_to_reorder == ("M", "L")
    large = kit.plans[2]
    assert large.reorder_point_units == 53
    assert large.order_quantity_units == 302
    assert kit.total_stock_units == 240
    assert kit.total_order_units == 427 + 302
    assert kit.total_order_value_cents == (427 + 302) * 1_500
    assert kit.highest_risk_bp == 10_000


def test_size_mix_shares_of_demand() -> None:
    sizes = (SizeStock("S", 0, 35), SizeStock("M", 0, 70),
             SizeStock("L", 0, 35))
    assert size_mix_bp(sizes) == (("S", 2_500), ("M", 5_000), ("L", 2_500))
    thirds = (SizeStock("S", 0, 1), SizeStock("M", 0, 1), SizeStock("L", 0, 1))
    assert sum(share for _, share in size_mix_bp(thirds)) == 9_999


@pytest.mark.parametrize("call,code", [
    (lambda: lead_demand_units(-1, 7), "kit_demand"),
    (lambda: lead_demand_units(10, 0), "kit_lead_time"),
    (lambda: safety_stock_units(10, 7, 10_001), "kit_variability"),
    (lambda: eoq_units(0, 5_000, 200), "kit_demand"),
    (lambda: eoq_units(100, 0, 200), "kit_order_cost"),
    (lambda: eoq_units(100, 5_000, 0), "kit_holding_cost"),
    (lambda: plan_size(SizeStock(" ", 0, 10), **COSTS), "kit_size"),
    (lambda: plan_size(SizeStock("M", -1, 10), **COSTS), "kit_stock"),
    (lambda: plan_size(SizeStock("M", 0, 10),
                       **{**COSTS, "unit_cost_cents": -1}), "kit_unit_cost"),
    (lambda: plan_kit((), **COSTS), "kit_no_sizes"),
    (lambda: plan_kit((SizeStock("M", 0, 10), SizeStock("M", 5, 10)), **COSTS),
     "kit_duplicate_size"),
    (lambda: size_mix_bp((SizeStock("M", 5, 0),)), "kit_no_demand"),
])
def test_kit_refusals(call: Callable[[], object], code: str) -> None:
    with pytest.raises(RefusalError) as caught:
        call()
    assert caught.value.code == code
