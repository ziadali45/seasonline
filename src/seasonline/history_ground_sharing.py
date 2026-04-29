"""Ground sharing seasons completed by club.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('SharehistoryRow', 'SharehistoryLine', 'SharehistoryBoard', 'SharehistorySummary', 'sharehistory_board', 'sharehistory_summary')

_declared = declare_board(
    "sharehistory", "Sharehistory", declared="agreements", achieved="completed",
    diff="shortfall", verdicts=('sharehistory_unstarted', 'sharehistory_fragile', 'sharehistory_stable'), floor_bp=8000, module=__name__, end_to_end=True)
SharehistoryRow = _declared.row
SharehistoryLine = _declared.line
SharehistoryBoard = _declared.board
SharehistorySummary = _declared.summary
sharehistory_board = _declared.board_fn
sharehistory_summary = _declared.summary_fn
