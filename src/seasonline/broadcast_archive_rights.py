"""Archive rights clearance by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('RightscoverRow', 'RightscoverLine', 'RightscoverBoard', 'RightscoverSummary', 'rightscover_board', 'rightscover_summary')

_declared = declare_board(
    "rightscover", "Rightscover", declared="matches", achieved="cleared",
    diff="shortfall", verdicts=('rightscover_uncleared', 'rightscover_partial', 'rightscover_cleared'), floor_bp=8500, module=__name__, end_to_end=True)
RightscoverRow = _declared.row
RightscoverLine = _declared.line
RightscoverBoard = _declared.board
RightscoverSummary = _declared.summary
rightscover_board = _declared.board_fn
rightscover_summary = _declared.summary_fn
