"""Playoff expansion completion by phase.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('PlayoffgrowthRow', 'PlayoffgrowthLine', 'PlayoffgrowthBoard', 'PlayoffgrowthSummary', 'playoffgrowth_board', 'playoffgrowth_summary')

_declared = declare_board(
    "playoffgrowth", "Playoffgrowth", declared="milestones", achieved="completed",
    diff="shortfall", verdicts=('playoffgrowth_stalled', 'playoffgrowth_dragging', 'playoffgrowth_expanding'), floor_bp=8000, module=__name__, end_to_end=True)
PlayoffgrowthRow = _declared.row
PlayoffgrowthLine = _declared.line
PlayoffgrowthBoard = _declared.board
PlayoffgrowthSummary = _declared.summary
playoffgrowth_board = _declared.board_fn
playoffgrowth_summary = _declared.summary_fn
