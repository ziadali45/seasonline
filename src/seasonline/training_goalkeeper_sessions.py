"""Goalkeeper session delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("KeepersessionBoard", "KeepersessionLine", "KeepersessionRow",
           "KeepersessionSummary", "keepersession_board", "keepersession_summary")


class KeepersessionRow(NamedTuple):
    """Declared goalkeeper session delivery against plan facts for one row."""

    keepersession_row_name: str
    keepersession_row_planned_sessions: int
    keepersession_row_delivered_sessions: int


class KeepersessionLine(NamedTuple):
    """Judged goalkeeper session delivery against plan line for one row."""

    keepersession_line_name: str
    keepersession_line_planned_sessions: int
    keepersession_line_delivered_sessions: int
    keepersession_line_rate_bp: int
    keepersession_line_variance: int
    keepersession_line_verdict: str


class KeepersessionBoard(NamedTuple):
    """All goalkeeper session delivery against plan lines with the binding row named."""

    keepersession_lines: tuple[KeepersessionLine, ...]
    keepersession_binding: str
    keepersession_overall_bp: int
    keepersession_total_variance: int


class KeepersessionSummary(NamedTuple):
    """Headline goalkeeper session delivery against plan summary for operators."""

    keepersession_summary_verdict: str
    keepersession_summary_binding: str
    keepersession_summary_overall_bp: int


def keepersession_board(rows: Sequence[KeepersessionRow], *,
                   keepersession_floor_bp: int = 10000) -> KeepersessionBoard:
    """Judge goalkeeper session delivery against plan row by row against the floor."""
    keepersession_judged = judge_board(
        tuple((row.keepersession_row_name, row.keepersession_row_planned_sessions,
               row.keepersession_row_delivered_sessions) for row in rows),
        floor_bp=keepersession_floor_bp,
        verdicts=("keepersession_missed", "keepersession_partial", "keepersession_delivered"),
        prefix="keepersession", against_plan=True)
    return KeepersessionBoard(
        tuple(KeepersessionLine(*line) for line in keepersession_judged.judged_lines),
        keepersession_judged.judged_binding, keepersession_judged.judged_overall_bp,
        keepersession_judged.judged_total_diff)


def keepersession_summary(board: KeepersessionBoard, *,
                   keepersession_floor_bp: int = 10000) -> KeepersessionSummary:
    """Headline verdict: overall rate against the declared floor."""
    return KeepersessionSummary(
        summary_verdict("keepersession", board.keepersession_overall_bp,
                        keepersession_floor_bp),
        board.keepersession_binding, board.keepersession_overall_bp)
