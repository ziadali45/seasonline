"""Highlights turnaround against deadline.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "HighlightclockBoard",
    "HighlightclockLine",
    "HighlightclockRow",
    "HighlightclockSummary",
    "highlightclock_board",
    "highlightclock_summary",
)

(HighlightclockRow, HighlightclockLine, HighlightclockBoard,
 HighlightclockSummary, highlightclock_board,
 highlightclock_summary) = declare_board(
    "highlightclock", "Highlightclock", declared="deadline_minutes",
    achieved="actual_minutes", diff="variance",
    verdicts=('highlightclock_early',
              'highlightclock_late', 'highlightclock_ready'),
    floor_bp=10000, module=__name__, against_plan=True)
