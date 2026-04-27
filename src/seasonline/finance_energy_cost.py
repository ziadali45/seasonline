"""Energy cost against budget by site.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('EnergycoverRow', 'EnergycoverLine', 'EnergycoverBoard', 'EnergycoverSummary', 'energycover_board', 'energycover_summary')

_declared = declare_board(
    "energycover", "Energycover", declared="budget_cents", achieved="spent_cents",
    diff="gap_cents", verdicts=('energycover_unmetered', 'energycover_over', 'energycover_within'), floor_bp=9000, module=__name__)
EnergycoverRow = _declared.row
EnergycoverLine = _declared.line
EnergycoverBoard = _declared.board
EnergycoverSummary = _declared.summary
energycover_board = _declared.board_fn
energycover_summary = _declared.summary_fn
