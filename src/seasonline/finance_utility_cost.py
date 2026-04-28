"""Utility cost against budget by site.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('UtilitycoverRow', 'UtilitycoverLine', 'UtilitycoverBoard', 'UtilitycoverSummary', 'utilitycover_board', 'utilitycover_summary')

_declared = declare_board(
    "utilitycover", "Utilitycover", declared="budget_cents", achieved="spent_cents",
    diff="gap_cents", verdicts=('utilitycover_unmetered', 'utilitycover_over', 'utilitycover_within'), floor_bp=9000, module=__name__)
UtilitycoverRow = _declared.row
UtilitycoverLine = _declared.line
UtilitycoverBoard = _declared.board
UtilitycoverSummary = _declared.summary
utilitycover_board = _declared.board_fn
utilitycover_summary = _declared.summary_fn
