"""Player visa application completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("VisacaseBoard", "VisacaseLine", "VisacaseRow",
           "VisacaseSummary", "visacase_board", "visacase_summary")


class VisacaseRow(NamedTuple):
    """Declared player visa application completion against plan facts for one row."""

    visacase_row_name: str
    visacase_row_planned_applications: int
    visacase_row_granted_applications: int


class VisacaseLine(NamedTuple):
    """Judged player visa application completion against plan line for one row."""

    visacase_line_name: str
    visacase_line_planned_applications: int
    visacase_line_granted_applications: int
    visacase_line_rate_bp: int
    visacase_line_variance: int
    visacase_line_verdict: str


class VisacaseBoard(NamedTuple):
    """All player visa application completion against plan lines with the binding row named."""

    visacase_lines: tuple[VisacaseLine, ...]
    visacase_binding: str
    visacase_overall_bp: int
    visacase_total_variance: int


class VisacaseSummary(NamedTuple):
    """Headline player visa application completion against plan summary for operators."""

    visacase_summary_verdict: str
    visacase_summary_binding: str
    visacase_summary_overall_bp: int


def visacase_board(rows: Sequence[VisacaseRow], *,
                   visacase_floor_bp: int = 10000) -> VisacaseBoard:
    """Judge player visa application completion against plan row by row against the floor."""
    visacase_judged = judge_board(
        tuple((row.visacase_row_name, row.visacase_row_planned_applications,
               row.visacase_row_granted_applications) for row in rows),
        floor_bp=visacase_floor_bp,
        verdicts=("visacase_refused", "visacase_pending", "visacase_granted"),
        prefix="visacase", against_plan=True)
    return VisacaseBoard(
        tuple(VisacaseLine(*line) for line in visacase_judged.judged_lines),
        visacase_judged.judged_binding, visacase_judged.judged_overall_bp,
        visacase_judged.judged_total_diff)


def visacase_summary(board: VisacaseBoard, *,
                   visacase_floor_bp: int = 10000) -> VisacaseSummary:
    """Headline verdict: overall rate against the declared floor."""
    return VisacaseSummary(
        summary_verdict("visacase", board.visacase_overall_bp,
                        visacase_floor_bp),
        board.visacase_binding, board.visacase_overall_bp)
