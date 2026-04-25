"""Finals broadcast compound space fit.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('CompoundfitRow', 'CompoundfitLine', 'CompoundfitBoard', 'CompoundfitSummary', 'compoundfit_board', 'compoundfit_summary')

_declared = declare_board(
    "compoundfit", "Compoundfit", declared="slots", achieved="occupied",
    diff="spare", verdicts=('compoundfit_empty', 'compoundfit_cramped', 'compoundfit_fitted'), floor_bp=8500, module=__name__, binding_by_rate=True)
CompoundfitRow = _declared.row
CompoundfitLine = _declared.line
CompoundfitBoard = _declared.board
CompoundfitSummary = _declared.summary
compoundfit_board = _declared.board_fn
compoundfit_summary = _declared.summary_fn
