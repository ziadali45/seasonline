"""Prize money cover against published fund.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('PrizecoverRow', 'PrizecoverLine', 'PrizecoverBoard', 'PrizecoverSummary', 'prizecover_board', 'prizecover_summary')

_declared = declare_board(
    "prizecover", "Prizecover", declared="fund_cents", achieved="reserved_cents",
    diff="gap_cents", verdicts=('prizecover_unfunded', 'prizecover_partial', 'prizecover_funded'), floor_bp=9500, module=__name__)
PrizecoverRow = _declared.row
PrizecoverLine = _declared.line
PrizecoverBoard = _declared.board
PrizecoverSummary = _declared.summary
prizecover_board = _declared.board_fn
prizecover_summary = _declared.summary_fn
