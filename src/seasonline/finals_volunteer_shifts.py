"""Finals volunteer shift fill by team.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "VolunteerfillBoard",
    "VolunteerfillLine",
    "VolunteerfillRow",
    "VolunteerfillSummary",
    "volunteerfill_board",
    "volunteerfill_summary",
)

(VolunteerfillRow, VolunteerfillLine, VolunteerfillBoard,
 VolunteerfillSummary, volunteerfill_board,
 volunteerfill_summary) = declare_board(
    "volunteerfill", "Volunteerfill", declared="shifts",
    achieved="volunteers", diff="spare",
    verdicts=('volunteerfill_unmanned',
              'volunteerfill_thin', 'volunteerfill_covered'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
