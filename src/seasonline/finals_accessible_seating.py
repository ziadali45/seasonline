"""Finals accessible seating fill by stand.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('AccessfillRow', 'AccessfillLine', 'AccessfillBoard', 'AccessfillSummary', 'accessfill_board', 'accessfill_summary')

_declared = declare_board(
    "accessfill", "Accessfill", declared="spaces", achieved="occupied",
    diff="spare", verdicts=('accessfill_empty', 'accessfill_quiet', 'accessfill_full'), floor_bp=8000, module=__name__, binding_by_rate=True)
AccessfillRow = _declared.row
AccessfillLine = _declared.line
AccessfillBoard = _declared.board
AccessfillSummary = _declared.summary
accessfill_board = _declared.board_fn
accessfill_summary = _declared.summary_fn
