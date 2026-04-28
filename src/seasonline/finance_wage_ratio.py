"""Club wage bill against revenue by stream.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('WageratioRow', 'WageratioLine', 'WageratioBoard', 'WageratioSummary', 'wageratio_board', 'wageratio_summary')

_declared = declare_board(
    "wageratio", "Wageratio", declared="revenue_cents", achieved="wages_cents",
    diff="gap_cents", verdicts=('wageratio_unfunded', 'wageratio_stretched', 'wageratio_balanced'), floor_bp=7000, module=__name__)
WageratioRow = _declared.row
WageratioLine = _declared.line
WageratioBoard = _declared.board
WageratioSummary = _declared.summary
wageratio_board = _declared.board_fn
wageratio_summary = _declared.summary_fn
