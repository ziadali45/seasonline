"""Weather graphics accuracy by feed.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("WeathergraphicsBoard", "WeathergraphicsLine", "WeathergraphicsRow",
           "WeathergraphicsSummary", "weathergraphics_board", "weathergraphics_summary")


class WeathergraphicsRow(NamedTuple):
    """Declared weather graphics accuracy by feed facts for one row."""

    weathergraphics_row_name: str
    weathergraphics_row_graphics: int
    weathergraphics_row_correct: int


class WeathergraphicsLine(NamedTuple):
    """Judged weather graphics accuracy by feed line for one row."""

    weathergraphics_line_name: str
    weathergraphics_line_graphics: int
    weathergraphics_line_correct: int
    weathergraphics_line_rate_bp: int
    weathergraphics_line_failed: int
    weathergraphics_line_verdict: str


class WeathergraphicsBoard(NamedTuple):
    """All weather graphics accuracy by feed lines with the binding row named."""

    weathergraphics_lines: tuple[WeathergraphicsLine, ...]
    weathergraphics_binding: str
    weathergraphics_overall_bp: int
    weathergraphics_total_failed: int


class WeathergraphicsSummary(NamedTuple):
    """Headline weather graphics accuracy by feed summary for operators."""

    weathergraphics_summary_verdict: str
    weathergraphics_summary_binding: str
    weathergraphics_summary_overall_bp: int


def weathergraphics_board(rows: Sequence[WeathergraphicsRow], *,
                   weathergraphics_floor_bp: int = 9500) -> WeathergraphicsBoard:
    """Judge weather graphics accuracy by feed row by row against the floor."""
    weathergraphics_judged = judge_board(
        tuple((row.weathergraphics_row_name, row.weathergraphics_row_graphics,
               row.weathergraphics_row_correct) for row in rows),
        floor_bp=weathergraphics_floor_bp,
        verdicts=("weathergraphics_blank", "weathergraphics_erring", "weathergraphics_exact"),
        prefix="weathergraphics")
    return WeathergraphicsBoard(
        tuple(WeathergraphicsLine(*line) for line in weathergraphics_judged.judged_lines),
        weathergraphics_judged.judged_binding, weathergraphics_judged.judged_overall_bp,
        weathergraphics_judged.judged_total_diff)


def weathergraphics_summary(board: WeathergraphicsBoard, *,
                   weathergraphics_floor_bp: int = 9500) -> WeathergraphicsSummary:
    """Headline verdict: overall rate against the declared floor."""
    return WeathergraphicsSummary(
        summary_verdict("weathergraphics", board.weathergraphics_overall_bp,
                        weathergraphics_floor_bp),
        board.weathergraphics_binding, board.weathergraphics_overall_bp)
