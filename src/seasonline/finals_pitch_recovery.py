"""Finals pitch recovery by zone.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "TurfrecoverBoard",
    "TurfrecoverLine",
    "TurfrecoverRow",
    "TurfrecoverSummary",
    "turfrecover_board",
    "turfrecover_summary",
)

(TurfrecoverRow, TurfrecoverLine, TurfrecoverBoard,
 TurfrecoverSummary, turfrecover_board,
 turfrecover_summary) = declare_board(
    "turfrecover", "Turfrecover", declared="squares",
    achieved="recovered", diff="failed",
    verdicts=('turfrecover_bare',
              'turfrecover_patchy', 'turfrecover_ready'),
    floor_bp=9000, module=__name__)
