"""Trophy engraving turnaround against plan.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('EngraveclockRow', 'EngraveclockLine', 'EngraveclockBoard', 'EngraveclockSummary', 'engraveclock_board', 'engraveclock_summary')

_declared = declare_board(
    "engraveclock", "Engraveclock", declared="planned_minutes", achieved="actual_minutes",
    diff="variance", verdicts=('engraveclock_early', 'engraveclock_late', 'engraveclock_ready'), floor_bp=10000, module=__name__, against_plan=True)
EngraveclockRow = _declared.row
EngraveclockLine = _declared.line
EngraveclockBoard = _declared.board
EngraveclockSummary = _declared.summary
engraveclock_board = _declared.board_fn
engraveclock_summary = _declared.summary_fn
