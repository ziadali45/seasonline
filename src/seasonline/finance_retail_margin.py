"""Retail margin against sales by store.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('RetailmarginRow', 'RetailmarginLine', 'RetailmarginBoard', 'RetailmarginSummary', 'retailmargin_board', 'retailmargin_summary')

_declared = declare_board(
    "retailmargin", "Retailmargin", declared="sales_cents", achieved="margin_cents",
    diff="gap_cents", verdicts=('retailmargin_closed', 'retailmargin_thin', 'retailmargin_healthy'), floor_bp=5500, module=__name__)
RetailmarginRow = _declared.row
RetailmarginLine = _declared.line
RetailmarginBoard = _declared.board
RetailmarginSummary = _declared.summary
retailmargin_board = _declared.board_fn
retailmargin_summary = _declared.summary_fn
