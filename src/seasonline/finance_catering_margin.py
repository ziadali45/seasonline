"""Catering margin against sales by outlet.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "CateringmarginBoard",
    "CateringmarginLine",
    "CateringmarginRow",
    "CateringmarginSummary",
    "cateringmargin_board",
    "cateringmargin_summary",
)

(CateringmarginRow, CateringmarginLine, CateringmarginBoard,
 CateringmarginSummary, cateringmargin_board,
 cateringmargin_summary) = declare_board(
    "cateringmargin", "Cateringmargin", declared="sales_cents",
    achieved="margin_cents", diff="gap_cents",
    verdicts=('cateringmargin_closed',
              'cateringmargin_thin', 'cateringmargin_healthy'),
    floor_bp=6000, module=__name__)
