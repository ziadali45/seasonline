"""Dugout seating provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DugoutseatBoard", "DugoutseatLine", "DugoutseatRow",
           "DugoutseatSummary", "dugoutseat_board", "dugoutseat_summary")


class DugoutseatRow(NamedTuple):
    """Declared dugout seating provision against plan facts for one row."""

    dugoutseat_row_name: str
    dugoutseat_row_planned_seats: int
    dugoutseat_row_fitted_seats: int


class DugoutseatLine(NamedTuple):
    """Judged dugout seating provision against plan line for one row."""

    dugoutseat_line_name: str
    dugoutseat_line_planned_seats: int
    dugoutseat_line_fitted_seats: int
    dugoutseat_line_rate_bp: int
    dugoutseat_line_variance: int
    dugoutseat_line_verdict: str


class DugoutseatBoard(NamedTuple):
    """All dugout seating provision against plan lines with the binding row named."""

    dugoutseat_lines: tuple[DugoutseatLine, ...]
    dugoutseat_binding: str
    dugoutseat_overall_bp: int
    dugoutseat_total_variance: int


class DugoutseatSummary(NamedTuple):
    """Headline dugout seating provision against plan summary for operators."""

    dugoutseat_summary_verdict: str
    dugoutseat_summary_binding: str
    dugoutseat_summary_overall_bp: int


def dugoutseat_board(rows: Sequence[DugoutseatRow], *,
                   dugoutseat_floor_bp: int = 10000) -> DugoutseatBoard:
    """Judge dugout seating provision against plan row by row against the floor."""
    dugoutseat_judged = judge_board(
        tuple((row.dugoutseat_row_name, row.dugoutseat_row_planned_seats,
               row.dugoutseat_row_fitted_seats) for row in rows),
        floor_bp=dugoutseat_floor_bp,
        verdicts=("dugoutseat_missing", "dugoutseat_short", "dugoutseat_fitted"),
        prefix="dugoutseat", against_plan=True)
    return DugoutseatBoard(
        tuple(DugoutseatLine(*line) for line in dugoutseat_judged.judged_lines),
        dugoutseat_judged.judged_binding, dugoutseat_judged.judged_overall_bp,
        dugoutseat_judged.judged_total_diff)


def dugoutseat_summary(board: DugoutseatBoard, *,
                   dugoutseat_floor_bp: int = 10000) -> DugoutseatSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DugoutseatSummary(
        summary_verdict("dugoutseat", board.dugoutseat_overall_bp,
                        dugoutseat_floor_bp),
        board.dugoutseat_binding, board.dugoutseat_overall_bp)
