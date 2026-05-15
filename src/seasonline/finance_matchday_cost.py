"""Matchday operating cost against budget.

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
