"""Finals fan zone capacity by area.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('FanzonefillRow', 'FanzonefillLine', 'FanzonefillBoard', 'FanzonefillSummary', 'fanzonefill_board', 'fanzonefill_summary')

_declared = declare_board(
    "fanzonefill", "Fanzonefill", declared="capacity", achieved="visitors",
    diff="spare", verdicts=('fanzonefill_empty', 'fanzonefill_quiet', 'fanzonefill_full'), floor_bp=8000, module=__name__, binding_by_rate=True)
FanzonefillRow = _declared.row
FanzonefillLine = _declared.line
FanzonefillBoard = _declared.board
FanzonefillSummary = _declared.summary
fanzonefill_board = _declared.board_fn
fanzonefill_summary = _declared.summary_fn
