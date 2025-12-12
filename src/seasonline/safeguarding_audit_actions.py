"""Safeguarding audit action closure by theme.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("AuditclosureBoard", "AuditclosureLine", "AuditclosureRow",
           "AuditclosureSummary", "auditclosure_board", "auditclosure_summary")


class AuditclosureRow(NamedTuple):
    """Declared safeguarding audit action closure by theme facts for one row."""

    auditclosure_row_name: str
    auditclosure_row_actions: int
    auditclosure_row_closed: int


class AuditclosureLine(NamedTuple):
    """Judged safeguarding audit action closure by theme line for one row."""

    auditclosure_line_name: str
    auditclosure_line_actions: int
    auditclosure_line_closed: int
    auditclosure_line_rate_bp: int
    auditclosure_line_shortfall: int
    auditclosure_line_verdict: str


class AuditclosureBoard(NamedTuple):
    """All safeguarding audit action closure by theme lines with the binding row named."""

    auditclosure_lines: tuple[AuditclosureLine, ...]
    auditclosure_binding: str
    auditclosure_overall_bp: int
    auditclosure_total_shortfall: int


class AuditclosureSummary(NamedTuple):
    """Headline safeguarding audit action closure by theme summary for operators."""

    auditclosure_summary_verdict: str
    auditclosure_summary_binding: str
    auditclosure_summary_overall_bp: int


def auditclosure_board(rows: Sequence[AuditclosureRow], *,
                   auditclosure_floor_bp: int = 8500) -> AuditclosureBoard:
    """Judge safeguarding audit action closure by theme row by row against the floor."""
    refuse_empty(rows, "auditclosure_no_rows", "no auditclosure rows declared")
    refuse_range(auditclosure_floor_bp, 0, 10000, "auditclosure_floor_range",
                 "auditclosure floor", " basis points")
    judged: list[AuditclosureLine] = []
    for row in rows:
        refuse_negative("auditclosure_count_negative",
                        f"auditclosure row {row.auditclosure_row_name!r}",
                        row.auditclosure_row_actions, row.auditclosure_row_closed)
        auditclosure_rate = basis_points_of(row.auditclosure_row_closed,
                                        row.auditclosure_row_actions)
        auditclosure_diff = (row.auditclosure_row_actions
                         - row.auditclosure_row_closed)
        auditclosure_verdict = (
            "auditclosure_open" if not row.auditclosure_row_actions
            else "auditclosure_dragging" if auditclosure_rate < auditclosure_floor_bp
            else "auditclosure_closing")
        judged.append(AuditclosureLine(row.auditclosure_row_name,
                                row.auditclosure_row_actions,
                                row.auditclosure_row_closed, auditclosure_rate,
                                auditclosure_diff, auditclosure_verdict))
    auditclosure_binding_line = max(
        judged, key=lambda line: line.auditclosure_line_shortfall)
    auditclosure_overall = basis_points_of(rows[-1].auditclosure_row_closed,
                                       rows[0].auditclosure_row_actions)
    return AuditclosureBoard(tuple(judged),
                       auditclosure_binding_line.auditclosure_line_name,
                       auditclosure_overall,
                       sum(line.auditclosure_line_shortfall for line in judged))


def auditclosure_summary(board: AuditclosureBoard) -> AuditclosureSummary:
    """Headline verdict: overall rate against the declared floor."""
    auditclosure_headline = ("auditclosure_summary_strong"
                         if board.auditclosure_overall_bp >= 8500
                         else "auditclosure_summary_watch")
    return AuditclosureSummary(auditclosure_headline, board.auditclosure_binding,
                        board.auditclosure_overall_bp)
