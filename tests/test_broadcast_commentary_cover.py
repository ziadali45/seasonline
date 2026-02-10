"""Commentary position fill by feed board."""

from seasonline.broadcast_commentary_cover import (
    CommentaryfillRow,
    commentaryfill_board,
    commentaryfill_summary,
)
from tests.factories import board_refusals


def test_commentaryfill_rates_binding_and_summary() -> None:
    board = commentaryfill_board((
        CommentaryfillRow("world feed", 10, 10),
        CommentaryfillRow("club feed", 8, 6),
        CommentaryfillRow("radio feed", 6, 6),
    ))
    assert [line.commentaryfill_line_rate_bp
            for line in board.commentaryfill_lines] == [10000, 7500, 10000]
    assert [line.commentaryfill_line_verdict
            for line in board.commentaryfill_lines] == [
        'commentaryfill_voiced',
        'commentaryfill_thin',
        'commentaryfill_voiced']
    assert board.commentaryfill_binding == "world feed"
    assert board.commentaryfill_overall_bp == 9166
    assert board.commentaryfill_total_spare == 2
    summary = commentaryfill_summary(board)
    assert summary.commentaryfill_summary_verdict == "commentaryfill_summary_strong"
    assert summary.commentaryfill_summary_binding == "world feed"
    assert summary.commentaryfill_summary_overall_bp == 9166


def test_commentaryfill_refusals() -> None:
    board_refusals("commentaryfill", commentaryfill_board, CommentaryfillRow)
