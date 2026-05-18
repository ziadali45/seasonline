"""Historical scoring rate by era.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GoalhistoryBoard",
    "GoalhistoryLine",
    "GoalhistoryRow",
    "GoalhistorySummary",
    "goalhistory_board",
    "goalhistory_summary",
)

(GoalhistoryRow, GoalhistoryLine, GoalhistoryBoard,
 GoalhistorySummary, goalhistory_board,
 goalhistory_summary) = declare_board(
    "goalhistory", "Goalhistory", declared="matches_x10",
    achieved="goals_x10", diff="failed",
    verdicts=('goalhistory_blank',
              'goalhistory_tight', 'goalhistory_open'),
    floor_bp=2500, module=__name__)
