"""Historical ticket price against wage index.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('PricehistoryRow', 'PricehistoryLine', 'PricehistoryBoard', 'PricehistorySummary', 'pricehistory_board', 'pricehistory_summary')

_declared = declare_board(
    "pricehistory", "Pricehistory", declared="wage_index_cents", achieved="ticket_cents",
    diff="gap_cents", verdicts=('pricehistory_free', 'pricehistory_dear', 'pricehistory_fair'), floor_bp=6000, module=__name__)
PricehistoryRow = _declared.row
PricehistoryLine = _declared.line
PricehistoryBoard = _declared.board
PricehistorySummary = _declared.summary
pricehistory_board = _declared.board_fn
pricehistory_summary = _declared.summary_fn
