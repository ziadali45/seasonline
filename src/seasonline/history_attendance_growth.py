"""Historical attendance against capacity.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('GatehistoryRow', 'GatehistoryLine', 'GatehistoryBoard', 'GatehistorySummary', 'gatehistory_board', 'gatehistory_summary')

_declared = declare_board(
    "gatehistory", "Gatehistory", declared="capacity", achieved="average_gate",
    diff="spare", verdicts=('gatehistory_empty', 'gatehistory_thin', 'gatehistory_strong'), floor_bp=7000, module=__name__, binding_by_rate=True)
GatehistoryRow = _declared.row
GatehistoryLine = _declared.line
GatehistoryBoard = _declared.board
GatehistorySummary = _declared.summary
gatehistory_board = _declared.board_fn
gatehistory_summary = _declared.summary_fn
