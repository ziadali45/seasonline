"""Broadcast income against forecast.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('BroadcastyieldRow', 'BroadcastyieldLine', 'BroadcastyieldBoard', 'BroadcastyieldSummary', 'broadcastyield_board', 'broadcastyield_summary')

_declared = declare_board(
    "broadcastyield", "Broadcastyield", declared="forecast_cents", achieved="received_cents",
    diff="gap_cents", verdicts=('broadcastyield_unpaid', 'broadcastyield_soft', 'broadcastyield_delivering'), floor_bp=9000, module=__name__)
BroadcastyieldRow = _declared.row
BroadcastyieldLine = _declared.line
BroadcastyieldBoard = _declared.board
BroadcastyieldSummary = _declared.summary
broadcastyield_board = _declared.board_fn
broadcastyield_summary = _declared.summary_fn
