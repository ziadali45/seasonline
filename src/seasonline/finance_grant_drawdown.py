"""Grant drawdown against award by programme.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('GrantdrawRow', 'GrantdrawLine', 'GrantdrawBoard', 'GrantdrawSummary', 'grantdraw_board', 'grantdraw_summary')

_declared = declare_board(
    "grantdraw", "Grantdraw", declared="awarded_cents", achieved="drawn_cents",
    diff="gap_cents", verdicts=('grantdraw_undrawn', 'grantdraw_slow', 'grantdraw_flowing'), floor_bp=8000, module=__name__)
GrantdrawRow = _declared.row
GrantdrawLine = _declared.line
GrantdrawBoard = _declared.board
GrantdrawSummary = _declared.summary
grantdraw_board = _declared.board_fn
grantdraw_summary = _declared.summary_fn
