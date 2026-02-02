"""Historical ticket price against wage index board."""

from seasonline.history_ticket_prices import (
    PricehistoryRow,
    pricehistory_board,
    pricehistory_summary,
)
from tests.factories import refusal_batch


def test_pricehistory_rates_binding_and_summary() -> None:
    board = pricehistory_board((
        PricehistoryRow("founding era", 100000, 40000),
        PricehistoryRow("expansion era", 200000, 130000),
        PricehistoryRow("modern era", 300000, 210000),
    ))
    assert [line.pricehistory_line_rate_bp
            for line in board.pricehistory_lines] == [4000, 6500, 7000]
    assert [line.pricehistory_line_verdict
            for line in board.pricehistory_lines] == [
        'pricehistory_dear',
        'pricehistory_fair',
        'pricehistory_fair']
    assert board.pricehistory_binding == "modern era"
    assert board.pricehistory_overall_bp == 6333
    assert board.pricehistory_total_gap_cents == 220000
    summary = pricehistory_summary(board)
    assert summary.pricehistory_summary_verdict == "pricehistory_summary_strong"
    assert summary.pricehistory_summary_binding == "modern era"
    assert summary.pricehistory_summary_overall_bp == 6333


def test_pricehistory_refusals() -> None:
    with refusal_batch("pricehistory_refusals") as case:
        case("pricehistory_no_rows", lambda: pricehistory_board(()))
        case("pricehistory_count_negative",
             lambda: pricehistory_board((PricehistoryRow("probe", -1, 0),)))
        case("pricehistory_floor_range",
             lambda: pricehistory_board((PricehistoryRow("probe", 10, 5),),
                                    pricehistory_floor_bp=10001))
