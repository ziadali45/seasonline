"""European qualification conversion by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('EuroqualRow', 'EuroqualLine', 'EuroqualBoard', 'EuroqualSummary', 'euroqual_board', 'euroqual_summary')

_declared = declare_board(
    "euroqual", "Euroqual", declared="entrants", achieved="qualified",
    diff="shortfall", verdicts=('euroqual_absent', 'euroqual_narrow', 'euroqual_regular'), floor_bp=4000, module=__name__, end_to_end=True)
EuroqualRow = _declared.row
EuroqualLine = _declared.line
EuroqualBoard = _declared.board
EuroqualSummary = _declared.summary
euroqual_board = _declared.board_fn
euroqual_summary = _declared.summary_fn
