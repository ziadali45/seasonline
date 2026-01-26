"""Promoted club survival by decade.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SurvivalrateBoard", "SurvivalrateLine", "SurvivalrateRow",
           "SurvivalrateSummary", "survivalrate_board", "survivalrate_summary")


class SurvivalrateRow(NamedTuple):
    """Declared promoted club survival by decade facts for one row."""

    survivalrate_row_name: str
    survivalrate_row_promoted: int
    survivalrate_row_survived: int


class SurvivalrateLine(NamedTuple):
    """Judged promoted club survival by decade line for one row."""

    survivalrate_line_name: str
    survivalrate_line_promoted: int
    survivalrate_line_survived: int
    survivalrate_line_rate_bp: int
    survivalrate_line_shortfall: int
    survivalrate_line_verdict: str


class SurvivalrateBoard(NamedTuple):
    """All promoted club survival by decade lines with the binding row named."""

    survivalrate_lines: tuple[SurvivalrateLine, ...]
    survivalrate_binding: str
    survivalrate_overall_bp: int
    survivalrate_total_shortfall: int


class SurvivalrateSummary(NamedTuple):
    """Headline promoted club survival by decade summary for operators."""

    survivalrate_summary_verdict: str
    survivalrate_summary_binding: str
    survivalrate_summary_overall_bp: int


def survivalrate_board(rows: Sequence[SurvivalrateRow], *,
                   survivalrate_floor_bp: int = 5000) -> SurvivalrateBoard:
    """Judge promoted club survival by decade row by row against the floor."""
    survivalrate_judged = judge_board(
        tuple((row.survivalrate_row_name, row.survivalrate_row_promoted,
               row.survivalrate_row_survived) for row in rows),
        floor_bp=survivalrate_floor_bp,
        verdicts=("survivalrate_absent", "survivalrate_fragile", "survivalrate_established"),
        prefix="survivalrate", end_to_end=True)
    return SurvivalrateBoard(
        tuple(SurvivalrateLine(*line) for line in survivalrate_judged.judged_lines),
        survivalrate_judged.judged_binding, survivalrate_judged.judged_overall_bp,
        survivalrate_judged.judged_total_diff)


def survivalrate_summary(board: SurvivalrateBoard, *,
                   survivalrate_floor_bp: int = 5000) -> SurvivalrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SurvivalrateSummary(
        summary_verdict("survivalrate", board.survivalrate_overall_bp,
                        survivalrate_floor_bp),
        board.survivalrate_binding, board.survivalrate_overall_bp)
