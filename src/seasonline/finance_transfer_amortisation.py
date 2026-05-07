"""Transfer fee amortisation cover by cohort.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "AmortcoverBoard",
    "AmortcoverLine",
    "AmortcoverRow",
    "AmortcoverSummary",
    "amortcover_board",
    "amortcover_summary",
)

(AmortcoverRow, AmortcoverLine, AmortcoverBoard,
 AmortcoverSummary, amortcover_board,
 amortcover_summary) = declare_board(
    "amortcover", "Amortcover", declared="fee_cents",
    achieved="amortised_cents", diff="gap_cents",
    verdicts=('amortcover_unbooked',
              'amortcover_backloaded', 'amortcover_even'),
    floor_bp=7500, module=__name__)
