"""Historical transfer spend against budget.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('SpendcoverRow', 'SpendcoverLine', 'SpendcoverBoard', 'SpendcoverSummary', 'spendcover_board', 'spendcover_summary')

_declared = declare_board(
    "spendcover", "Spendcover", declared="budget_cents", achieved="spent_cents",
    diff="gap_cents", verdicts=('spendcover_unspent', 'spendcover_cautious', 'spendcover_committed'), floor_bp=9000, module=__name__)
SpendcoverRow = _declared.row
SpendcoverLine = _declared.line
SpendcoverBoard = _declared.board
SpendcoverSummary = _declared.summary
spendcover_board = _declared.board_fn
spendcover_summary = _declared.summary_fn
