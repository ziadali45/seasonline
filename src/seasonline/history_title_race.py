"""Historical title race conversion by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('TitleraceRow', 'TitleraceLine', 'TitleraceBoard', 'TitleraceSummary', 'titlerace_board', 'titlerace_summary')

_declared = declare_board(
    "titlerace", "Titlerace", declared="contenders", achieved="champions",
    diff="shortfall", verdicts=('titlerace_absent', 'titlerace_fading', 'titlerace_converting'), floor_bp=3000, module=__name__, end_to_end=True)
TitleraceRow = _declared.row
TitleraceLine = _declared.line
TitleraceBoard = _declared.board
TitleraceSummary = _declared.summary
titlerace_board = _declared.board_fn
titlerace_summary = _declared.summary_fn
