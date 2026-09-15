"""Corner flag and post checks against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CornerflagBoard", "CornerflagLine", "CornerflagRow",
           "CornerflagSummary", "cornerflag_board", "cornerflag_summary")


class CornerflagRow(NamedTuple):
    """Declared corner flag and post checks against plan facts for one row."""

    cornerflag_row_name: str
    cornerflag_row_planned_checks: int
    cornerflag_row_passed_checks: int


class CornerflagLine(NamedTuple):
    """Judged corner flag and post checks against plan line for one row."""

    cornerflag_line_name: str
    cornerflag_line_planned_checks: int
    cornerflag_line_passed_checks: int
    cornerflag_line_rate_bp: int
    cornerflag_line_variance: int
    cornerflag_line_verdict: str


class CornerflagBoard(NamedTuple):
    """All corner flag and post checks against plan lines with the binding row named."""

    cornerflag_lines: tuple[CornerflagLine, ...]
    cornerflag_binding: str
    cornerflag_overall_bp: int
    cornerflag_total_variance: int


class CornerflagSummary(NamedTuple):
    """Headline corner flag and post checks against plan summary for operators."""

    cornerflag_summary_verdict: str
    cornerflag_summary_binding: str
    cornerflag_summary_overall_bp: int


def cornerflag_board(rows: Sequence[CornerflagRow], *,
                   cornerflag_floor_bp: int = 10000) -> CornerflagBoard:
    """Judge corner flag and post checks against plan row by row against the floor."""
    cornerflag_judged = judge_board(
        tuple((row.cornerflag_row_name, row.cornerflag_row_planned_checks,
               row.cornerflag_row_passed_checks) for row in rows),
        floor_bp=cornerflag_floor_bp,
        verdicts=("cornerflag_failed", "cornerflag_partial", "cornerflag_passed"),
        prefix="cornerflag", against_plan=True)
    return CornerflagBoard(
        tuple(CornerflagLine(*line) for line in cornerflag_judged.judged_lines),
        cornerflag_judged.judged_binding, cornerflag_judged.judged_overall_bp,
        cornerflag_judged.judged_total_diff)


def cornerflag_summary(board: CornerflagBoard, *,
                   cornerflag_floor_bp: int = 10000) -> CornerflagSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CornerflagSummary(
        summary_verdict("cornerflag", board.cornerflag_overall_bp,
                        cornerflag_floor_bp),
        board.cornerflag_binding, board.cornerflag_overall_bp)
