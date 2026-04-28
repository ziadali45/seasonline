"""Cup upset rate by round across seasons.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('UpsetrateRow', 'UpsetrateLine', 'UpsetrateBoard', 'UpsetrateSummary', 'upsetrate_board', 'upsetrate_summary')

_declared = declare_board(
    "upsetrate", "Upsetrate", declared="ties", achieved="upsets",
    diff="failed", verdicts=('upsetrate_none', 'upsetrate_rare', 'upsetrate_volatile'), floor_bp=2000, module=__name__)
UpsetrateRow = _declared.row
UpsetrateLine = _declared.line
UpsetrateBoard = _declared.board
UpsetrateSummary = _declared.summary
upsetrate_board = _declared.board_fn
upsetrate_summary = _declared.summary_fn
