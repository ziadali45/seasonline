"""Utility cost against budget by site.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "UtilitycoverBoard",
    "UtilitycoverLine",
    "UtilitycoverRow",
    "UtilitycoverSummary",
    "utilitycover_board",
    "utilitycover_summary",
)

(UtilitycoverRow, UtilitycoverLine, UtilitycoverBoard,
 UtilitycoverSummary, utilitycover_board,
 utilitycover_summary) = declare_board(
    "utilitycover", "Utilitycover", declared="budget_cents",
    achieved="spent_cents", diff="gap_cents",
    verdicts=('utilitycover_unmetered',
              'utilitycover_over', 'utilitycover_within'),
    floor_bp=9000, module=__name__)
