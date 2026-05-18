"""Promoted club survival by decade.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "SurvivalrateBoard",
    "SurvivalrateLine",
    "SurvivalrateRow",
    "SurvivalrateSummary",
    "survivalrate_board",
    "survivalrate_summary",
)

(SurvivalrateRow, SurvivalrateLine, SurvivalrateBoard,
 SurvivalrateSummary, survivalrate_board,
 survivalrate_summary) = declare_board(
    "survivalrate", "Survivalrate", declared="promoted",
    achieved="survived", diff="shortfall",
    verdicts=('survivalrate_absent',
              'survivalrate_fragile', 'survivalrate_established'),
    floor_bp=5000, module=__name__, end_to_end=True)
