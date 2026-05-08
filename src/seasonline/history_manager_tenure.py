"""Manager tenure against contract plan.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "TenureclockBoard",
    "TenureclockLine",
    "TenureclockRow",
    "TenureclockSummary",
    "tenureclock_board",
    "tenureclock_summary",
)

(TenureclockRow, TenureclockLine, TenureclockBoard,
 TenureclockSummary, tenureclock_board,
 tenureclock_summary) = declare_board(
    "tenureclock", "Tenureclock", declared="contract_months",
    achieved="served_months", diff="variance",
    verdicts=('tenureclock_early_exit',
              'tenureclock_overrun', 'tenureclock_completed'),
    floor_bp=10000, module=__name__, against_plan=True)
