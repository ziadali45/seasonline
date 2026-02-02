"""Historical scoring rate by era.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GoalhistoryBoard", "GoalhistoryLine", "GoalhistoryRow",
           "GoalhistorySummary", "goalhistory_board", "goalhistory_summary")


class GoalhistoryRow(NamedTuple):
    """Declared historical scoring rate by era facts for one row."""

    goalhistory_row_name: str
    goalhistory_row_matches_x10: int
    goalhistory_row_goals_x10: int


class GoalhistoryLine(NamedTuple):
    """Judged historical scoring rate by era line for one row."""

    goalhistory_line_name: str
    goalhistory_line_matches_x10: int
    goalhistory_line_goals_x10: int
    goalhistory_line_rate_bp: int
    goalhistory_line_failed: int
    goalhistory_line_verdict: str


class GoalhistoryBoard(NamedTuple):
    """All historical scoring rate by era lines with the binding row named."""

    goalhistory_lines: tuple[GoalhistoryLine, ...]
    goalhistory_binding: str
    goalhistory_overall_bp: int
    goalhistory_total_failed: int


class GoalhistorySummary(NamedTuple):
    """Headline historical scoring rate by era summary for operators."""

    goalhistory_summary_verdict: str
    goalhistory_summary_binding: str
    goalhistory_summary_overall_bp: int


def goalhistory_board(rows: Sequence[GoalhistoryRow], *,
                   goalhistory_floor_bp: int = 2500) -> GoalhistoryBoard:
    """Judge historical scoring rate by era row by row against the floor."""
    goalhistory_judged = judge_board(
        tuple((row.goalhistory_row_name, row.goalhistory_row_matches_x10,
               row.goalhistory_row_goals_x10) for row in rows),
        floor_bp=goalhistory_floor_bp,
        verdicts=("goalhistory_blank", "goalhistory_tight", "goalhistory_open"),
        prefix="goalhistory")
    return GoalhistoryBoard(
        tuple(GoalhistoryLine(*line) for line in goalhistory_judged.judged_lines),
        goalhistory_judged.judged_binding, goalhistory_judged.judged_overall_bp,
        goalhistory_judged.judged_total_diff)


def goalhistory_summary(board: GoalhistoryBoard, *,
                   goalhistory_floor_bp: int = 2500) -> GoalhistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    return GoalhistorySummary(
        summary_verdict("goalhistory", board.goalhistory_overall_bp,
                        goalhistory_floor_bp),
        board.goalhistory_binding, board.goalhistory_overall_bp)
