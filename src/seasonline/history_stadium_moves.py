"""Stadium move completion by project phase.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GroundmoveBoard", "GroundmoveLine", "GroundmoveRow",
           "GroundmoveSummary", "groundmove_board", "groundmove_summary")


class GroundmoveRow(NamedTuple):
    """Declared stadium move completion by project phase facts for one row."""

    groundmove_row_name: str
    groundmove_row_milestones: int
    groundmove_row_completed: int


class GroundmoveLine(NamedTuple):
    """Judged stadium move completion by project phase line for one row."""

    groundmove_line_name: str
    groundmove_line_milestones: int
    groundmove_line_completed: int
    groundmove_line_rate_bp: int
    groundmove_line_shortfall: int
    groundmove_line_verdict: str


class GroundmoveBoard(NamedTuple):
    """All stadium move completion by project phase lines with the binding row named."""

    groundmove_lines: tuple[GroundmoveLine, ...]
    groundmove_binding: str
    groundmove_overall_bp: int
    groundmove_total_shortfall: int


class GroundmoveSummary(NamedTuple):
    """Headline stadium move completion by project phase summary for operators."""

    groundmove_summary_verdict: str
    groundmove_summary_binding: str
    groundmove_summary_overall_bp: int


def groundmove_board(rows: Sequence[GroundmoveRow], *,
                   groundmove_floor_bp: int = 8000) -> GroundmoveBoard:
    """Judge stadium move completion by project phase row by row against the floor."""
    groundmove_judged = judge_board(
        tuple((row.groundmove_row_name, row.groundmove_row_milestones,
               row.groundmove_row_completed) for row in rows),
        floor_bp=groundmove_floor_bp,
        verdicts=("groundmove_stalled", "groundmove_dragging", "groundmove_moving"),
        prefix="groundmove", end_to_end=True)
    return GroundmoveBoard(
        tuple(GroundmoveLine(*line) for line in groundmove_judged.judged_lines),
        groundmove_judged.judged_binding, groundmove_judged.judged_overall_bp,
        groundmove_judged.judged_total_diff)


def groundmove_summary(board: GroundmoveBoard, *,
                   groundmove_floor_bp: int = 8000) -> GroundmoveSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GroundmoveSummary(
        summary_verdict("groundmove", board.groundmove_overall_bp,
                        groundmove_floor_bp),
        board.groundmove_binding, board.groundmove_overall_bp)
