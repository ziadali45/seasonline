"""Broadcast graphics accuracy by package.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GraphicsrateBoard",
    "GraphicsrateLine",
    "GraphicsrateRow",
    "GraphicsrateSummary",
    "graphicsrate_board",
    "graphicsrate_summary",
)

(GraphicsrateRow, GraphicsrateLine, GraphicsrateBoard,
 GraphicsrateSummary, graphicsrate_board,
 graphicsrate_summary) = declare_board(
    "graphicsrate", "Graphicsrate", declared="graphics",
    achieved="correct", diff="failed",
    verdicts=('graphicsrate_blank',
              'graphicsrate_erring', 'graphicsrate_exact'),
    floor_bp=9800, module=__name__)
