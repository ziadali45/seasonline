"""Goal frame safety checks against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GoalcheckBoard", "GoalcheckLine", "GoalcheckRow",
           "GoalcheckSummary", "goalcheck_board", "goalcheck_summary")


class GoalcheckRow(NamedTuple):
    """Declared goal frame safety checks against plan facts for one row."""

    goalcheck_row_name: str
    goalcheck_row_planned_checks: int
    goalcheck_row_passed_checks: int


class GoalcheckLine(NamedTuple):
    """Judged goal frame safety checks against plan line for one row."""

    goalcheck_line_name: str
    goalcheck_line_planned_checks: int
    goalcheck_line_passed_checks: int
    goalcheck_line_rate_bp: int
    goalcheck_line_variance: int
    goalcheck_line_verdict: str


class GoalcheckBoard(NamedTuple):
    """All goal frame safety checks against plan lines with the binding row named."""

    goalcheck_lines: tuple[GoalcheckLine, ...]
    goalcheck_binding: str
    goalcheck_overall_bp: int
    goalcheck_total_variance: int


class GoalcheckSummary(NamedTuple):
    """Headline goal frame safety checks against plan summary for operators."""

    goalcheck_summary_verdict: str
    goalcheck_summary_binding: str
    goalcheck_summary_overall_bp: int


def goalcheck_board(rows: Sequence[GoalcheckRow], *,
                   goalcheck_floor_bp: int = 10000) -> GoalcheckBoard:
    """Judge goal frame safety checks against plan row by row against the floor."""
    goalcheck_judged = judge_board(
        tuple((row.goalcheck_row_name, row.goalcheck_row_planned_checks,
               row.goalcheck_row_passed_checks) for row in rows),
        floor_bp=goalcheck_floor_bp,
        verdicts=("goalcheck_failed", "goalcheck_partial", "goalcheck_passed"),
        prefix="goalcheck", against_plan=True)
    return GoalcheckBoard(
        tuple(GoalcheckLine(*line) for line in goalcheck_judged.judged_lines),
        goalcheck_judged.judged_binding, goalcheck_judged.judged_overall_bp,
        goalcheck_judged.judged_total_diff)


def goalcheck_summary(board: GoalcheckBoard, *,
                   goalcheck_floor_bp: int = 10000) -> GoalcheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GoalcheckSummary(
        summary_verdict("goalcheck", board.goalcheck_overall_bp,
                        goalcheck_floor_bp),
        board.goalcheck_binding, board.goalcheck_overall_bp)
