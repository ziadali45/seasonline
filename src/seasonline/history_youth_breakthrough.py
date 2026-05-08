"""Youth breakthrough rate by academy cohort.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "BreakthroughBoard",
    "BreakthroughLine",
    "BreakthroughRow",
    "BreakthroughSummary",
    "breakthrough_board",
    "breakthrough_summary",
)

(BreakthroughRow, BreakthroughLine, BreakthroughBoard,
 BreakthroughSummary, breakthrough_board,
 breakthrough_summary) = declare_board(
    "breakthrough", "Breakthrough", declared="scholars",
    achieved="debutants", diff="shortfall",
    verdicts=('breakthrough_absent',
              'breakthrough_narrow', 'breakthrough_flowing'),
    floor_bp=2000, module=__name__, end_to_end=True)
