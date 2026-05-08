"""Womens competition growth by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "WomensgrowthBoard",
    "WomensgrowthLine",
    "WomensgrowthRow",
    "WomensgrowthSummary",
    "womensgrowth_board",
    "womensgrowth_summary",
)

(WomensgrowthRow, WomensgrowthLine, WomensgrowthBoard,
 WomensgrowthSummary, womensgrowth_board,
 womensgrowth_summary) = declare_board(
    "womensgrowth", "Womensgrowth", declared="clubs",
    achieved="established", diff="shortfall",
    verdicts=('womensgrowth_absent',
              'womensgrowth_emerging', 'womensgrowth_established'),
    floor_bp=5000, module=__name__, end_to_end=True)
