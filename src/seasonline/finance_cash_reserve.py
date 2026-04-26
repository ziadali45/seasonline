"""Cash reserve against monthly obligations.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('ReservecoverRow', 'ReservecoverLine', 'ReservecoverBoard', 'ReservecoverSummary', 'reservecover_board', 'reservecover_summary')

_declared = declare_board(
    "reservecover", "Reservecover", declared="obligation_cents", achieved="reserved_cents",
    diff="gap_cents", verdicts=('reservecover_empty', 'reservecover_thin', 'reservecover_buffered'), floor_bp=9000, module=__name__)
ReservecoverRow = _declared.row
ReservecoverLine = _declared.line
ReservecoverBoard = _declared.board
ReservecoverSummary = _declared.summary
reservecover_board = _declared.board_fn
reservecover_summary = _declared.summary_fn
