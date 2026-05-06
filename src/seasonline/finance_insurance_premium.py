"""Insurance premium cover by policy.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "PremiumcoverBoard",
    "PremiumcoverLine",
    "PremiumcoverRow",
    "PremiumcoverSummary",
    "premiumcover_board",
    "premiumcover_summary",
)

(PremiumcoverRow, PremiumcoverLine, PremiumcoverBoard,
 PremiumcoverSummary, premiumcover_board,
 premiumcover_summary) = declare_board(
    "premiumcover", "Premiumcover", declared="premium_cents",
    achieved="funded_cents", diff="gap_cents",
    verdicts=('premiumcover_uninsured',
              'premiumcover_partial', 'premiumcover_covered'),
    floor_bp=9500, module=__name__)
