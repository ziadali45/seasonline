"""Ticket yield against face value by stand.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('TicketyieldRow', 'TicketyieldLine', 'TicketyieldBoard', 'TicketyieldSummary', 'ticketyield_board', 'ticketyield_summary')

_declared = declare_board(
    "ticketyield", "Ticketyield", declared="face_cents", achieved="taken_cents",
    diff="gap_cents", verdicts=('ticketyield_empty', 'ticketyield_discounted', 'ticketyield_full'), floor_bp=8000, module=__name__)
TicketyieldRow = _declared.row
TicketyieldLine = _declared.line
TicketyieldBoard = _declared.board
TicketyieldSummary = _declared.summary
ticketyield_board = _declared.board_fn
ticketyield_summary = _declared.summary_fn
