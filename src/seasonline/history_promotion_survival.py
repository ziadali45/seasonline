"""Promoted club survival by decade.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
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
