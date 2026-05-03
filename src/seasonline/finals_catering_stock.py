"""Finals catering stock cover by outlet.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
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
