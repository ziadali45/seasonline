"""Clean sheet rate by defensive era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('SheetrateRow', 'SheetrateLine', 'SheetrateBoard', 'SheetrateSummary', 'sheetrate_board', 'sheetrate_summary')

_declared = declare_board(
    "sheetrate", "Sheetrate", declared="matches", achieved="clean_sheets",
    diff="failed", verdicts=('sheetrate_leaking', 'sheetrate_open', 'sheetrate_solid'), floor_bp=3000, module=__name__)
SheetrateRow = _declared.row
SheetrateLine = _declared.line
SheetrateBoard = _declared.board
SheetrateSummary = _declared.summary
sheetrate_board = _declared.board_fn
sheetrate_summary = _declared.summary_fn
