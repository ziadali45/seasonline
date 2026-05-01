"""Broadcast studio readiness by position.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "StudiofitBoard",
    "StudiofitLine",
    "StudiofitRow",
    "StudiofitSummary",
    "studiofit_board",
    "studiofit_summary",
)

(StudiofitRow, StudiofitLine, StudiofitBoard,
 StudiofitSummary, studiofit_board,
 studiofit_summary) = declare_board(
    "studiofit", "Studiofit", declared="positions",
    achieved="ready", diff="spare",
    verdicts=('studiofit_empty',
              'studiofit_partial', 'studiofit_ready'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
