"""Concourse kiosk staffing against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("KioskcoverBoard", "KioskcoverLine", "KioskcoverRow",
           "KioskcoverSummary", "kioskcover_board", "kioskcover_summary")


class KioskcoverRow(NamedTuple):
    """Declared concourse kiosk staffing against plan facts for one row."""

    kioskcover_row_name: str
    kioskcover_row_planned_kiosks: int
    kioskcover_row_staffed_kiosks: int


class KioskcoverLine(NamedTuple):
    """Judged concourse kiosk staffing against plan line for one row."""

    kioskcover_line_name: str
    kioskcover_line_planned_kiosks: int
    kioskcover_line_staffed_kiosks: int
    kioskcover_line_rate_bp: int
    kioskcover_line_variance: int
    kioskcover_line_verdict: str


class KioskcoverBoard(NamedTuple):
    """All concourse kiosk staffing against plan lines with the binding row named."""

    kioskcover_lines: tuple[KioskcoverLine, ...]
    kioskcover_binding: str
    kioskcover_overall_bp: int
    kioskcover_total_variance: int


class KioskcoverSummary(NamedTuple):
    """Headline concourse kiosk staffing against plan summary for operators."""

    kioskcover_summary_verdict: str
    kioskcover_summary_binding: str
    kioskcover_summary_overall_bp: int


def kioskcover_board(rows: Sequence[KioskcoverRow], *,
                   kioskcover_floor_bp: int = 10000) -> KioskcoverBoard:
    """Judge concourse kiosk staffing against plan row by row against the floor."""
    kioskcover_judged = judge_board(
        tuple((row.kioskcover_row_name, row.kioskcover_row_planned_kiosks,
               row.kioskcover_row_staffed_kiosks) for row in rows),
        floor_bp=kioskcover_floor_bp,
        verdicts=("kioskcover_dark", "kioskcover_thin", "kioskcover_ready"),
        prefix="kioskcover", against_plan=True)
    return KioskcoverBoard(
        tuple(KioskcoverLine(*line) for line in kioskcover_judged.judged_lines),
        kioskcover_judged.judged_binding, kioskcover_judged.judged_overall_bp,
        kioskcover_judged.judged_total_diff)


def kioskcover_summary(board: KioskcoverBoard, *,
                   kioskcover_floor_bp: int = 10000) -> KioskcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return KioskcoverSummary(
        summary_verdict("kioskcover", board.kioskcover_overall_bp,
                        kioskcover_floor_bp),
        board.kioskcover_binding, board.kioskcover_overall_bp)
