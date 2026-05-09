"""Archive rights clearance by era.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "RightscoverBoard",
    "RightscoverLine",
    "RightscoverRow",
    "RightscoverSummary",
    "rightscover_board",
    "rightscover_summary",
)

(RightscoverRow, RightscoverLine, RightscoverBoard,
 RightscoverSummary, rightscover_board,
 rightscover_summary) = declare_board(
    "rightscover", "Rightscover", declared="matches",
    achieved="cleared", diff="shortfall",
    verdicts=('rightscover_uncleared',
              'rightscover_partial', 'rightscover_cleared'),
    floor_bp=8500, module=__name__, end_to_end=True)
