"""Finals weather watch readings within limits.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "StormwatchBoard",
    "StormwatchLine",
    "StormwatchRow",
    "StormwatchSummary",
    "stormwatch_board",
    "stormwatch_summary",
)

(StormwatchRow, StormwatchLine, StormwatchBoard,
 StormwatchSummary, stormwatch_board,
 stormwatch_summary) = declare_board(
    "stormwatch", "Stormwatch", declared="readings",
    achieved="in_limit", diff="failed",
    verdicts=('stormwatch_blind',
              'stormwatch_exposed', 'stormwatch_watched'),
    floor_bp=9000, module=__name__)
