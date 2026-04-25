"""Weather graphics accuracy by feed.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('WeathergraphicsRow', 'WeathergraphicsLine', 'WeathergraphicsBoard', 'WeathergraphicsSummary', 'weathergraphics_board', 'weathergraphics_summary')

_declared = declare_board(
    "weathergraphics", "Weathergraphics", declared="graphics", achieved="correct",
    diff="failed", verdicts=('weathergraphics_blank', 'weathergraphics_erring', 'weathergraphics_exact'), floor_bp=9500, module=__name__)
WeathergraphicsRow = _declared.row
WeathergraphicsLine = _declared.line
WeathergraphicsBoard = _declared.board
WeathergraphicsSummary = _declared.summary
weathergraphics_board = _declared.board_fn
weathergraphics_summary = _declared.summary_fn
