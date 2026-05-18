"""Womens competition growth by era.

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
