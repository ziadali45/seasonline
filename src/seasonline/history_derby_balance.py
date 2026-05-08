"""Derby result balance across fixtures.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "DerbybalanceBoard",
    "DerbybalanceLine",
    "DerbybalanceRow",
    "DerbybalanceSummary",
    "derbybalance_board",
    "derbybalance_summary",
)

(DerbybalanceRow, DerbybalanceLine, DerbybalanceBoard,
 DerbybalanceSummary, derbybalance_board,
 derbybalance_summary) = declare_board(
    "derbybalance", "Derbybalance", declared="meetings",
    achieved="home_wins", diff="failed",
    verdicts=('derbybalance_unplayed',
              'derbybalance_one_sided', 'derbybalance_even'),
    floor_bp=4000, module=__name__)
