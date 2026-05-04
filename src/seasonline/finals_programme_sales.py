"""Finals programme sales against print run.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "ProgrammesellBoard",
    "ProgrammesellLine",
    "ProgrammesellRow",
    "ProgrammesellSummary",
    "programmesell_board",
    "programmesell_summary",
)

(ProgrammesellRow, ProgrammesellLine, ProgrammesellBoard,
 ProgrammesellSummary, programmesell_board,
 programmesell_summary) = declare_board(
    "programmesell", "Programmesell", declared="printed",
    achieved="sold", diff="spare",
    verdicts=('programmesell_unsold',
              'programmesell_slow', 'programmesell_selling'),
    floor_bp=8500, module=__name__, binding_by_rate=True)
