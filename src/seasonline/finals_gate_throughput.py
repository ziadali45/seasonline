"""Finals gate throughput by entrance.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('GateflowRow', 'GateflowLine', 'GateflowBoard', 'GateflowSummary', 'gateflow_board', 'gateflow_summary')

_declared = declare_board(
    "gateflow", "Gateflow", declared="capacity", achieved="admitted",
    diff="spare", verdicts=('gateflow_idle', 'gateflow_tight', 'gateflow_flowing'), floor_bp=8500, module=__name__, binding_by_rate=True)
GateflowRow = _declared.row
GateflowLine = _declared.line
GateflowBoard = _declared.board
GateflowSummary = _declared.summary
gateflow_board = _declared.board_fn
gateflow_summary = _declared.summary_fn
