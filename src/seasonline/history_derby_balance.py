"""Derby result balance across fixtures.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('DerbybalanceRow', 'DerbybalanceLine', 'DerbybalanceBoard', 'DerbybalanceSummary', 'derbybalance_board', 'derbybalance_summary')

_declared = declare_board(
    "derbybalance", "Derbybalance", declared="meetings", achieved="home_wins",
    diff="failed", verdicts=('derbybalance_unplayed', 'derbybalance_one_sided', 'derbybalance_even'), floor_bp=4000, module=__name__)
DerbybalanceRow = _declared.row
DerbybalanceLine = _declared.line
DerbybalanceBoard = _declared.board
DerbybalanceSummary = _declared.summary
derbybalance_board = _declared.board_fn
derbybalance_summary = _declared.summary_fn
