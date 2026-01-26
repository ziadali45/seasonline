"""Playoff expansion completion by phase.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PlayoffgrowthBoard", "PlayoffgrowthLine", "PlayoffgrowthRow",
           "PlayoffgrowthSummary", "playoffgrowth_board", "playoffgrowth_summary")


class PlayoffgrowthRow(NamedTuple):
    """Declared playoff expansion completion by phase facts for one row."""

    playoffgrowth_row_name: str
    playoffgrowth_row_milestones: int
    playoffgrowth_row_completed: int


class PlayoffgrowthLine(NamedTuple):
    """Judged playoff expansion completion by phase line for one row."""

    playoffgrowth_line_name: str
    playoffgrowth_line_milestones: int
    playoffgrowth_line_completed: int
    playoffgrowth_line_rate_bp: int
    playoffgrowth_line_shortfall: int
    playoffgrowth_line_verdict: str


class PlayoffgrowthBoard(NamedTuple):
    """All playoff expansion completion by phase lines with the binding row named."""

    playoffgrowth_lines: tuple[PlayoffgrowthLine, ...]
    playoffgrowth_binding: str
    playoffgrowth_overall_bp: int
    playoffgrowth_total_shortfall: int


class PlayoffgrowthSummary(NamedTuple):
    """Headline playoff expansion completion by phase summary for operators."""

    playoffgrowth_summary_verdict: str
    playoffgrowth_summary_binding: str
    playoffgrowth_summary_overall_bp: int


def playoffgrowth_board(rows: Sequence[PlayoffgrowthRow], *,
                   playoffgrowth_floor_bp: int = 8000) -> PlayoffgrowthBoard:
    """Judge playoff expansion completion by phase row by row against the floor."""
    playoffgrowth_judged = judge_board(
        tuple((row.playoffgrowth_row_name, row.playoffgrowth_row_milestones,
               row.playoffgrowth_row_completed) for row in rows),
        floor_bp=playoffgrowth_floor_bp,
        verdicts=("playoffgrowth_stalled", "playoffgrowth_dragging", "playoffgrowth_expanding"),
        prefix="playoffgrowth", end_to_end=True)
    return PlayoffgrowthBoard(
        tuple(PlayoffgrowthLine(*line) for line in playoffgrowth_judged.judged_lines),
        playoffgrowth_judged.judged_binding, playoffgrowth_judged.judged_overall_bp,
        playoffgrowth_judged.judged_total_diff)


def playoffgrowth_summary(board: PlayoffgrowthBoard, *,
                   playoffgrowth_floor_bp: int = 8000) -> PlayoffgrowthSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PlayoffgrowthSummary(
        summary_verdict("playoffgrowth", board.playoffgrowth_overall_bp,
                        playoffgrowth_floor_bp),
        board.playoffgrowth_binding, board.playoffgrowth_overall_bp)
