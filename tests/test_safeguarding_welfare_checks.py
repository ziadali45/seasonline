"""Welfare check completion by squad board."""

from seasonline.safeguarding_welfare_checks import (
    WelfarecoverRow,
    welfarecover_board,
    welfarecover_summary,
)
from tests.factories import board_refusals


def test_welfarecover_rates_binding_and_summary() -> None:
    board = welfarecover_board((
        WelfarecoverRow("under sixteen", 60, 59),
        WelfarecoverRow("under eighteen", 55, 49),
        WelfarecoverRow("under twenty one", 40, 40),
    ))
    assert [line.welfarecover_line_rate_bp
            for line in board.welfarecover_lines] == [9833, 8909, 10000]
    assert [line.welfarecover_line_verdict
            for line in board.welfarecover_lines] == [
        'welfarecover_complete',
        'welfarecover_patchy',
        'welfarecover_complete']
    assert board.welfarecover_binding == "under eighteen"
    assert board.welfarecover_overall_bp == 9548
    assert board.welfarecover_total_failed == 7
    summary = welfarecover_summary(board)
    assert summary.welfarecover_summary_verdict == "welfarecover_summary_strong"
    assert summary.welfarecover_summary_binding == "under eighteen"
    assert summary.welfarecover_summary_overall_bp == 9548


def test_welfarecover_refusals() -> None:
    board_refusals("welfarecover", welfarecover_board, WelfarecoverRow)
