"""Broadcast fibre path redundancy by route.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "FibrecovBoard",
    "FibrecovLine",
    "FibrecovRow",
    "FibrecovSummary",
    "fibrecov_board",
    "fibrecov_summary",
)

(FibrecovRow, FibrecovLine, FibrecovBoard,
 FibrecovSummary, fibrecov_board,
 fibrecov_summary) = declare_board(
    "fibrecov", "Fibrecov", declared="paths",
    achieved="live", diff="failed",
    verdicts=('fibrecov_dark',
              'fibrecov_single', 'fibrecov_redundant'),
    floor_bp=9000, module=__name__)
