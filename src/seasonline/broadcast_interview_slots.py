"""Broadcast interview slot fill by window.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "interviewfill_no_rows", "no interviewfill rows declared")
    refuse_range(interviewfill_floor_bp, 0, 10000, "interviewfill_floor_range",
                 "interviewfill floor", " basis points")
    judged: list[InterviewfillLine] = []
    for row in rows:
        refuse_negative("interviewfill_count_negative",
                        f"interviewfill row {row.interviewfill_row_name!r}",
                        row.interviewfill_row_slots, row.interviewfill_row_filled)
        interviewfill_rate = basis_points_of(row.interviewfill_row_filled,
                                        row.interviewfill_row_slots)
        interviewfill_diff = (row.interviewfill_row_slots
                         - row.interviewfill_row_filled)
        interviewfill_verdict = (
            "interviewfill_empty" if not row.interviewfill_row_slots
            else "interviewfill_quiet" if interviewfill_rate < interviewfill_floor_bp
            else "interviewfill_full")
        judged.append(InterviewfillLine(row.interviewfill_row_name,
                                row.interviewfill_row_slots,
                                row.interviewfill_row_filled, interviewfill_rate,
                                interviewfill_diff, interviewfill_verdict))
    interviewfill_binding_line = max(
        judged, key=lambda line: line.interviewfill_line_rate_bp)
    interviewfill_overall = basis_points_of(
        sum(row.interviewfill_row_filled for row in rows),
        sum(row.interviewfill_row_slots for row in rows))
    return InterviewfillBoard(tuple(judged),
                       interviewfill_binding_line.interviewfill_line_name,
                       interviewfill_overall,
                       sum(line.interviewfill_line_spare for line in judged))


def interviewfill_summary(board: InterviewfillBoard) -> InterviewfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    interviewfill_headline = ("interviewfill_summary_strong"
                         if board.interviewfill_overall_bp >= 8000
                         else "interviewfill_summary_watch")
    return InterviewfillSummary(interviewfill_headline, board.interviewfill_binding,
                        board.interviewfill_overall_bp)
