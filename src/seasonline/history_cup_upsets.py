"""Cup upset rate by round across seasons.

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
