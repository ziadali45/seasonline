"""Derby result balance across fixtures.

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
