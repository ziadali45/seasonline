"""Historical transfer spend against budget.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "SpendcoverBoard",
    "SpendcoverLine",
    "SpendcoverRow",
    "SpendcoverSummary",
    "spendcover_board",
    "spendcover_summary",
)

(SpendcoverRow, SpendcoverLine, SpendcoverBoard,
 SpendcoverSummary, spendcover_board,
 spendcover_summary) = declare_board(
    "spendcover", "Spendcover", declared="budget_cents",
    achieved="spent_cents", diff="gap_cents",
    verdicts=('spendcover_unspent',
              'spendcover_cautious', 'spendcover_committed'),
    floor_bp=9000, module=__name__)
