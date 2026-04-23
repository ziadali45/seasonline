"""Broadcast studio power reserve against load.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('StudiopowerRow', 'StudiopowerLine', 'StudiopowerBoard', 'StudiopowerSummary', 'studiopower_board', 'studiopower_summary')

_declared = declare_board(
    "studiopower", "Studiopower", declared="load_cents", achieved="reserved_cents",
    diff="gap_cents", verdicts=('studiopower_unpowered', 'studiopower_tight', 'studiopower_reserved'), floor_bp=9000, module=__name__)
StudiopowerRow = _declared.row
StudiopowerLine = _declared.line
StudiopowerBoard = _declared.board
StudiopowerSummary = _declared.summary
studiopower_board = _declared.board_fn
studiopower_summary = _declared.summary_fn
