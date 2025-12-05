"""Relegation safety margin by season band.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SafetymarginBoard", "SafetymarginLine", "SafetymarginRow", "SafetymarginSummary",
           "safetymargin_board", "safetymargin_summary")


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
    refuse_empty(rows, "safetymargin_no_rows", "no safetymargin rows declared")
    refuse_range(safetymargin_floor_bp, 0, 10000, "safetymargin_floor_range",
                 "safetymargin floor", " basis points")
    judged: list[SafetymarginLine] = []
    for row in rows:
        refuse_negative("safetymargin_count_negative",
                        f"safetymargin row {row.safetymargin_row_name!r}",
                        row.safetymargin_row_points_available, row.safetymargin_row_points_won)
        safetymargin_rate = basis_points_of(row.safetymargin_row_points_won,
                                        row.safetymargin_row_points_available)
        safetymargin_diff = (row.safetymargin_row_points_available
                         - row.safetymargin_row_points_won)
        safetymargin_verdict = (
            "safetymargin_down" if not row.safetymargin_row_points_available
            else "safetymargin_tight" if safetymargin_rate < safetymargin_floor_bp
            else "safetymargin_safe")
        judged.append(SafetymarginLine(row.safetymargin_row_name,
                                row.safetymargin_row_points_available,
                                row.safetymargin_row_points_won, safetymargin_rate,
                                safetymargin_diff, safetymargin_verdict))
    safetymargin_binding_line = max(
        judged, key=lambda line: line.safetymargin_line_failed)
    safetymargin_overall = basis_points_of(
        sum(row.safetymargin_row_points_won for row in rows),
        sum(row.safetymargin_row_points_available for row in rows))
    return SafetymarginBoard(tuple(judged),
                       safetymargin_binding_line.safetymargin_line_name,
                       safetymargin_overall,
                       sum(line.safetymargin_line_failed for line in judged))


def safetymargin_summary(board: SafetymarginBoard) -> SafetymarginSummary:
    """Headline verdict: overall rate against the declared floor."""
    safetymargin_headline = ("safetymargin_summary_strong"
                         if board.safetymargin_overall_bp >= 5000
                         else "safetymargin_summary_watch")
    return SafetymarginSummary(safetymargin_headline, board.safetymargin_binding,
                        board.safetymargin_overall_bp)
