"""Commentary position fill by feed.

Declared facts only; nothing is estimated or silently corrected.
Judged as exact basis points, with the binding row named and the
overall rate stated exactly (see judged_board.declare_board).
"""

from seasonline.judged_board import declare_board

__all__ = ('CommentaryfillRow', 'CommentaryfillLine', 'CommentaryfillBoard', 'CommentaryfillSummary', 'commentaryfill_board', 'commentaryfill_summary')

_declared = declare_board(
    "commentaryfill", "Commentaryfill", declared="positions", achieved="commentators",
    diff="spare", verdicts=('commentaryfill_silent', 'commentaryfill_thin', 'commentaryfill_voiced'), floor_bp=9000, module=__name__, binding_by_rate=True)
CommentaryfillRow = _declared.row
CommentaryfillLine = _declared.line
CommentaryfillBoard = _declared.board
CommentaryfillSummary = _declared.summary
commentaryfill_board = _declared.board_fn
commentaryfill_summary = _declared.summary_fn
