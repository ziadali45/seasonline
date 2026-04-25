"""Finals ticket scan success by checkpoint.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('ScanrateRow', 'ScanrateLine', 'ScanrateBoard', 'ScanrateSummary', 'scanrate_board', 'scanrate_summary')

_declared = declare_board(
    "scanrate", "Scanrate", declared="presented", achieved="accepted",
    diff="failed", verdicts=('scanrate_idle', 'scanrate_leaking', 'scanrate_sealed'), floor_bp=9500, module=__name__)
ScanrateRow = _declared.row
ScanrateLine = _declared.line
ScanrateBoard = _declared.board
ScanrateSummary = _declared.summary
scanrate_board = _declared.board_fn
scanrate_summary = _declared.summary_fn
