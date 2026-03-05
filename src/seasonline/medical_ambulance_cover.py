"""Ambulance cover hours against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("AmbulancecoverBoard", "AmbulancecoverLine", "AmbulancecoverRow",
           "AmbulancecoverSummary", "ambulancecover_board", "ambulancecover_summary")


class AmbulancecoverRow(NamedTuple):
    """Declared ambulance cover hours against plan facts for one row."""

    ambulancecover_row_name: str
    ambulancecover_row_planned_hours: int
    ambulancecover_row_covered_hours: int


class AmbulancecoverLine(NamedTuple):
    """Judged ambulance cover hours against plan line for one row."""

    ambulancecover_line_name: str
    ambulancecover_line_planned_hours: int
    ambulancecover_line_covered_hours: int
    ambulancecover_line_rate_bp: int
    ambulancecover_line_variance: int
    ambulancecover_line_verdict: str


class AmbulancecoverBoard(NamedTuple):
    """All ambulance cover hours against plan lines with the binding row named."""

    ambulancecover_lines: tuple[AmbulancecoverLine, ...]
    ambulancecover_binding: str
    ambulancecover_overall_bp: int
    ambulancecover_total_variance: int


class AmbulancecoverSummary(NamedTuple):
    """Headline ambulance cover hours against plan summary for operators."""

    ambulancecover_summary_verdict: str
    ambulancecover_summary_binding: str
    ambulancecover_summary_overall_bp: int


def ambulancecover_board(rows: Sequence[AmbulancecoverRow], *,
                   ambulancecover_floor_bp: int = 10000) -> AmbulancecoverBoard:
    """Judge ambulance cover hours against plan row by row against the floor."""
    ambulancecover_judged = judge_board(
        tuple((row.ambulancecover_row_name, row.ambulancecover_row_planned_hours,
               row.ambulancecover_row_covered_hours) for row in rows),
        floor_bp=ambulancecover_floor_bp,
        verdicts=("ambulancecover_absent", "ambulancecover_thin", "ambulancecover_ready"),
        prefix="ambulancecover", against_plan=True)
    return AmbulancecoverBoard(
        tuple(AmbulancecoverLine(*line) for line in ambulancecover_judged.judged_lines),
        ambulancecover_judged.judged_binding, ambulancecover_judged.judged_overall_bp,
        ambulancecover_judged.judged_total_diff)


def ambulancecover_summary(board: AmbulancecoverBoard, *,
                   ambulancecover_floor_bp: int = 10000) -> AmbulancecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AmbulancecoverSummary(
        summary_verdict("ambulancecover", board.ambulancecover_overall_bp,
                        ambulancecover_floor_bp),
        board.ambulancecover_binding, board.ambulancecover_overall_bp)
