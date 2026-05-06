"""Debt service cover by facility.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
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
