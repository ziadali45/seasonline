"""Womens competition growth by era.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("WomensgrowthBoard", "WomensgrowthLine", "WomensgrowthRow",
           "WomensgrowthSummary", "womensgrowth_board", "womensgrowth_summary")


class WomensgrowthRow(NamedTuple):
    """Declared womens competition growth by era facts for one row."""

    womensgrowth_row_name: str
    womensgrowth_row_clubs: int
    womensgrowth_row_established: int


class WomensgrowthLine(NamedTuple):
    """Judged womens competition growth by era line for one row."""

    womensgrowth_line_name: str
    womensgrowth_line_clubs: int
    womensgrowth_line_established: int
    womensgrowth_line_rate_bp: int
    womensgrowth_line_shortfall: int
    womensgrowth_line_verdict: str


class WomensgrowthBoard(NamedTuple):
    """All womens competition growth by era lines with the binding row named."""

    womensgrowth_lines: tuple[WomensgrowthLine, ...]
    womensgrowth_binding: str
    womensgrowth_overall_bp: int
    womensgrowth_total_shortfall: int


class WomensgrowthSummary(NamedTuple):
    """Headline womens competition growth by era summary for operators."""

    womensgrowth_summary_verdict: str
    womensgrowth_summary_binding: str
    womensgrowth_summary_overall_bp: int


def womensgrowth_board(rows: Sequence[WomensgrowthRow], *,
                   womensgrowth_floor_bp: int = 5000) -> WomensgrowthBoard:
    """Judge womens competition growth by era row by row against the floor."""
    womensgrowth_judged = judge_board(
        tuple((row.womensgrowth_row_name, row.womensgrowth_row_clubs,
               row.womensgrowth_row_established) for row in rows),
        floor_bp=womensgrowth_floor_bp,
        verdicts=("womensgrowth_absent", "womensgrowth_emerging", "womensgrowth_established"),
        prefix="womensgrowth", end_to_end=True)
    return WomensgrowthBoard(
        tuple(WomensgrowthLine(*line) for line in womensgrowth_judged.judged_lines),
        womensgrowth_judged.judged_binding, womensgrowth_judged.judged_overall_bp,
        womensgrowth_judged.judged_total_diff)


def womensgrowth_summary(board: WomensgrowthBoard, *,
                   womensgrowth_floor_bp: int = 5000) -> WomensgrowthSummary:
    """Headline verdict: overall rate against the declared floor."""
    return WomensgrowthSummary(
        summary_verdict("womensgrowth", board.womensgrowth_overall_bp,
                        womensgrowth_floor_bp),
        board.womensgrowth_binding, board.womensgrowth_overall_bp)
