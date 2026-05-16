"""Stadium maintenance cover against plan.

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
