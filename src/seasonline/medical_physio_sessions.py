"""Physio session delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PhysiosessionBoard", "PhysiosessionLine", "PhysiosessionRow",
           "PhysiosessionSummary", "physiosession_board", "physiosession_summary")


class PhysiosessionRow(NamedTuple):
    """Declared physio session delivery against plan facts for one row."""

    physiosession_row_name: str
    physiosession_row_planned_sessions: int
    physiosession_row_delivered_sessions: int


class PhysiosessionLine(NamedTuple):
    """Judged physio session delivery against plan line for one row."""

    physiosession_line_name: str
    physiosession_line_planned_sessions: int
    physiosession_line_delivered_sessions: int
    physiosession_line_rate_bp: int
    physiosession_line_variance: int
    physiosession_line_verdict: str


class PhysiosessionBoard(NamedTuple):
    """All physio session delivery against plan lines with the binding row named."""

    physiosession_lines: tuple[PhysiosessionLine, ...]
    physiosession_binding: str
    physiosession_overall_bp: int
    physiosession_total_variance: int


class PhysiosessionSummary(NamedTuple):
    """Headline physio session delivery against plan summary for operators."""

    physiosession_summary_verdict: str
    physiosession_summary_binding: str
    physiosession_summary_overall_bp: int


def physiosession_board(rows: Sequence[PhysiosessionRow], *,
                   physiosession_floor_bp: int = 10000) -> PhysiosessionBoard:
    """Judge physio session delivery against plan row by row against the floor."""
    physiosession_judged = judge_board(
        tuple((row.physiosession_row_name, row.physiosession_row_planned_sessions,
               row.physiosession_row_delivered_sessions) for row in rows),
        floor_bp=physiosession_floor_bp,
        verdicts=("physiosession_missed", "physiosession_partial", "physiosession_delivered"),
        prefix="physiosession", against_plan=True)
    return PhysiosessionBoard(
        tuple(PhysiosessionLine(*line) for line in physiosession_judged.judged_lines),
        physiosession_judged.judged_binding, physiosession_judged.judged_overall_bp,
        physiosession_judged.judged_total_diff)


def physiosession_summary(board: PhysiosessionBoard, *,
                   physiosession_floor_bp: int = 10000) -> PhysiosessionSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PhysiosessionSummary(
        summary_verdict("physiosession", board.physiosession_overall_bp,
                        physiosession_floor_bp),
        board.physiosession_binding, board.physiosession_overall_bp)
