"""Finals ceremony cue timing against plan.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "CueclockBoard",
    "CueclockLine",
    "CueclockRow",
    "CueclockSummary",
    "cueclock_board",
    "cueclock_summary",
)

(CueclockRow, CueclockLine, CueclockBoard,
 CueclockSummary, cueclock_board,
 cueclock_summary) = declare_board(
    "cueclock", "Cueclock", declared="planned_minutes",
    achieved="actual_minutes", diff="variance",
    verdicts=('cueclock_early',
              'cueclock_drifting', 'cueclock_on_cue'),
    floor_bp=10000, module=__name__, against_plan=True)
