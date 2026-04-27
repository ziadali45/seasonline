"""Debt service cover by facility.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('DebtcoverRow', 'DebtcoverLine', 'DebtcoverBoard', 'DebtcoverSummary', 'debtcover_board', 'debtcover_summary')

_declared = declare_board(
    "debtcover", "Debtcover", declared="due_cents", achieved="paid_cents",
    diff="gap_cents", verdicts=('debtcover_unpaid', 'debtcover_tight', 'debtcover_serviced'), floor_bp=9000, module=__name__)
DebtcoverRow = _declared.row
DebtcoverLine = _declared.line
DebtcoverBoard = _declared.board
DebtcoverSummary = _declared.summary
debtcover_board = _declared.board_fn
debtcover_summary = _declared.summary_fn
