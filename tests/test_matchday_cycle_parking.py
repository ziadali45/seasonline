"""Cycle parking bay provision against plan board."""

from seasonline.matchday_cycle_parking import (
    CyclebayRow,
    cyclebay_board,
    cyclebay_summary,
)
from tests.factories import board_refusals


def test_cyclebay_rates_binding_and_summary() -> None:
    board = cyclebay_board((
        CyclebayRow("matchday one", 29, 26),
        CyclebayRow("matchday two", 20, 22),
        CyclebayRow("matchday three", 11, 11),
    ))
    assert [line.cyclebay_line_rate_bp
            for line in board.cyclebay_lines] == [8965, 11000, 10000]
    assert [line.cyclebay_line_verdict
            for line in board.cyclebay_lines] == [
        'cyclebay_shut',
        'cyclebay_short',
        'cyclebay_open']
    assert board.cyclebay_binding == "matchday two"
    assert board.cyclebay_overall_bp == 9833
    assert board.cyclebay_total_variance == -1
    summary = cyclebay_summary(board)
    assert summary.cyclebay_summary_verdict == "cyclebay_summary_watch"
    assert summary.cyclebay_summary_binding == "matchday two"
    assert summary.cyclebay_summary_overall_bp == 9833


def test_cyclebay_refusals() -> None:
    board_refusals("cyclebay", cyclebay_board, CyclebayRow)
