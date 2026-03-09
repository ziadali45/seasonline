"""Vaccination record currency against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("VaccinerecordBoard", "VaccinerecordLine", "VaccinerecordRow",
           "VaccinerecordSummary", "vaccinerecord_board", "vaccinerecord_summary")


class VaccinerecordRow(NamedTuple):
    """Declared vaccination record currency against plan facts for one row."""

    vaccinerecord_row_name: str
    vaccinerecord_row_planned_records: int
    vaccinerecord_row_current_records: int


class VaccinerecordLine(NamedTuple):
    """Judged vaccination record currency against plan line for one row."""

    vaccinerecord_line_name: str
    vaccinerecord_line_planned_records: int
    vaccinerecord_line_current_records: int
    vaccinerecord_line_rate_bp: int
    vaccinerecord_line_variance: int
    vaccinerecord_line_verdict: str


class VaccinerecordBoard(NamedTuple):
    """All vaccination record currency against plan lines with the binding row named."""

    vaccinerecord_lines: tuple[VaccinerecordLine, ...]
    vaccinerecord_binding: str
    vaccinerecord_overall_bp: int
    vaccinerecord_total_variance: int


class VaccinerecordSummary(NamedTuple):
    """Headline vaccination record currency against plan summary for operators."""

    vaccinerecord_summary_verdict: str
    vaccinerecord_summary_binding: str
    vaccinerecord_summary_overall_bp: int


def vaccinerecord_board(rows: Sequence[VaccinerecordRow], *,
                   vaccinerecord_floor_bp: int = 10000) -> VaccinerecordBoard:
    """Judge vaccination record currency against plan row by row against the floor."""
    vaccinerecord_judged = judge_board(
        tuple((row.vaccinerecord_row_name, row.vaccinerecord_row_planned_records,
               row.vaccinerecord_row_current_records) for row in rows),
        floor_bp=vaccinerecord_floor_bp,
        verdicts=("vaccinerecord_stale", "vaccinerecord_partial", "vaccinerecord_current"),
        prefix="vaccinerecord", against_plan=True)
    return VaccinerecordBoard(
        tuple(VaccinerecordLine(*line) for line in vaccinerecord_judged.judged_lines),
        vaccinerecord_judged.judged_binding, vaccinerecord_judged.judged_overall_bp,
        vaccinerecord_judged.judged_total_diff)


def vaccinerecord_summary(board: VaccinerecordBoard, *,
                   vaccinerecord_floor_bp: int = 10000) -> VaccinerecordSummary:
    """Headline verdict: overall rate against the declared floor."""
    return VaccinerecordSummary(
        summary_verdict("vaccinerecord", board.vaccinerecord_overall_bp,
                        vaccinerecord_floor_bp),
        board.vaccinerecord_binding, board.vaccinerecord_overall_bp)
