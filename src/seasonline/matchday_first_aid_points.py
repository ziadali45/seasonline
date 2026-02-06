"""First aid point cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("FirstaidpointBoard", "FirstaidpointLine", "FirstaidpointRow",
           "FirstaidpointSummary", "firstaidpoint_board", "firstaidpoint_summary")


class FirstaidpointRow(NamedTuple):
    """Declared first aid point cover against plan facts for one row."""

    firstaidpoint_row_name: str
    firstaidpoint_row_planned_points: int
    firstaidpoint_row_staffed_points: int


class FirstaidpointLine(NamedTuple):
    """Judged first aid point cover against plan line for one row."""

    firstaidpoint_line_name: str
    firstaidpoint_line_planned_points: int
    firstaidpoint_line_staffed_points: int
    firstaidpoint_line_rate_bp: int
    firstaidpoint_line_variance: int
    firstaidpoint_line_verdict: str


class FirstaidpointBoard(NamedTuple):
    """All first aid point cover against plan lines with the binding row named."""

    firstaidpoint_lines: tuple[FirstaidpointLine, ...]
    firstaidpoint_binding: str
    firstaidpoint_overall_bp: int
    firstaidpoint_total_variance: int


class FirstaidpointSummary(NamedTuple):
    """Headline first aid point cover against plan summary for operators."""

    firstaidpoint_summary_verdict: str
    firstaidpoint_summary_binding: str
    firstaidpoint_summary_overall_bp: int


def firstaidpoint_board(rows: Sequence[FirstaidpointRow], *,
                   firstaidpoint_floor_bp: int = 10000) -> FirstaidpointBoard:
    """Judge first aid point cover against plan row by row against the floor."""
    firstaidpoint_judged = judge_board(
        tuple((row.firstaidpoint_row_name, row.firstaidpoint_row_planned_points,
               row.firstaidpoint_row_staffed_points) for row in rows),
        floor_bp=firstaidpoint_floor_bp,
        verdicts=("firstaidpoint_dark", "firstaidpoint_thin", "firstaidpoint_ready"),
        prefix="firstaidpoint", against_plan=True)
    return FirstaidpointBoard(
        tuple(FirstaidpointLine(*line) for line in firstaidpoint_judged.judged_lines),
        firstaidpoint_judged.judged_binding, firstaidpoint_judged.judged_overall_bp,
        firstaidpoint_judged.judged_total_diff)


def firstaidpoint_summary(board: FirstaidpointBoard, *,
                   firstaidpoint_floor_bp: int = 10000) -> FirstaidpointSummary:
    """Headline verdict: overall rate against the declared floor."""
    return FirstaidpointSummary(
        summary_verdict("firstaidpoint", board.firstaidpoint_overall_bp,
                        firstaidpoint_floor_bp),
        board.firstaidpoint_binding, board.firstaidpoint_overall_bp)
