"""Drone window usage against clearance.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "DroneclockBoard",
    "DroneclockLine",
    "DroneclockRow",
    "DroneclockSummary",
    "droneclock_board",
    "droneclock_summary",
)

(DroneclockRow, DroneclockLine, DroneclockBoard,
 DroneclockSummary, droneclock_board,
 droneclock_summary) = declare_board(
    "droneclock", "Droneclock", declared="cleared_minutes",
    achieved="flown_minutes", diff="variance",
    verdicts=('droneclock_grounded',
              'droneclock_overrun', 'droneclock_cleared'),
    floor_bp=10000, module=__name__, against_plan=True)
