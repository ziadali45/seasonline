"""Retail margin against sales by store board."""

from seasonline.finance_retail_margin import (
    RetailmarginRow,
    retailmargin_board,
    retailmargin_summary,
)
from tests.factories import refusal_batch


def test_retailmargin_rates_binding_and_summary() -> None:
    board = retailmargin_board((
        RetailmarginRow("stadium store", 3000000, 1800000),
        RetailmarginRow("city store", 1500000, 750000),
        RetailmarginRow("online store", 2500000, 1625000),
    ))
    assert [line.retailmargin_line_rate_bp
            for line in board.retailmargin_lines] == [6000, 5000, 6500]
    assert [line.retailmargin_line_verdict
            for line in board.retailmargin_lines] == [
        'retailmargin_healthy',
        'retailmargin_thin',
        'retailmargin_healthy']
    assert board.retailmargin_binding == "stadium store"
    assert board.retailmargin_overall_bp == 5964
    assert board.retailmargin_total_gap_cents == 2825000
    summary = retailmargin_summary(board)
    assert summary.retailmargin_summary_verdict == "retailmargin_summary_strong"
    assert summary.retailmargin_summary_binding == "stadium store"
    assert summary.retailmargin_summary_overall_bp == 5964


def test_retailmargin_refusals() -> None:
    with refusal_batch("retailmargin_refusals") as case:
        case("retailmargin_no_rows", lambda: retailmargin_board(()))
        case("retailmargin_count_negative",
             lambda: retailmargin_board((RetailmarginRow("probe", -1, 0),)))
        case("retailmargin_floor_range",
             lambda: retailmargin_board((RetailmarginRow("probe", 10, 5),),
                                    retailmargin_floor_bp=10001))
