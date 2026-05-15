"""Retail margin against sales by store.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "RetailmarginBoard",
    "RetailmarginLine",
    "RetailmarginRow",
    "RetailmarginSummary",
    "retailmargin_board",
    "retailmargin_summary",
)

(RetailmarginRow, RetailmarginLine, RetailmarginBoard,
 RetailmarginSummary, retailmargin_board,
 retailmargin_summary) = declare_board(
    "retailmargin", "Retailmargin", declared="sales_cents",
    achieved="margin_cents", diff="gap_cents",
    verdicts=('retailmargin_closed',
              'retailmargin_thin', 'retailmargin_healthy'),
    floor_bp=5500, module=__name__)
