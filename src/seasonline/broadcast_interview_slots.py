"""Broadcast interview slot fill by window.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("InterviewfillBoard", "InterviewfillLine", "InterviewfillRow",
           "InterviewfillSummary", "interviewfill_board", "interviewfill_summary")


class InterviewfillRow(NamedTuple):
    """Declared broadcast interview slot fill by window facts for one row."""

    interviewfill_row_name: str
    interviewfill_row_slots: int
    interviewfill_row_filled: int


class InterviewfillLine(NamedTuple):
    """Judged broadcast interview slot fill by window line for one row."""

    interviewfill_line_name: str
    interviewfill_line_slots: int
    interviewfill_line_filled: int
    interviewfill_line_rate_bp: int
    interviewfill_line_spare: int
    interviewfill_line_verdict: str


class InterviewfillBoard(NamedTuple):
    """All broadcast interview slot fill by window lines with the binding row named."""

    interviewfill_lines: tuple[InterviewfillLine, ...]
    interviewfill_binding: str
    interviewfill_overall_bp: int
    interviewfill_total_spare: int


class InterviewfillSummary(NamedTuple):
    """Headline broadcast interview slot fill by window summary for operators."""

    interviewfill_summary_verdict: str
    interviewfill_summary_binding: str
    interviewfill_summary_overall_bp: int


def interviewfill_board(rows: Sequence[InterviewfillRow], *,
                   interviewfill_floor_bp: int = 8000) -> InterviewfillBoard:
    """Judge broadcast interview slot fill by window row by row against the floor."""
    interviewfill_judged = judge_board(
        tuple((row.interviewfill_row_name, row.interviewfill_row_slots,
               row.interviewfill_row_filled) for row in rows),
        floor_bp=interviewfill_floor_bp,
        verdicts=("interviewfill_empty", "interviewfill_quiet", "interviewfill_full"),
        prefix="interviewfill", binding_by_rate=True)
    return InterviewfillBoard(
        tuple(InterviewfillLine(*line) for line in interviewfill_judged.judged_lines),
        interviewfill_judged.judged_binding, interviewfill_judged.judged_overall_bp,
        interviewfill_judged.judged_total_diff)


def interviewfill_summary(board: InterviewfillBoard, *,
                   interviewfill_floor_bp: int = 8000) -> InterviewfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return InterviewfillSummary(
        summary_verdict("interviewfill", board.interviewfill_overall_bp,
                        interviewfill_floor_bp),
        board.interviewfill_binding, board.interviewfill_overall_bp)
