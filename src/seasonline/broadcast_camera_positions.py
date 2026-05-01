"""Broadcast camera position fit by gantry.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "CamerafitBoard",
    "CamerafitLine",
    "CamerafitRow",
    "CamerafitSummary",
    "camerafit_board",
    "camerafit_summary",
)

(CamerafitRow, CamerafitLine, CamerafitBoard,
 CamerafitSummary, camerafit_board,
 camerafit_summary) = declare_board(
    "camerafit", "Camerafit", declared="positions",
    achieved="cameras", diff="spare",
    verdicts=('camerafit_empty',
              'camerafit_cramped', 'camerafit_fitted'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
