"""Sponsor yield against contracted value.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "SponsoryieldBoard",
    "SponsoryieldLine",
    "SponsoryieldRow",
    "SponsoryieldSummary",
    "sponsoryield_board",
    "sponsoryield_summary",
)

(SponsoryieldRow, SponsoryieldLine, SponsoryieldBoard,
 SponsoryieldSummary, sponsoryield_board,
 sponsoryield_summary) = declare_board(
    "sponsoryield", "Sponsoryield", declared="contracted_cents",
    achieved="delivered_cents", diff="gap_cents",
    verdicts=('sponsoryield_dormant',
              'sponsoryield_soft', 'sponsoryield_delivering'),
    floor_bp=8500, module=__name__)
