"""Kit inventory: reorder points, EOQ, cover, stockout risk, size plans."""

from seasonline.kit_inventory import (
    eoq_units,
    lead_demand_units,
    reorder_point_units,
    safety_stock_units,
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
