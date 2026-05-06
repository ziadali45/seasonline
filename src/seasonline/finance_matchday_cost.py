"""Matchday operating cost against budget.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "MatchcostBoard",
    "MatchcostLine",
    "MatchcostRow",
    "MatchcostSummary",
    "matchcost_board",
    "matchcost_summary",
)

(MatchcostRow, MatchcostLine, MatchcostBoard,
 MatchcostSummary, matchcost_board,
 matchcost_summary) = declare_board(
    "matchcost", "Matchcost", declared="budget_cents",
    achieved="spent_cents", diff="gap_cents",
    verdicts=('matchcost_unbudgeted',
              'matchcost_over', 'matchcost_within'),
    floor_bp=9000, module=__name__)
