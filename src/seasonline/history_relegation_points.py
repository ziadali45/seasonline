"""Relegation safety margin by season band.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SafetymarginBoard", "SafetymarginLine", "SafetymarginRow",
           "SafetymarginSummary", "safetymargin_board", "safetymargin_summary")


class SafetymarginRow(NamedTuple):
    """Declared relegation safety margin by season band facts for one row."""

    safetymargin_row_name: str
    safetymargin_row_points_available: int
    safetymargin_row_points_won: int


class SafetymarginLine(NamedTuple):
    """Judged relegation safety margin by season band line for one row."""

    safetymargin_line_name: str
    safetymargin_line_points_available: int
    safetymargin_line_points_won: int
    safetymargin_line_rate_bp: int
    safetymargin_line_failed: int
    safetymargin_line_verdict: str


class SafetymarginBoard(NamedTuple):
    """All relegation safety margin by season band lines with the binding row named."""

    safetymargin_lines: tuple[SafetymarginLine, ...]
    safetymargin_binding: str
    safetymargin_overall_bp: int
    safetymargin_total_failed: int


class SafetymarginSummary(NamedTuple):
    """Headline relegation safety margin by season band summary for operators."""

    safetymargin_summary_verdict: str
    safetymargin_summary_binding: str
    safetymargin_summary_overall_bp: int


def safetymargin_board(rows: Sequence[SafetymarginRow], *,
                   safetymargin_floor_bp: int = 5000) -> SafetymarginBoard:
    """Judge relegation safety margin by season band row by row against the floor."""
    safetymargin_judged = judge_board(
        tuple((row.safetymargin_row_name, row.safetymargin_row_points_available,
               row.safetymargin_row_points_won) for row in rows),
        floor_bp=safetymargin_floor_bp,
        verdicts=("safetymargin_down", "safetymargin_tight", "safetymargin_safe"),
        prefix="safetymargin")
    return SafetymarginBoard(
        tuple(SafetymarginLine(*line) for line in safetymargin_judged.judged_lines),
        safetymargin_judged.judged_binding, safetymargin_judged.judged_overall_bp,
        safetymargin_judged.judged_total_diff)


def safetymargin_summary(board: SafetymarginBoard, *,
                   safetymargin_floor_bp: int = 5000) -> SafetymarginSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SafetymarginSummary(
        summary_verdict("safetymargin", board.safetymargin_overall_bp,
                        safetymargin_floor_bp),
        board.safetymargin_binding, board.safetymargin_overall_bp)
