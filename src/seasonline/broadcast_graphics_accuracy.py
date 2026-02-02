"""Broadcast graphics accuracy by package.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("GraphicsrateBoard", "GraphicsrateLine", "GraphicsrateRow",
           "GraphicsrateSummary", "graphicsrate_board", "graphicsrate_summary")


class GraphicsrateRow(NamedTuple):
    """Declared broadcast graphics accuracy by package facts for one row."""

    graphicsrate_row_name: str
    graphicsrate_row_graphics: int
    graphicsrate_row_correct: int


class GraphicsrateLine(NamedTuple):
    """Judged broadcast graphics accuracy by package line for one row."""

    graphicsrate_line_name: str
    graphicsrate_line_graphics: int
    graphicsrate_line_correct: int
    graphicsrate_line_rate_bp: int
    graphicsrate_line_failed: int
    graphicsrate_line_verdict: str


class GraphicsrateBoard(NamedTuple):
    """All broadcast graphics accuracy by package lines with the binding row named."""

    graphicsrate_lines: tuple[GraphicsrateLine, ...]
    graphicsrate_binding: str
    graphicsrate_overall_bp: int
    graphicsrate_total_failed: int


class GraphicsrateSummary(NamedTuple):
    """Headline broadcast graphics accuracy by package summary for operators."""

    graphicsrate_summary_verdict: str
    graphicsrate_summary_binding: str
    graphicsrate_summary_overall_bp: int


def graphicsrate_board(rows: Sequence[GraphicsrateRow], *,
                   graphicsrate_floor_bp: int = 9800) -> GraphicsrateBoard:
    """Judge broadcast graphics accuracy by package row by row against the floor."""
    graphicsrate_judged = judge_board(
        tuple((row.graphicsrate_row_name, row.graphicsrate_row_graphics,
               row.graphicsrate_row_correct) for row in rows),
        floor_bp=graphicsrate_floor_bp,
        verdicts=("graphicsrate_blank", "graphicsrate_erring", "graphicsrate_exact"),
        prefix="graphicsrate")
    return GraphicsrateBoard(
        tuple(GraphicsrateLine(*line) for line in graphicsrate_judged.judged_lines),
        graphicsrate_judged.judged_binding, graphicsrate_judged.judged_overall_bp,
        graphicsrate_judged.judged_total_diff)


def graphicsrate_summary(board: GraphicsrateBoard, *,
                   graphicsrate_floor_bp: int = 9800) -> GraphicsrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return GraphicsrateSummary(
        summary_verdict("graphicsrate", board.graphicsrate_overall_bp,
                        graphicsrate_floor_bp),
        board.graphicsrate_binding, board.graphicsrate_overall_bp)
