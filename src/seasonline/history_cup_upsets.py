"""Cup upset rate by round across seasons.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = (
    "UpsetrateBoard",
    "UpsetrateLine",
    "UpsetrateRow",
    "UpsetrateSummary",
    "upsetrate_board",
    "upsetrate_summary",
)

(UpsetrateRow, UpsetrateLine, UpsetrateBoard,
 UpsetrateSummary, upsetrate_board,
 upsetrate_summary) = declare_board(
    "upsetrate", "Upsetrate", declared="ties",
    achieved="upsets", diff="failed",
    verdicts=('upsetrate_none',
              'upsetrate_rare', 'upsetrate_volatile'),
    floor_bp=2000, module=__name__)
