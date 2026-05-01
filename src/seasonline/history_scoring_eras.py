"""Historical scoring rate by era.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('GoalhistoryRow', 'GoalhistoryLine', 'GoalhistoryBoard', 'GoalhistorySummary', 'goalhistory_board', 'goalhistory_summary')

_declared = declare_board(
    "goalhistory", "Goalhistory", declared="matches_x10", achieved="goals_x10",
    diff="failed", verdicts=('goalhistory_blank', 'goalhistory_tight', 'goalhistory_open'), floor_bp=2500, module=__name__)
GoalhistoryRow = _declared.row
GoalhistoryLine = _declared.line
GoalhistoryBoard = _declared.board
GoalhistorySummary = _declared.summary
goalhistory_board = _declared.board_fn
goalhistory_summary = _declared.summary_fn
