"""Foreign player share by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "ForeignshareBoard",
    "ForeignshareLine",
    "ForeignshareRow",
    "ForeignshareSummary",
    "foreignshare_board",
    "foreignshare_summary",
)

(ForeignshareRow, ForeignshareLine, ForeignshareBoard,
 ForeignshareSummary, foreignshare_board,
 foreignshare_summary) = declare_board(
    "foreignshare", "Foreignshare", declared="players",
    achieved="foreign", diff="failed",
    verdicts=('foreignshare_absent',
              'foreignshare_narrow', 'foreignshare_open'),
    floor_bp=4000, module=__name__)
