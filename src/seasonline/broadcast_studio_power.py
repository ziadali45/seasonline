"""Broadcast studio power reserve against load.

Judged in integer cents, with the largest gap named and the
total shortfall stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("StudiopowerBoard", "StudiopowerLine", "StudiopowerRow",
           "StudiopowerSummary", "studiopower_board", "studiopower_summary")


class StudiopowerRow(NamedTuple):
    """Declared broadcast studio power reserve against load facts for one row."""

    studiopower_row_name: str
    studiopower_row_load_cents: int
    studiopower_row_reserved_cents: int


class StudiopowerLine(NamedTuple):
    """Judged broadcast studio power reserve against load line for one row."""

    studiopower_line_name: str
    studiopower_line_load_cents: int
    studiopower_line_reserved_cents: int
    studiopower_line_rate_bp: int
    studiopower_line_gap_cents: int
    studiopower_line_verdict: str


class StudiopowerBoard(NamedTuple):
    """All broadcast studio power reserve against load lines with the binding row named."""

    studiopower_lines: tuple[StudiopowerLine, ...]
    studiopower_binding: str
    studiopower_overall_bp: int
    studiopower_total_gap_cents: int


class StudiopowerSummary(NamedTuple):
    """Headline broadcast studio power reserve against load summary for operators."""

    studiopower_summary_verdict: str
    studiopower_summary_binding: str
    studiopower_summary_overall_bp: int


def studiopower_board(rows: Sequence[StudiopowerRow], *,
                   studiopower_floor_bp: int = 9000) -> StudiopowerBoard:
    """Judge broadcast studio power reserve against load row by row against the floor."""
    studiopower_judged = judge_board(
        tuple((row.studiopower_row_name, row.studiopower_row_load_cents,
               row.studiopower_row_reserved_cents) for row in rows),
        floor_bp=studiopower_floor_bp,
        verdicts=("studiopower_unpowered", "studiopower_tight",
                  "studiopower_reserved"),
        prefix="studiopower")
    return StudiopowerBoard(
        tuple(StudiopowerLine(*line) for line in studiopower_judged.judged_lines),
        studiopower_judged.judged_binding, studiopower_judged.judged_overall_bp,
        studiopower_judged.judged_total_diff)


def studiopower_summary(board: StudiopowerBoard, *,
                   studiopower_floor_bp: int = 9000) -> StudiopowerSummary:
    """Headline verdict: overall rate against the declared floor."""
    return StudiopowerSummary(
        summary_verdict("studiopower", board.studiopower_overall_bp,
                        studiopower_floor_bp),
        board.studiopower_binding, board.studiopower_overall_bp)
