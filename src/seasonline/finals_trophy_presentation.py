"""Trophy presentation timing against plan.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "PresentationclockBoard",
    "PresentationclockLine",
    "PresentationclockRow",
    "PresentationclockSummary",
    "presentationclock_board",
    "presentationclock_summary",
)

(PresentationclockRow, PresentationclockLine, PresentationclockBoard,
 PresentationclockSummary, presentationclock_board,
 presentationclock_summary) = declare_board(
    "presentationclock", "Presentationclock", declared="planned_minutes",
    achieved="actual_minutes", diff="variance",
    verdicts=('presentationclock_early',
              'presentationclock_late', 'presentationclock_ready'),
    floor_bp=10000, module=__name__, against_plan=True)
