"""Finals supporter coach loading by route.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('CoachloadRow', 'CoachloadLine', 'CoachloadBoard', 'CoachloadSummary', 'coachload_board', 'coachload_summary')

_declared = declare_board(
    "coachload", "Coachload", declared="seats", achieved="passengers",
    diff="spare", verdicts=('coachload_idle', 'coachload_light', 'coachload_full'), floor_bp=8000, module=__name__, binding_by_rate=True)
CoachloadRow = _declared.row
CoachloadLine = _declared.line
CoachloadBoard = _declared.board
CoachloadSummary = _declared.summary
coachload_board = _declared.board_fn
coachload_summary = _declared.summary_fn
