"""Finals ceremony cue timing against plan.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('CueclockRow', 'CueclockLine', 'CueclockBoard', 'CueclockSummary', 'cueclock_board', 'cueclock_summary')

_declared = declare_board(
    "cueclock", "Cueclock", declared="planned_minutes", achieved="actual_minutes",
    diff="variance", verdicts=('cueclock_early', 'cueclock_drifting', 'cueclock_on_cue'), floor_bp=10000, module=__name__, against_plan=True)
CueclockRow = _declared.row
CueclockLine = _declared.line
CueclockBoard = _declared.board
CueclockSummary = _declared.summary
cueclock_board = _declared.board_fn
cueclock_summary = _declared.summary_fn
