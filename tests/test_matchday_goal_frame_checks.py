"""Goal frame safety checks against plan board."""

from seasonline.matchday_goal_frame_checks import (
    GoalcheckRow,
    goalcheck_board,
    goalcheck_summary,
)
from tests.factories import board_refusals


def test_goalcheck_rates_binding_and_summary() -> None:
    board = goalcheck_board((
        GoalcheckRow("matchday one", 23, 20),
        GoalcheckRow("matchday two", 20, 22),
        GoalcheckRow("matchday three", 11, 11),
    ))
    assert [line.goalcheck_line_rate_bp
            for line in board.goalcheck_lines] == [8695, 11000, 10000]
    assert [line.goalcheck_line_verdict
            for line in board.goalcheck_lines] == [
        'goalcheck_failed',
        'goalcheck_partial',
        'goalcheck_passed']
    assert board.goalcheck_binding == "matchday two"
    assert board.goalcheck_overall_bp == 9814
    assert board.goalcheck_total_variance == -1
    summary = goalcheck_summary(board)
    assert summary.goalcheck_summary_verdict == "goalcheck_summary_watch"
    assert summary.goalcheck_summary_binding == "matchday two"
    assert summary.goalcheck_summary_overall_bp == 9814


def test_goalcheck_refusals() -> None:
    board_refusals("goalcheck", goalcheck_board, GoalcheckRow)
