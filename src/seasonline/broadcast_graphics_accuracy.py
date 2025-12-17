"""Broadcast graphics accuracy by package.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "graphicsrate_no_rows", "no graphicsrate rows declared")
    refuse_range(graphicsrate_floor_bp, 0, 10000, "graphicsrate_floor_range",
                 "graphicsrate floor", " basis points")
    judged: list[GraphicsrateLine] = []
    for row in rows:
        refuse_negative("graphicsrate_count_negative",
                        f"graphicsrate row {row.graphicsrate_row_name!r}",
                        row.graphicsrate_row_graphics, row.graphicsrate_row_correct)
        graphicsrate_rate = basis_points_of(row.graphicsrate_row_correct,
                                        row.graphicsrate_row_graphics)
        graphicsrate_diff = (row.graphicsrate_row_graphics
                         - row.graphicsrate_row_correct)
        graphicsrate_verdict = (
            "graphicsrate_blank" if not row.graphicsrate_row_graphics
            else "graphicsrate_erring" if graphicsrate_rate < graphicsrate_floor_bp
            else "graphicsrate_exact")
        judged.append(GraphicsrateLine(row.graphicsrate_row_name,
                                row.graphicsrate_row_graphics,
                                row.graphicsrate_row_correct, graphicsrate_rate,
                                graphicsrate_diff, graphicsrate_verdict))
    graphicsrate_binding_line = max(
        judged, key=lambda line: line.graphicsrate_line_failed)
    graphicsrate_overall = basis_points_of(
        sum(row.graphicsrate_row_correct for row in rows),
        sum(row.graphicsrate_row_graphics for row in rows))
    return GraphicsrateBoard(tuple(judged),
                       graphicsrate_binding_line.graphicsrate_line_name,
                       graphicsrate_overall,
                       sum(line.graphicsrate_line_failed for line in judged))


def graphicsrate_summary(board: GraphicsrateBoard) -> GraphicsrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    graphicsrate_headline = ("graphicsrate_summary_strong"
                         if board.graphicsrate_overall_bp >= 9800
                         else "graphicsrate_summary_watch")
    return GraphicsrateSummary(graphicsrate_headline, board.graphicsrate_binding,
                        board.graphicsrate_overall_bp)
