"""Finals accessible seating fill by stand.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "AccessfillBoard",
    "AccessfillLine",
    "AccessfillRow",
    "AccessfillSummary",
    "accessfill_board",
    "accessfill_summary",
)

(AccessfillRow, AccessfillLine, AccessfillBoard,
 AccessfillSummary, accessfill_board,
 accessfill_summary) = declare_board(
    "accessfill", "Accessfill", declared="spaces",
    achieved="occupied", diff="spare",
    verdicts=('accessfill_empty',
              'accessfill_quiet', 'accessfill_full'),
    floor_bp=8000, module=__name__, binding_by_rate=True)
