"""Finals ticket scan success by checkpoint.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "ScanrateBoard",
    "ScanrateLine",
    "ScanrateRow",
    "ScanrateSummary",
    "scanrate_board",
    "scanrate_summary",
)

(ScanrateRow, ScanrateLine, ScanrateBoard,
 ScanrateSummary, scanrate_board,
 scanrate_summary) = declare_board(
    "scanrate", "Scanrate", declared="presented",
    achieved="accepted", diff="failed",
    verdicts=('scanrate_idle',
              'scanrate_leaking', 'scanrate_sealed'),
    floor_bp=9500, module=__name__)
