"""Commentary position fill by feed.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("CommentaryfillBoard", "CommentaryfillLine", "CommentaryfillRow",
           "CommentaryfillSummary", "commentaryfill_board", "commentaryfill_summary")


class CommentaryfillRow(NamedTuple):
    """Declared commentary position fill by feed facts for one row."""

    commentaryfill_row_name: str
    commentaryfill_row_positions: int
    commentaryfill_row_commentators: int


class CommentaryfillLine(NamedTuple):
    """Judged commentary position fill by feed line for one row."""

    commentaryfill_line_name: str
    commentaryfill_line_positions: int
    commentaryfill_line_commentators: int
    commentaryfill_line_rate_bp: int
    commentaryfill_line_spare: int
    commentaryfill_line_verdict: str


class CommentaryfillBoard(NamedTuple):
    """All commentary position fill by feed lines with the binding row named."""

    commentaryfill_lines: tuple[CommentaryfillLine, ...]
    commentaryfill_binding: str
    commentaryfill_overall_bp: int
    commentaryfill_total_spare: int


class CommentaryfillSummary(NamedTuple):
    """Headline commentary position fill by feed summary for operators."""

    commentaryfill_summary_verdict: str
    commentaryfill_summary_binding: str
    commentaryfill_summary_overall_bp: int


def commentaryfill_board(rows: Sequence[CommentaryfillRow], *,
                   commentaryfill_floor_bp: int = 9000) -> CommentaryfillBoard:
    """Judge commentary position fill by feed row by row against the floor."""
    commentaryfill_judged = judge_board(
        tuple((row.commentaryfill_row_name, row.commentaryfill_row_positions,
               row.commentaryfill_row_commentators) for row in rows),
        floor_bp=commentaryfill_floor_bp,
        verdicts=("commentaryfill_silent", "commentaryfill_thin", "commentaryfill_voiced"),
        prefix="commentaryfill", binding_by_rate=True)
    return CommentaryfillBoard(
        tuple(CommentaryfillLine(*line) for line in commentaryfill_judged.judged_lines),
        commentaryfill_judged.judged_binding, commentaryfill_judged.judged_overall_bp,
        commentaryfill_judged.judged_total_diff)


def commentaryfill_summary(board: CommentaryfillBoard, *,
                   commentaryfill_floor_bp: int = 9000) -> CommentaryfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return CommentaryfillSummary(
        summary_verdict("commentaryfill", board.commentaryfill_overall_bp,
                        commentaryfill_floor_bp),
        board.commentaryfill_binding, board.commentaryfill_overall_bp)
