"""Ticket yield against face value by stand.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "TicketyieldBoard",
    "TicketyieldLine",
    "TicketyieldRow",
    "TicketyieldSummary",
    "ticketyield_board",
    "ticketyield_summary",
)

(TicketyieldRow, TicketyieldLine, TicketyieldBoard,
 TicketyieldSummary, ticketyield_board,
 ticketyield_summary) = declare_board(
    "ticketyield", "Ticketyield", declared="face_cents",
    achieved="taken_cents", diff="gap_cents",
    verdicts=('ticketyield_empty',
              'ticketyield_discounted', 'ticketyield_full'),
    floor_bp=8000, module=__name__)
