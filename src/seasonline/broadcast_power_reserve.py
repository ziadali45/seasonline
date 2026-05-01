"""Broadcast power reserve against load.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "PowercoverBoard",
    "PowercoverLine",
    "PowercoverRow",
    "PowercoverSummary",
    "powercover_board",
    "powercover_summary",
)

(PowercoverRow, PowercoverLine, PowercoverBoard,
 PowercoverSummary, powercover_board,
 powercover_summary) = declare_board(
    "powercover", "Powercover", declared="load_cents",
    achieved="reserved_cents", diff="gap_cents",
    verdicts=('powercover_unpowered',
              'powercover_tight', 'powercover_reserved'),
    floor_bp=9000, module=__name__)
