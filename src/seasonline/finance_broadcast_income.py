"""Broadcast income against forecast.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "BroadcastyieldBoard",
    "BroadcastyieldLine",
    "BroadcastyieldRow",
    "BroadcastyieldSummary",
    "broadcastyield_board",
    "broadcastyield_summary",
)

(BroadcastyieldRow, BroadcastyieldLine, BroadcastyieldBoard,
 BroadcastyieldSummary, broadcastyield_board,
 broadcastyield_summary) = declare_board(
    "broadcastyield", "Broadcastyield", declared="forecast_cents",
    achieved="received_cents", diff="gap_cents",
    verdicts=('broadcastyield_unpaid',
              'broadcastyield_soft', 'broadcastyield_delivering'),
    floor_bp=9000, module=__name__)
