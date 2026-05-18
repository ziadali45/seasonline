"""Playoff expansion completion by phase.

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
