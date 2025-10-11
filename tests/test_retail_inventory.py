"""Retail inventory board."""

from seasonline.errors import InputError
from seasonline.retail_inventory import RetailStock, retail_board
from tests.factories import assert_refusals


def test_retail_sell_through_and_dead_stock() -> None:
    board = retail_board([
        RetailStock("home shirt", 1000, 850, 40, 3000),
        RetailStock("away shirt", 800, 200, 10, 3000),
        RetailStock("scarf", 500, 100, 0, 800),
    ])
    by_item = {line.retail_line_item: line for line in board.retail_lines}
    assert by_item["home shirt"].retail_line_sell_through_bp == 8500
    assert by_item["home shirt"].retail_line_verdict == "healthy"
    assert by_item["away shirt"].retail_line_weeks_cover_bp == 600000
    assert by_item["away shirt"].retail_line_verdict == "overstocked"
    assert by_item["away shirt"].retail_line_dead_value_cents == 1800000
    assert by_item["scarf"].retail_line_verdict == "dead_stock"
    assert board.retail_dead_value_cents == 2120000


def test_retail_refusals() -> None:
    assert_refusals([
        ("retail_no_stock", lambda: retail_board([])),
        ("retail_count_negative",
         lambda: retail_board([RetailStock("shirt", -1, 0, 1, 100)])),
    ], InputError)
