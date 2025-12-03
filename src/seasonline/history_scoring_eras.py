"""Historical scoring rate by era.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("GoalhistoryBoard", "GoalhistoryLine", "GoalhistoryRow", "GoalhistorySummary",
           "goalhistory_board", "goalhistory_summary")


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
    refuse_empty(rows, "goalhistory_no_rows", "no goalhistory rows declared")
    refuse_range(goalhistory_floor_bp, 0, 10000, "goalhistory_floor_range",
                 "goalhistory floor", " basis points")
    judged: list[GoalhistoryLine] = []
    for row in rows:
        refuse_negative("goalhistory_count_negative",
                        f"goalhistory row {row.goalhistory_row_name!r}",
                        row.goalhistory_row_matches_x10, row.goalhistory_row_goals_x10)
        goalhistory_rate = basis_points_of(row.goalhistory_row_goals_x10,
                                        row.goalhistory_row_matches_x10)
        goalhistory_diff = (row.goalhistory_row_matches_x10
                         - row.goalhistory_row_goals_x10)
        goalhistory_verdict = (
            "goalhistory_blank" if not row.goalhistory_row_matches_x10
            else "goalhistory_tight" if goalhistory_rate < goalhistory_floor_bp
            else "goalhistory_open")
        judged.append(GoalhistoryLine(row.goalhistory_row_name,
                                row.goalhistory_row_matches_x10,
                                row.goalhistory_row_goals_x10, goalhistory_rate,
                                goalhistory_diff, goalhistory_verdict))
    goalhistory_binding_line = max(
        judged, key=lambda line: line.goalhistory_line_failed)
    goalhistory_overall = basis_points_of(
        sum(row.goalhistory_row_goals_x10 for row in rows),
        sum(row.goalhistory_row_matches_x10 for row in rows))
    return GoalhistoryBoard(tuple(judged),
                       goalhistory_binding_line.goalhistory_line_name,
                       goalhistory_overall,
                       sum(line.goalhistory_line_failed for line in judged))


def goalhistory_summary(board: GoalhistoryBoard) -> GoalhistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    goalhistory_headline = ("goalhistory_summary_strong"
                         if board.goalhistory_overall_bp >= 2500
                         else "goalhistory_summary_watch")
    return GoalhistorySummary(goalhistory_headline, board.goalhistory_binding,
                        board.goalhistory_overall_bp)
