"""Mascot appearance delivery against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("MascotcueBoard", "MascotcueLine", "MascotcueRow",
           "MascotcueSummary", "mascotcue_board", "mascotcue_summary")


class MascotcueRow(NamedTuple):
    """Declared mascot appearance delivery against plan facts for one row."""

    mascotcue_row_name: str
    mascotcue_row_planned_appearances: int
    mascotcue_row_delivered_appearances: int


class MascotcueLine(NamedTuple):
    """Judged mascot appearance delivery against plan line for one row."""

    mascotcue_line_name: str
    mascotcue_line_planned_appearances: int
    mascotcue_line_delivered_appearances: int
    mascotcue_line_rate_bp: int
    mascotcue_line_variance: int
    mascotcue_line_verdict: str


class MascotcueBoard(NamedTuple):
    """All mascot appearance delivery against plan lines with the binding row named."""

    mascotcue_lines: tuple[MascotcueLine, ...]
    mascotcue_binding: str
    mascotcue_overall_bp: int
    mascotcue_total_variance: int


class MascotcueSummary(NamedTuple):
    """Headline mascot appearance delivery against plan summary for operators."""

    mascotcue_summary_verdict: str
    mascotcue_summary_binding: str
    mascotcue_summary_overall_bp: int


def mascotcue_board(rows: Sequence[MascotcueRow], *,
                   mascotcue_floor_bp: int = 10000) -> MascotcueBoard:
    """Judge mascot appearance delivery against plan row by row against the floor."""
    mascotcue_judged = judge_board(
        tuple((row.mascotcue_row_name, row.mascotcue_row_planned_appearances,
               row.mascotcue_row_delivered_appearances) for row in rows),
        floor_bp=mascotcue_floor_bp,
        verdicts=("mascotcue_missed", "mascotcue_partial", "mascotcue_delivered"),
        prefix="mascotcue", against_plan=True)
    return MascotcueBoard(
        tuple(MascotcueLine(*line) for line in mascotcue_judged.judged_lines),
        mascotcue_judged.judged_binding, mascotcue_judged.judged_overall_bp,
        mascotcue_judged.judged_total_diff)


def mascotcue_summary(board: MascotcueBoard, *,
                   mascotcue_floor_bp: int = 10000) -> MascotcueSummary:
    """Headline verdict: overall rate against the declared floor."""
    return MascotcueSummary(
        summary_verdict("mascotcue", board.mascotcue_overall_bp,
                        mascotcue_floor_bp),
        board.mascotcue_binding, board.mascotcue_overall_bp)
