"""Finals hospitality cover fill by lounge.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "CoverfillBoard",
    "CoverfillLine",
    "CoverfillRow",
    "CoverfillSummary",
    "coverfill_board",
    "coverfill_summary",
)

(CoverfillRow, CoverfillLine, CoverfillBoard,
 CoverfillSummary, coverfill_board,
 coverfill_summary) = declare_board(
    "coverfill", "Coverfill", declared="covers",
    achieved="guests", diff="spare",
    verdicts=('coverfill_empty',
              'coverfill_quiet', 'coverfill_full'),
    floor_bp=8000, module=__name__, binding_by_rate=True)
