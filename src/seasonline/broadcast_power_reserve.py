"""Broadcast power reserve against load.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('PowercoverRow', 'PowercoverLine', 'PowercoverBoard', 'PowercoverSummary', 'powercover_board', 'powercover_summary')

_declared = declare_board(
    "powercover", "Powercover", declared="load_cents", achieved="reserved_cents",
    diff="gap_cents", verdicts=('powercover_unpowered', 'powercover_tight', 'powercover_reserved'), floor_bp=9000, module=__name__)
PowercoverRow = _declared.row
PowercoverLine = _declared.line
PowercoverBoard = _declared.board
PowercoverSummary = _declared.summary
powercover_board = _declared.board_fn
powercover_summary = _declared.summary_fn
