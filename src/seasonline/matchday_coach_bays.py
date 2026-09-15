"""Supporter coach bay provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CoachbayBoard", "CoachbayLine", "CoachbayRow",
           "CoachbaySummary", "coachbay_board", "coachbay_summary")


class CoachbayRow(NamedTuple):
    """Declared supporter coach bay provision against plan facts for one row."""

    coachbay_row_name: str
    coachbay_row_planned_bays: int
    coachbay_row_opened_bays: int


class CoachbayLine(NamedTuple):
    """Judged supporter coach bay provision against plan line for one row."""

    coachbay_line_name: str
    coachbay_line_planned_bays: int
    coachbay_line_opened_bays: int
    coachbay_line_rate_bp: int
    coachbay_line_variance: int
    coachbay_line_verdict: str


class CoachbayBoard(NamedTuple):
    """All supporter coach bay provision against plan lines with the binding row named."""

    coachbay_lines: tuple[CoachbayLine, ...]
    coachbay_binding: str
    coachbay_overall_bp: int
    coachbay_total_variance: int


class CoachbaySummary(NamedTuple):
    """Headline supporter coach bay provision against plan summary for operators."""

    coachbay_summary_verdict: str
    coachbay_summary_binding: str
    coachbay_summary_overall_bp: int


def coachbay_board(rows: Sequence[CoachbayRow], *,
                   coachbay_floor_bp: int = 10000) -> CoachbayBoard:
    """Judge supporter coach bay provision against plan row by row against the floor."""
    coachbay_judged = judge_board(
        tuple((row.coachbay_row_name, row.coachbay_row_planned_bays,
               row.coachbay_row_opened_bays) for row in rows),
        floor_bp=coachbay_floor_bp,
        verdicts=("coachbay_shut", "coachbay_short", "coachbay_open"),
        prefix="coachbay", against_plan=True)
    return CoachbayBoard(
        tuple(CoachbayLine(*line) for line in coachbay_judged.judged_lines),
        coachbay_judged.judged_binding, coachbay_judged.judged_overall_bp,
        coachbay_judged.judged_total_diff)


def coachbay_summary(board: CoachbayBoard, *,
                   coachbay_floor_bp: int = 10000) -> CoachbaySummary:
    """Headline verdict: overall rate against the declared floor."""
    return CoachbaySummary(
        summary_verdict("coachbay", board.coachbay_overall_bp,
                        coachbay_floor_bp),
        board.coachbay_binding, board.coachbay_overall_bp)
