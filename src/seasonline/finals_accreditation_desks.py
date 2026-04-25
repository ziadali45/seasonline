"""Finals accreditation desk fill by zone.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('AccreditationfillRow', 'AccreditationfillLine', 'AccreditationfillBoard', 'AccreditationfillSummary', 'accreditationfill_board', 'accreditationfill_summary')

_declared = declare_board(
    "accreditationfill", "Accreditationfill", declared="desks", achieved="staffed",
    diff="spare", verdicts=('accreditationfill_empty', 'accreditationfill_thin', 'accreditationfill_covered'), floor_bp=9000, module=__name__, binding_by_rate=True)
AccreditationfillRow = _declared.row
AccreditationfillLine = _declared.line
AccreditationfillBoard = _declared.board
AccreditationfillSummary = _declared.summary
accreditationfill_board = _declared.board_fn
accreditationfill_summary = _declared.summary_fn
