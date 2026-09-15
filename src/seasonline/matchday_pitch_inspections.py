"""Pitch inspection completion against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PitchcheckBoard", "PitchcheckLine", "PitchcheckRow",
           "PitchcheckSummary", "pitchcheck_board", "pitchcheck_summary")


class PitchcheckRow(NamedTuple):
    """Declared pitch inspection completion against plan facts for one row."""

    pitchcheck_row_name: str
    pitchcheck_row_planned_inspections: int
    pitchcheck_row_held_inspections: int


class PitchcheckLine(NamedTuple):
    """Judged pitch inspection completion against plan line for one row."""

    pitchcheck_line_name: str
    pitchcheck_line_planned_inspections: int
    pitchcheck_line_held_inspections: int
    pitchcheck_line_rate_bp: int
    pitchcheck_line_variance: int
    pitchcheck_line_verdict: str


class PitchcheckBoard(NamedTuple):
    """All pitch inspection completion against plan lines with the binding row named."""

    pitchcheck_lines: tuple[PitchcheckLine, ...]
    pitchcheck_binding: str
    pitchcheck_overall_bp: int
    pitchcheck_total_variance: int


class PitchcheckSummary(NamedTuple):
    """Headline pitch inspection completion against plan summary for operators."""

    pitchcheck_summary_verdict: str
    pitchcheck_summary_binding: str
    pitchcheck_summary_overall_bp: int


def pitchcheck_board(rows: Sequence[PitchcheckRow], *,
                   pitchcheck_floor_bp: int = 10000) -> PitchcheckBoard:
    """Judge pitch inspection completion against plan row by row against the floor."""
    pitchcheck_judged = judge_board(
        tuple((row.pitchcheck_row_name, row.pitchcheck_row_planned_inspections,
               row.pitchcheck_row_held_inspections) for row in rows),
        floor_bp=pitchcheck_floor_bp,
        verdicts=("pitchcheck_missed", "pitchcheck_partial", "pitchcheck_held"),
        prefix="pitchcheck", against_plan=True)
    return PitchcheckBoard(
        tuple(PitchcheckLine(*line) for line in pitchcheck_judged.judged_lines),
        pitchcheck_judged.judged_binding, pitchcheck_judged.judged_overall_bp,
        pitchcheck_judged.judged_total_diff)


def pitchcheck_summary(board: PitchcheckBoard, *,
                   pitchcheck_floor_bp: int = 10000) -> PitchcheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PitchcheckSummary(
        summary_verdict("pitchcheck", board.pitchcheck_overall_bp,
                        pitchcheck_floor_bp),
        board.pitchcheck_binding, board.pitchcheck_overall_bp)
