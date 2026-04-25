"""Finals merchandise stock cover by line.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('MerchcoverRow', 'MerchcoverLine', 'MerchcoverBoard', 'MerchcoverSummary', 'merchcover_board', 'merchcover_summary')

_declared = declare_board(
    "merchcover", "Merchcover", declared="demand_cents", achieved="stocked_cents",
    diff="gap_cents", verdicts=('merchcover_empty', 'merchcover_short', 'merchcover_stocked'), floor_bp=9000, module=__name__)
MerchcoverRow = _declared.row
MerchcoverLine = _declared.line
MerchcoverBoard = _declared.board
MerchcoverSummary = _declared.summary
merchcover_board = _declared.board_fn
merchcover_summary = _declared.summary_fn
