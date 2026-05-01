"""Broadcast commentary booth fit by gantry.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "BoothfitBoard",
    "BoothfitLine",
    "BoothfitRow",
    "BoothfitSummary",
    "boothfit_board",
    "boothfit_summary",
)

(BoothfitRow, BoothfitLine, BoothfitBoard,
 BoothfitSummary, boothfit_board,
 boothfit_summary) = declare_board(
    "boothfit", "Boothfit", declared="booths",
    achieved="occupied", diff="spare",
    verdicts=('boothfit_empty',
              'boothfit_cramped', 'boothfit_fitted'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
