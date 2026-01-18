"""Broadcast studio readiness by position.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("StudiofitBoard", "StudiofitLine", "StudiofitRow",
           "StudiofitSummary", "studiofit_board", "studiofit_summary")


class StudiofitRow(NamedTuple):
    """Declared broadcast studio readiness by position facts for one row."""

    studiofit_row_name: str
    studiofit_row_positions: int
    studiofit_row_ready: int


class StudiofitLine(NamedTuple):
    """Judged broadcast studio readiness by position line for one row."""

    studiofit_line_name: str
    studiofit_line_positions: int
    studiofit_line_ready: int
    studiofit_line_rate_bp: int
    studiofit_line_spare: int
    studiofit_line_verdict: str


class StudiofitBoard(NamedTuple):
    """All broadcast studio readiness by position lines with the binding row named."""

    studiofit_lines: tuple[StudiofitLine, ...]
    studiofit_binding: str
    studiofit_overall_bp: int
    studiofit_total_spare: int


class StudiofitSummary(NamedTuple):
    """Headline broadcast studio readiness by position summary for operators."""

    studiofit_summary_verdict: str
    studiofit_summary_binding: str
    studiofit_summary_overall_bp: int


def studiofit_board(rows: Sequence[StudiofitRow], *,
                   studiofit_floor_bp: int = 9000) -> StudiofitBoard:
    """Judge broadcast studio readiness by position row by row against the floor."""
    studiofit_judged = judge_board(
        tuple((row.studiofit_row_name, row.studiofit_row_positions,
               row.studiofit_row_ready) for row in rows),
        floor_bp=studiofit_floor_bp,
        verdicts=("studiofit_empty", "studiofit_partial", "studiofit_ready"),
        prefix="studiofit", binding_by_rate=True)
    return StudiofitBoard(
        tuple(StudiofitLine(*line) for line in studiofit_judged.judged_lines),
        studiofit_judged.judged_binding, studiofit_judged.judged_overall_bp,
        studiofit_judged.judged_total_diff)


def studiofit_summary(board: StudiofitBoard, *,
                   studiofit_floor_bp: int = 9000) -> StudiofitSummary:
    """Headline verdict: overall rate against the declared floor."""
    return StudiofitSummary(
        summary_verdict("studiofit", board.studiofit_overall_bp,
                        studiofit_floor_bp),
        board.studiofit_binding, board.studiofit_overall_bp)
