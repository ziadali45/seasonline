"""Utility cost against budget by site board."""

from seasonline.finance_utility_cost import (
    UtilitycoverRow,
    utilitycover_board,
    utilitycover_summary,
)
from tests.factories import board_refusals


def test_utilitycover_rates_binding_and_summary() -> None:
    board = utilitycover_board((
        UtilitycoverRow("stadium", 900000, 810000),
        UtilitycoverRow("training ground", 400000, 300000),
        UtilitycoverRow("academy", 250000, 240000),
    ))
    assert [line.utilitycover_line_rate_bp
            for line in board.utilitycover_lines] == [9000, 7500, 9600]
    assert [line.utilitycover_line_verdict
            for line in board.utilitycover_lines] == [
        'utilitycover_within',
        'utilitycover_over',
        'utilitycover_within']
    assert board.utilitycover_binding == "training ground"
    assert board.utilitycover_overall_bp == 8709
    assert board.utilitycover_total_gap_cents == 200000
    summary = utilitycover_summary(board)
    assert summary.utilitycover_summary_verdict == "utilitycover_summary_watch"
    assert summary.utilitycover_summary_binding == "training ground"
    assert summary.utilitycover_summary_overall_bp == 8709


def test_utilitycover_refusals() -> None:
    board_refusals("utilitycover", utilitycover_board, UtilitycoverRow)
