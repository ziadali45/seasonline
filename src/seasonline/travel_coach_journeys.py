"""Team coach journey completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CoachjourneyBoard", "CoachjourneyLine", "CoachjourneyRow",
           "CoachjourneySummary", "coachjourney_board", "coachjourney_summary")


class CoachjourneyRow(NamedTuple):
    """Declared team coach journey completion against plan facts for one row."""

    coachjourney_row_name: str
    coachjourney_row_planned_journeys: int
    coachjourney_row_completed_journeys: int


class CoachjourneyLine(NamedTuple):
    """Judged team coach journey completion against plan line for one row."""

    coachjourney_line_name: str
    coachjourney_line_planned_journeys: int
    coachjourney_line_completed_journeys: int
    coachjourney_line_rate_bp: int
    coachjourney_line_variance: int
    coachjourney_line_verdict: str


class CoachjourneyBoard(NamedTuple):
    """All team coach journey completion against plan lines with the binding row named."""

    coachjourney_lines: tuple[CoachjourneyLine, ...]
    coachjourney_binding: str
    coachjourney_overall_bp: int
    coachjourney_total_variance: int


class CoachjourneySummary(NamedTuple):
    """Headline team coach journey completion against plan summary for operators."""

    coachjourney_summary_verdict: str
    coachjourney_summary_binding: str
    coachjourney_summary_overall_bp: int


def coachjourney_board(rows: Sequence[CoachjourneyRow], *,
                   coachjourney_floor_bp: int = 10000) -> CoachjourneyBoard:
    """Judge team coach journey completion against plan row by row against the floor."""
    coachjourney_judged = judge_board(
        tuple((row.coachjourney_row_name, row.coachjourney_row_planned_journeys,
               row.coachjourney_row_completed_journeys) for row in rows),
        floor_bp=coachjourney_floor_bp,
        verdicts=("coachjourney_missed", "coachjourney_partial", "coachjourney_complete"),
        prefix="coachjourney", against_plan=True)
    return CoachjourneyBoard(
        tuple(CoachjourneyLine(*line) for line in coachjourney_judged.judged_lines),
        coachjourney_judged.judged_binding, coachjourney_judged.judged_overall_bp,
        coachjourney_judged.judged_total_diff)


def coachjourney_summary(board: CoachjourneyBoard, *,
                   coachjourney_floor_bp: int = 10000) -> CoachjourneySummary:
    """Headline verdict: overall rate against the declared floor."""
    return CoachjourneySummary(
        summary_verdict("coachjourney", board.coachjourney_overall_bp,
                        coachjourney_floor_bp),
        board.coachjourney_binding, board.coachjourney_overall_bp)
