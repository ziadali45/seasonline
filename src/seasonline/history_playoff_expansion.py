"""Playoff expansion completion by phase.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "PlayoffgrowthBoard",
    "PlayoffgrowthLine",
    "PlayoffgrowthRow",
    "PlayoffgrowthSummary",
    "playoffgrowth_board",
    "playoffgrowth_summary",
)

(PlayoffgrowthRow, PlayoffgrowthLine, PlayoffgrowthBoard,
 PlayoffgrowthSummary, playoffgrowth_board,
 playoffgrowth_summary) = declare_board(
    "playoffgrowth", "Playoffgrowth", declared="milestones",
    achieved="completed", diff="shortfall",
    verdicts=('playoffgrowth_stalled',
              'playoffgrowth_dragging', 'playoffgrowth_expanding'),
    floor_bp=8000, module=__name__, end_to_end=True)
