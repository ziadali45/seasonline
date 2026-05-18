"""Relegation safety margin by season band.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "SafetymarginBoard",
    "SafetymarginLine",
    "SafetymarginRow",
    "SafetymarginSummary",
    "safetymargin_board",
    "safetymargin_summary",
)

(SafetymarginRow, SafetymarginLine, SafetymarginBoard,
 SafetymarginSummary, safetymargin_board,
 safetymargin_summary) = declare_board(
    "safetymargin", "Safetymargin", declared="points_available",
    achieved="points_won", diff="failed",
    verdicts=('safetymargin_down',
              'safetymargin_tight', 'safetymargin_safe'),
    floor_bp=5000, module=__name__)
