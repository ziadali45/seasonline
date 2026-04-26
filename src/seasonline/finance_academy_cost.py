"""Academy cost recovery by age group.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('AcademycostRow', 'AcademycostLine', 'AcademycostBoard', 'AcademycostSummary', 'academycost_board', 'academycost_summary')

_declared = declare_board(
    "academycost", "Academycost", declared="cost_cents", achieved="recovered_cents",
    diff="gap_cents", verdicts=('academycost_unfunded', 'academycost_subsidised', 'academycost_recovering'), floor_bp=6000, module=__name__)
AcademycostRow = _declared.row
AcademycostLine = _declared.line
AcademycostBoard = _declared.board
AcademycostSummary = _declared.summary
academycost_board = _declared.board_fn
academycost_summary = _declared.summary_fn
