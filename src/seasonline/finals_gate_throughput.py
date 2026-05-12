"""Finals gate throughput by entrance.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GateflowBoard",
    "GateflowLine",
    "GateflowRow",
    "GateflowSummary",
    "gateflow_board",
    "gateflow_summary",
)

(GateflowRow, GateflowLine, GateflowBoard,
 GateflowSummary, gateflow_board,
 gateflow_summary) = declare_board(
    "gateflow", "Gateflow", declared="capacity",
    achieved="admitted", diff="spare",
    verdicts=('gateflow_idle',
              'gateflow_tight', 'gateflow_flowing'),
    floor_bp=8500, module=__name__, binding_by_rate=True)
