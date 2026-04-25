"""Finals pitch recovery by zone.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('TurfrecoverRow', 'TurfrecoverLine', 'TurfrecoverBoard', 'TurfrecoverSummary', 'turfrecover_board', 'turfrecover_summary')

_declared = declare_board(
    "turfrecover", "Turfrecover", declared="squares", achieved="recovered",
    diff="failed", verdicts=('turfrecover_bare', 'turfrecover_patchy', 'turfrecover_ready'), floor_bp=9000, module=__name__)
TurfrecoverRow = _declared.row
TurfrecoverLine = _declared.line
TurfrecoverBoard = _declared.board
TurfrecoverSummary = _declared.summary
turfrecover_board = _declared.board_fn
turfrecover_summary = _declared.summary_fn
