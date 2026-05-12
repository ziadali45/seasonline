"""Finals catering stock cover by outlet.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "CaterstockBoard",
    "CaterstockLine",
    "CaterstockRow",
    "CaterstockSummary",
    "caterstock_board",
    "caterstock_summary",
)

(CaterstockRow, CaterstockLine, CaterstockBoard,
 CaterstockSummary, caterstock_board,
 caterstock_summary) = declare_board(
    "caterstock", "Caterstock", declared="demand_cents",
    achieved="stocked_cents", diff="gap_cents",
    verdicts=('caterstock_empty',
              'caterstock_short', 'caterstock_stocked'),
    floor_bp=9000, module=__name__)
