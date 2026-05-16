"""Historical attendance against capacity.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "GatehistoryBoard",
    "GatehistoryLine",
    "GatehistoryRow",
    "GatehistorySummary",
    "gatehistory_board",
    "gatehistory_summary",
)

(GatehistoryRow, GatehistoryLine, GatehistoryBoard,
 GatehistorySummary, gatehistory_board,
 gatehistory_summary) = declare_board(
    "gatehistory", "Gatehistory", declared="capacity",
    achieved="average_gate", diff="spare",
    verdicts=('gatehistory_empty',
              'gatehistory_thin', 'gatehistory_strong'),
    floor_bp=7000, module=__name__, binding_by_rate=True)
