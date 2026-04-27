"""Matchday operating cost against budget.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('MatchcostRow', 'MatchcostLine', 'MatchcostBoard', 'MatchcostSummary', 'matchcost_board', 'matchcost_summary')

_declared = declare_board(
    "matchcost", "Matchcost", declared="budget_cents", achieved="spent_cents",
    diff="gap_cents", verdicts=('matchcost_unbudgeted', 'matchcost_over', 'matchcost_within'), floor_bp=9000, module=__name__)
MatchcostRow = _declared.row
MatchcostLine = _declared.line
MatchcostBoard = _declared.board
MatchcostSummary = _declared.summary
matchcost_board = _declared.board_fn
matchcost_summary = _declared.summary_fn
