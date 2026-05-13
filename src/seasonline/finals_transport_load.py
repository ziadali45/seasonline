"""Finals supporter coach loading by route.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "CoachloadBoard",
    "CoachloadLine",
    "CoachloadRow",
    "CoachloadSummary",
    "coachload_board",
    "coachload_summary",
)

(CoachloadRow, CoachloadLine, CoachloadBoard,
 CoachloadSummary, coachload_board,
 coachload_summary) = declare_board(
    "coachload", "Coachload", declared="seats",
    achieved="passengers", diff="spare",
    verdicts=('coachload_idle',
              'coachload_light', 'coachload_full'),
    floor_bp=8000, module=__name__, binding_by_rate=True)
