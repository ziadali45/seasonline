"""Replay latency against production target.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('ReplayclockRow', 'ReplayclockLine', 'ReplayclockBoard', 'ReplayclockSummary', 'replayclock_board', 'replayclock_summary')

_declared = declare_board(
    "replayclock", "Replayclock", declared="target_seconds", achieved="actual_seconds",
    diff="variance", verdicts=('replayclock_instant', 'replayclock_lagging', 'replayclock_ready'), floor_bp=10000, module=__name__, against_plan=True)
ReplayclockRow = _declared.row
ReplayclockLine = _declared.line
ReplayclockBoard = _declared.board
ReplayclockSummary = _declared.summary
replayclock_board = _declared.board_fn
replayclock_summary = _declared.summary_fn
