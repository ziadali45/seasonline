"""Catering margin against sales by outlet.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('CateringmarginRow', 'CateringmarginLine', 'CateringmarginBoard', 'CateringmarginSummary', 'cateringmargin_board', 'cateringmargin_summary')

_declared = declare_board(
    "cateringmargin", "Cateringmargin", declared="sales_cents", achieved="margin_cents",
    diff="gap_cents", verdicts=('cateringmargin_closed', 'cateringmargin_thin', 'cateringmargin_healthy'), floor_bp=6000, module=__name__)
CateringmarginRow = _declared.row
CateringmarginLine = _declared.line
CateringmarginBoard = _declared.board
CateringmarginSummary = _declared.summary
cateringmargin_board = _declared.board_fn
cateringmargin_summary = _declared.summary_fn
