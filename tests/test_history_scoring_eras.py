"""Historical scoring rate by era board."""

from seasonline.history_scoring_eras import (
    GoalhistoryRow,
    goalhistory_board,
    goalhistory_summary,
)
from tests.factories import board_refusals


def test_goalhistory_rates_binding_and_summary() -> None:
    board = goalhistory_board((
        GoalhistoryRow("founding era", 1000, 320),
        GoalhistoryRow("defensive era", 1000, 210),
        GoalhistoryRow("modern era", 1000, 280),
    ))
    assert [line.goalhistory_line_rate_bp
            for line in board.goalhistory_lines] == [3200, 2100, 2800]
    assert [line.goalhistory_line_verdict
            for line in board.goalhistory_lines] == [
        'goalhistory_open',
        'goalhistory_tight',
        'goalhistory_open']
    assert board.goalhistory_binding == "defensive era"
    assert board.goalhistory_overall_bp == 2700
    assert board.goalhistory_total_failed == 2190
    summary = goalhistory_summary(board)
    assert summary.goalhistory_summary_verdict == "goalhistory_summary_strong"
    assert summary.goalhistory_summary_binding == "defensive era"
    assert summary.goalhistory_summary_overall_bp == 2700


def test_goalhistory_refusals() -> None:
    board_refusals("goalhistory", goalhistory_board, GoalhistoryRow)
