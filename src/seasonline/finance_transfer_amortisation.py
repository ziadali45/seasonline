"""Transfer fee amortisation cover by cohort.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('AmortcoverRow', 'AmortcoverLine', 'AmortcoverBoard', 'AmortcoverSummary', 'amortcover_board', 'amortcover_summary')

_declared = declare_board(
    "amortcover", "Amortcover", declared="fee_cents", achieved="amortised_cents",
    diff="gap_cents", verdicts=('amortcover_unbooked', 'amortcover_backloaded', 'amortcover_even'), floor_bp=7500, module=__name__)
AmortcoverRow = _declared.row
AmortcoverLine = _declared.line
AmortcoverBoard = _declared.board
AmortcoverSummary = _declared.summary
amortcover_board = _declared.board_fn
amortcover_summary = _declared.summary_fn
