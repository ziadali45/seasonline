"""Taxi rank marshal cover against plan board."""

from seasonline.matchday_taxi_ranks import (
    TaxirankRow,
    taxirank_board,
    taxirank_summary,
)
from tests.factories import refusal_batch


def test_taxirank_rates_binding_and_summary() -> None:
    board = taxirank_board((
        TaxirankRow("home end", 25, 22),
        TaxirankRow("away end", 15, 17),
        TaxirankRow("main stand", 17, 17),
    ))
    assert [line.taxirank_line_rate_bp
            for line in board.taxirank_lines] == [8800, 11333, 10000]
    assert [line.taxirank_line_verdict
            for line in board.taxirank_lines] == [
        'taxirank_dark',
        'taxirank_thin',
        'taxirank_ready']
    assert board.taxirank_binding == "away end"
    assert board.taxirank_overall_bp == 9824
    assert board.taxirank_total_variance == -1
    summary = taxirank_summary(board)
    assert summary.taxirank_summary_verdict == "taxirank_summary_watch"
    assert summary.taxirank_summary_binding == "away end"
    assert summary.taxirank_summary_overall_bp == 9824


def test_taxirank_refusals() -> None:
    with refusal_batch("taxirank_refusals") as case:
        case("taxirank_no_rows", lambda: taxirank_board(()))
        case("taxirank_count_negative",
             lambda: taxirank_board((TaxirankRow("probe", -1, 0),)))
        case("taxirank_floor_range",
             lambda: taxirank_board((TaxirankRow("probe", 10, 5),),
                                    taxirank_floor_bp=10001))
