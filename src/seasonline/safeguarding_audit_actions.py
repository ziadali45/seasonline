"""Safeguarding audit action closure by theme.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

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
    auditclosure_judged = judge_board(
        tuple((row.auditclosure_row_name, row.auditclosure_row_actions,
               row.auditclosure_row_closed) for row in rows),
        floor_bp=auditclosure_floor_bp,
        verdicts=("auditclosure_open", "auditclosure_dragging", "auditclosure_closing"),
        prefix="auditclosure", end_to_end=True)
    return AuditclosureBoard(
        tuple(AuditclosureLine(*line) for line in auditclosure_judged.judged_lines),
        auditclosure_judged.judged_binding, auditclosure_judged.judged_overall_bp,
        auditclosure_judged.judged_total_diff)


def auditclosure_summary(board: AuditclosureBoard, *,
                   auditclosure_floor_bp: int = 8500) -> AuditclosureSummary:
    """Headline verdict: overall rate against the declared floor."""
    return AuditclosureSummary(
        summary_verdict("auditclosure", board.auditclosure_overall_bp,
                        auditclosure_floor_bp),
        board.auditclosure_binding, board.auditclosure_overall_bp)
