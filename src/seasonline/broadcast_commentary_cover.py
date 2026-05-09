"""Commentary position fill by feed.

"""

from seasonline.judged_board import declare_board

__all__ = (
    "CommentaryfillBoard",
    "CommentaryfillLine",
    "CommentaryfillRow",
    "CommentaryfillSummary",
    "commentaryfill_board",
    "commentaryfill_summary",
)

(CommentaryfillRow, CommentaryfillLine, CommentaryfillBoard,
 CommentaryfillSummary, commentaryfill_board,
 commentaryfill_summary) = declare_board(
    "commentaryfill", "Commentaryfill", declared="positions",
    achieved="commentators", diff="spare",
    verdicts=('commentaryfill_silent',
              'commentaryfill_thin', 'commentaryfill_voiced'),
    floor_bp=9000, module=__name__, binding_by_rate=True)
