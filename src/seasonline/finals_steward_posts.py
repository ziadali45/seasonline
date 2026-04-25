"""Finals steward post fill by sector.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('PostfillRow', 'PostfillLine', 'PostfillBoard', 'PostfillSummary', 'postfill_board', 'postfill_summary')

_declared = declare_board(
    "postfill", "Postfill", declared="posts", achieved="stewards",
    diff="spare", verdicts=('postfill_unmanned', 'postfill_thin', 'postfill_covered'), floor_bp=9000, module=__name__, binding_by_rate=True)
PostfillRow = _declared.row
PostfillLine = _declared.line
PostfillBoard = _declared.board
PostfillSummary = _declared.summary
postfill_board = _declared.board_fn
postfill_summary = _declared.summary_fn
