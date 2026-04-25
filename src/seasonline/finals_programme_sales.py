"""Finals programme sales against print run.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('ProgrammesellRow', 'ProgrammesellLine', 'ProgrammesellBoard', 'ProgrammesellSummary', 'programmesell_board', 'programmesell_summary')

_declared = declare_board(
    "programmesell", "Programmesell", declared="printed", achieved="sold",
    diff="spare", verdicts=('programmesell_unsold', 'programmesell_slow', 'programmesell_selling'), floor_bp=8500, module=__name__, binding_by_rate=True)
ProgrammesellRow = _declared.row
ProgrammesellLine = _declared.line
ProgrammesellBoard = _declared.board
ProgrammesellSummary = _declared.summary
programmesell_board = _declared.board_fn
programmesell_summary = _declared.summary_fn
