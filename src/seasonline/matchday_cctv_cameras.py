"""CCTV camera availability against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CctvcoverBoard", "CctvcoverLine", "CctvcoverRow",
           "CctvcoverSummary", "cctvcover_board", "cctvcover_summary")


class CctvcoverRow(NamedTuple):
    """Declared cctv camera availability against plan facts for one row."""

    cctvcover_row_name: str
    cctvcover_row_planned_cameras: int
    cctvcover_row_working_cameras: int


class CctvcoverLine(NamedTuple):
    """Judged cctv camera availability against plan line for one row."""

    cctvcover_line_name: str
    cctvcover_line_planned_cameras: int
    cctvcover_line_working_cameras: int
    cctvcover_line_rate_bp: int
    cctvcover_line_variance: int
    cctvcover_line_verdict: str


class CctvcoverBoard(NamedTuple):
    """All cctv camera availability against plan lines with the binding row named."""

    cctvcover_lines: tuple[CctvcoverLine, ...]
    cctvcover_binding: str
    cctvcover_overall_bp: int
    cctvcover_total_variance: int


class CctvcoverSummary(NamedTuple):
    """Headline cctv camera availability against plan summary for operators."""

    cctvcover_summary_verdict: str
    cctvcover_summary_binding: str
    cctvcover_summary_overall_bp: int


def cctvcover_board(rows: Sequence[CctvcoverRow], *,
                   cctvcover_floor_bp: int = 10000) -> CctvcoverBoard:
    """Judge cctv camera availability against plan row by row against the floor."""
    cctvcover_judged = judge_board(
        tuple((row.cctvcover_row_name, row.cctvcover_row_planned_cameras,
               row.cctvcover_row_working_cameras) for row in rows),
        floor_bp=cctvcover_floor_bp,
        verdicts=("cctvcover_dark", "cctvcover_thin", "cctvcover_live"),
        prefix="cctvcover", against_plan=True)
    return CctvcoverBoard(
        tuple(CctvcoverLine(*line) for line in cctvcover_judged.judged_lines),
        cctvcover_judged.judged_binding, cctvcover_judged.judged_overall_bp,
        cctvcover_judged.judged_total_diff)


def cctvcover_summary(board: CctvcoverBoard, *,
                   cctvcover_floor_bp: int = 10000) -> CctvcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CctvcoverSummary(
        summary_verdict("cctvcover", board.cctvcover_overall_bp,
                        cctvcover_floor_bp),
        board.cctvcover_binding, board.cctvcover_overall_bp)
