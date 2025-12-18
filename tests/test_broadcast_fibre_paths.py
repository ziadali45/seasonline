"""Broadcast fibre path redundancy by route board."""

from seasonline.broadcast_fibre_paths import (
    FibrecovRow,
    fibrecov_board,
    fibrecov_summary,
)
from tests.factories import refusal_batch


def test_fibrecov_rates_binding_and_summary() -> None:
    board = fibrecov_board((
        FibrecovRow("stadium to compound", 4, 4),
        FibrecovRow("compound to studio", 4, 3),
        FibrecovRow("studio to playout", 6, 6),
    ))
    assert [line.fibrecov_line_rate_bp
            for line in board.fibrecov_lines] == [10000, 7500, 10000]
    assert [line.fibrecov_line_verdict
            for line in board.fibrecov_lines] == [
        'fibrecov_redundant',
        'fibrecov_single',
        'fibrecov_redundant']
    assert board.fibrecov_binding == "compound to studio"
    assert board.fibrecov_overall_bp == 9285
    assert board.fibrecov_total_failed == 1
    summary = fibrecov_summary(board)
    assert summary.fibrecov_summary_verdict == "fibrecov_summary_strong"
    assert summary.fibrecov_summary_binding == "compound to studio"
    assert summary.fibrecov_summary_overall_bp == 9285


def test_fibrecov_refusals() -> None:
    with refusal_batch("fibrecov_refusals") as case:
        case("fibrecov_no_rows", lambda: fibrecov_board(()))
        case("fibrecov_count_negative",
             lambda: fibrecov_board((FibrecovRow("probe", -1, 0),)))
        case("fibrecov_floor_range",
             lambda: fibrecov_board((FibrecovRow("probe", 10, 5),),
                                    fibrecov_floor_bp=10001))
