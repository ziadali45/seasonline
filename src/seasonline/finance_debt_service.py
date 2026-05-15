"""Debt service cover by facility.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "DebtcoverBoard",
    "DebtcoverLine",
    "DebtcoverRow",
    "DebtcoverSummary",
    "debtcover_board",
    "debtcover_summary",
)

(DebtcoverRow, DebtcoverLine, DebtcoverBoard,
 DebtcoverSummary, debtcover_board,
 debtcover_summary) = declare_board(
    "debtcover", "Debtcover", declared="due_cents",
    achieved="paid_cents", diff="gap_cents",
    verdicts=('debtcover_unpaid',
              'debtcover_tight', 'debtcover_serviced'),
    floor_bp=9000, module=__name__)
