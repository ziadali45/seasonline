"""Highlights turnaround against deadline.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('HighlightclockRow', 'HighlightclockLine', 'HighlightclockBoard', 'HighlightclockSummary', 'highlightclock_board', 'highlightclock_summary')

_declared = declare_board(
    "highlightclock", "Highlightclock", declared="deadline_minutes", achieved="actual_minutes",
    diff="variance", verdicts=('highlightclock_early', 'highlightclock_late', 'highlightclock_ready'), floor_bp=10000, module=__name__, against_plan=True)
HighlightclockRow = _declared.row
HighlightclockLine = _declared.line
HighlightclockBoard = _declared.board
HighlightclockSummary = _declared.summary
highlightclock_board = _declared.board_fn
highlightclock_summary = _declared.summary_fn
