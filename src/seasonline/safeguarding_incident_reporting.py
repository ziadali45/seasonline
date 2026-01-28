"""Incident reporting completeness by venue.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ReportcoverBoard", "ReportcoverLine", "ReportcoverRow",
           "ReportcoverSummary", "reportcover_board", "reportcover_summary")


class ReportcoverRow(NamedTuple):
    """Declared incident reporting completeness by venue facts for one row."""

    reportcover_row_name: str
    reportcover_row_incidents: int
    reportcover_row_reported: int


class ReportcoverLine(NamedTuple):
    """Judged incident reporting completeness by venue line for one row."""

    reportcover_line_name: str
    reportcover_line_incidents: int
    reportcover_line_reported: int
    reportcover_line_rate_bp: int
    reportcover_line_failed: int
    reportcover_line_verdict: str


class ReportcoverBoard(NamedTuple):
    """All incident reporting completeness by venue lines with the binding row named."""

    reportcover_lines: tuple[ReportcoverLine, ...]
    reportcover_binding: str
    reportcover_overall_bp: int
    reportcover_total_failed: int


class ReportcoverSummary(NamedTuple):
    """Headline incident reporting completeness by venue summary for operators."""

    reportcover_summary_verdict: str
    reportcover_summary_binding: str
    reportcover_summary_overall_bp: int


def reportcover_board(rows: Sequence[ReportcoverRow], *,
                   reportcover_floor_bp: int = 9000) -> ReportcoverBoard:
    """Judge incident reporting completeness by venue row by row against the floor."""
    reportcover_judged = judge_board(
        tuple((row.reportcover_row_name, row.reportcover_row_incidents,
               row.reportcover_row_reported) for row in rows),
        floor_bp=reportcover_floor_bp,
        verdicts=("reportcover_silent", "reportcover_partial", "reportcover_complete"),
        prefix="reportcover")
    return ReportcoverBoard(
        tuple(ReportcoverLine(*line) for line in reportcover_judged.judged_lines),
        reportcover_judged.judged_binding, reportcover_judged.judged_overall_bp,
        reportcover_judged.judged_total_diff)


def reportcover_summary(board: ReportcoverBoard, *,
                   reportcover_floor_bp: int = 9000) -> ReportcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ReportcoverSummary(
        summary_verdict("reportcover", board.reportcover_overall_bp,
                        reportcover_floor_bp),
        board.reportcover_binding, board.reportcover_overall_bp)
