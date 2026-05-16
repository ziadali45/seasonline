"""Clean sheet rate by defensive era.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "SheetrateBoard",
    "SheetrateLine",
    "SheetrateRow",
    "SheetrateSummary",
    "sheetrate_board",
    "sheetrate_summary",
)

(SheetrateRow, SheetrateLine, SheetrateBoard,
 SheetrateSummary, sheetrate_board,
 sheetrate_summary) = declare_board(
    "sheetrate", "Sheetrate", declared="matches",
    achieved="clean_sheets", diff="failed",
    verdicts=('sheetrate_leaking',
              'sheetrate_open', 'sheetrate_solid'),
    floor_bp=3000, module=__name__)
