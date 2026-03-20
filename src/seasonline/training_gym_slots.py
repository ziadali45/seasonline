"""Gym slot utilisation against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GymslotBoard", "GymslotLine", "GymslotRow",
           "GymslotSummary", "gymslot_board", "gymslot_summary")


class GymslotRow(NamedTuple):
    """Declared gym slot utilisation against plan facts for one row."""

    gymslot_row_name: str
    gymslot_row_planned_slots: int
    gymslot_row_used_slots: int


class GymslotLine(NamedTuple):
    """Judged gym slot utilisation against plan line for one row."""

    gymslot_line_name: str
    gymslot_line_planned_slots: int
    gymslot_line_used_slots: int
    gymslot_line_rate_bp: int
    gymslot_line_variance: int
    gymslot_line_verdict: str


class GymslotBoard(NamedTuple):
    """All gym slot utilisation against plan lines with the binding row named."""

    gymslot_lines: tuple[GymslotLine, ...]
    gymslot_binding: str
    gymslot_overall_bp: int
    gymslot_total_variance: int


class GymslotSummary(NamedTuple):
    """Headline gym slot utilisation against plan summary for operators."""

    gymslot_summary_verdict: str
    gymslot_summary_binding: str
    gymslot_summary_overall_bp: int


def gymslot_board(rows: Sequence[GymslotRow], *,
                   gymslot_floor_bp: int = 10000) -> GymslotBoard:
    """Judge gym slot utilisation against plan row by row against the floor."""
    gymslot_judged = judge_board(
        tuple((row.gymslot_row_name, row.gymslot_row_planned_slots,
               row.gymslot_row_used_slots) for row in rows),
        floor_bp=gymslot_floor_bp,
        verdicts=("gymslot_unused", "gymslot_partial", "gymslot_used"),
        prefix="gymslot", against_plan=True)
    return GymslotBoard(
        tuple(GymslotLine(*line) for line in gymslot_judged.judged_lines),
        gymslot_judged.judged_binding, gymslot_judged.judged_overall_bp,
        gymslot_judged.judged_total_diff)


def gymslot_summary(board: GymslotBoard, *,
                   gymslot_floor_bp: int = 10000) -> GymslotSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GymslotSummary(
        summary_verdict("gymslot", board.gymslot_overall_bp,
                        gymslot_floor_bp),
        board.gymslot_binding, board.gymslot_overall_bp)
