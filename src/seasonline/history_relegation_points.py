"""Relegation safety margin by season band.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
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
