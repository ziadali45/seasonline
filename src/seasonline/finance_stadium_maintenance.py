"""Stadium maintenance cover against plan.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "MaintenancecoverBoard",
    "MaintenancecoverLine",
    "MaintenancecoverRow",
    "MaintenancecoverSummary",
    "maintenancecover_board",
    "maintenancecover_summary",
)

(MaintenancecoverRow, MaintenancecoverLine, MaintenancecoverBoard,
 MaintenancecoverSummary, maintenancecover_board,
 maintenancecover_summary) = declare_board(
    "maintenancecover", "Maintenancecover", declared="planned_cents",
    achieved="spent_cents", diff="gap_cents",
    verdicts=('maintenancecover_deferred',
              'maintenancecover_partial', 'maintenancecover_maintained'),
    floor_bp=8500, module=__name__)
