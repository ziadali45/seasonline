"""Supporter coach bay provision against plan board."""

from seasonline.matchday_coach_bays import (
    CoachbayRow,
    coachbay_board,
    coachbay_summary,
)
from tests.factories import board_refusals


def test_coachbay_rates_binding_and_summary() -> None:
    board = coachbay_board((
        CoachbayRow("north stand", 18, 15),
        CoachbayRow("east stand", 10, 12),
        CoachbayRow("south stand", 14, 14),
    ))
    assert [line.coachbay_line_rate_bp
            for line in board.coachbay_lines] == [8333, 12000, 10000]
    assert [line.coachbay_line_verdict
            for line in board.coachbay_lines] == [
        'coachbay_shut',
        'coachbay_short',
        'coachbay_open']
    assert board.coachbay_binding == "east stand"
    assert board.coachbay_overall_bp == 9761
    assert board.coachbay_total_variance == -1
    summary = coachbay_summary(board)
    assert summary.coachbay_summary_verdict == "coachbay_summary_watch"
    assert summary.coachbay_summary_binding == "east stand"
    assert summary.coachbay_summary_overall_bp == 9761


def test_coachbay_refusals() -> None:
    board_refusals("coachbay", coachbay_board, CoachbayRow)
