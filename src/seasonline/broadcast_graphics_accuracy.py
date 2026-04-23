"""Broadcast graphics accuracy by package.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('GraphicsrateRow', 'GraphicsrateLine', 'GraphicsrateBoard', 'GraphicsrateSummary', 'graphicsrate_board', 'graphicsrate_summary')

_declared = declare_board(
    "graphicsrate", "Graphicsrate", declared="graphics", achieved="correct",
    diff="failed", verdicts=('graphicsrate_blank', 'graphicsrate_erring', 'graphicsrate_exact'), floor_bp=9800, module=__name__)
GraphicsrateRow = _declared.row
GraphicsrateLine = _declared.line
GraphicsrateBoard = _declared.board
GraphicsrateSummary = _declared.summary
graphicsrate_board = _declared.board_fn
graphicsrate_summary = _declared.summary_fn
