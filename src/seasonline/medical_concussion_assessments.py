"""Concussion assessment completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("ConcussioncheckBoard", "ConcussioncheckLine", "ConcussioncheckRow",
           "ConcussioncheckSummary", "concussioncheck_board", "concussioncheck_summary")


class ConcussioncheckRow(NamedTuple):
    """Declared concussion assessment completion against plan facts for one row."""

    concussioncheck_row_name: str
    concussioncheck_row_planned_assessments: int
    concussioncheck_row_completed_assessments: int


class ConcussioncheckLine(NamedTuple):
    """Judged concussion assessment completion against plan line for one row."""

    concussioncheck_line_name: str
    concussioncheck_line_planned_assessments: int
    concussioncheck_line_completed_assessments: int
    concussioncheck_line_rate_bp: int
    concussioncheck_line_variance: int
    concussioncheck_line_verdict: str


class ConcussioncheckBoard(NamedTuple):
    """All concussion assessment completion against plan lines with the binding row named."""

    concussioncheck_lines: tuple[ConcussioncheckLine, ...]
    concussioncheck_binding: str
    concussioncheck_overall_bp: int
    concussioncheck_total_variance: int


class ConcussioncheckSummary(NamedTuple):
    """Headline concussion assessment completion against plan summary for operators."""

    concussioncheck_summary_verdict: str
    concussioncheck_summary_binding: str
    concussioncheck_summary_overall_bp: int


def concussioncheck_board(rows: Sequence[ConcussioncheckRow], *,
                   concussioncheck_floor_bp: int = 10000) -> ConcussioncheckBoard:
    """Judge concussion assessment completion against plan row by row against the floor."""
    concussioncheck_judged = judge_board(
        tuple((row.concussioncheck_row_name, row.concussioncheck_row_planned_assessments,
               row.concussioncheck_row_completed_assessments) for row in rows),
        floor_bp=concussioncheck_floor_bp,
        verdicts=("concussioncheck_missed", "concussioncheck_partial", "concussioncheck_complete"),
        prefix="concussioncheck", against_plan=True)
    return ConcussioncheckBoard(
        tuple(ConcussioncheckLine(*line) for line in concussioncheck_judged.judged_lines),
        concussioncheck_judged.judged_binding, concussioncheck_judged.judged_overall_bp,
        concussioncheck_judged.judged_total_diff)


def concussioncheck_summary(board: ConcussioncheckBoard, *,
                   concussioncheck_floor_bp: int = 10000) -> ConcussioncheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ConcussioncheckSummary(
        summary_verdict("concussioncheck", board.concussioncheck_overall_bp,
                        concussioncheck_floor_bp),
        board.concussioncheck_binding, board.concussioncheck_overall_bp)
