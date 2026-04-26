"""Finals weather watch readings within limits.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('StormwatchRow', 'StormwatchLine', 'StormwatchBoard', 'StormwatchSummary', 'stormwatch_board', 'stormwatch_summary')

_declared = declare_board(
    "stormwatch", "Stormwatch", declared="readings", achieved="in_limit",
    diff="failed", verdicts=('stormwatch_blind', 'stormwatch_exposed', 'stormwatch_watched'), floor_bp=9000, module=__name__)
StormwatchRow = _declared.row
StormwatchLine = _declared.line
StormwatchBoard = _declared.board
StormwatchSummary = _declared.summary
stormwatch_board = _declared.board_fn
stormwatch_summary = _declared.summary_fn
