"""Incident reporting completeness by venue.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "reportcover_no_rows", "no reportcover rows declared")
    refuse_range(reportcover_floor_bp, 0, 10000, "reportcover_floor_range",
                 "reportcover floor", " basis points")
    judged: list[ReportcoverLine] = []
    for row in rows:
        refuse_negative("reportcover_count_negative",
                        f"reportcover row {row.reportcover_row_name!r}",
                        row.reportcover_row_incidents, row.reportcover_row_reported)
        reportcover_rate = basis_points_of(row.reportcover_row_reported,
                                        row.reportcover_row_incidents)
        reportcover_diff = (row.reportcover_row_incidents
                         - row.reportcover_row_reported)
        reportcover_verdict = (
            "reportcover_silent" if not row.reportcover_row_incidents
            else "reportcover_partial" if reportcover_rate < reportcover_floor_bp
            else "reportcover_complete")
        judged.append(ReportcoverLine(row.reportcover_row_name,
                                row.reportcover_row_incidents,
                                row.reportcover_row_reported, reportcover_rate,
                                reportcover_diff, reportcover_verdict))
    reportcover_binding_line = max(
        judged, key=lambda line: line.reportcover_line_failed)
    reportcover_overall = basis_points_of(
        sum(row.reportcover_row_reported for row in rows),
        sum(row.reportcover_row_incidents for row in rows))
    return ReportcoverBoard(tuple(judged),
                       reportcover_binding_line.reportcover_line_name,
                       reportcover_overall,
                       sum(line.reportcover_line_failed for line in judged))


def reportcover_summary(board: ReportcoverBoard) -> ReportcoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    reportcover_headline = ("reportcover_summary_strong"
                         if board.reportcover_overall_bp >= 9000
                         else "reportcover_summary_watch")
    return ReportcoverSummary(reportcover_headline, board.reportcover_binding,
                        board.reportcover_overall_bp)
