"""Commentary position fill by feed.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "commentaryfill_no_rows", "no commentaryfill rows declared")
    refuse_range(commentaryfill_floor_bp, 0, 10000, "commentaryfill_floor_range",
                 "commentaryfill floor", " basis points")
    judged: list[CommentaryfillLine] = []
    for row in rows:
        refuse_negative("commentaryfill_count_negative",
                        f"commentaryfill row {row.commentaryfill_row_name!r}",
                        row.commentaryfill_row_positions, row.commentaryfill_row_commentators)
        commentaryfill_rate = basis_points_of(row.commentaryfill_row_commentators,
                                        row.commentaryfill_row_positions)
        commentaryfill_diff = (row.commentaryfill_row_positions
                         - row.commentaryfill_row_commentators)
        commentaryfill_verdict = (
            "commentaryfill_silent" if not row.commentaryfill_row_positions
            else "commentaryfill_thin" if commentaryfill_rate < commentaryfill_floor_bp
            else "commentaryfill_voiced")
        judged.append(CommentaryfillLine(row.commentaryfill_row_name,
                                row.commentaryfill_row_positions,
                                row.commentaryfill_row_commentators, commentaryfill_rate,
                                commentaryfill_diff, commentaryfill_verdict))
    commentaryfill_binding_line = max(
        judged, key=lambda line: line.commentaryfill_line_rate_bp)
    commentaryfill_overall = basis_points_of(
        sum(row.commentaryfill_row_commentators for row in rows),
        sum(row.commentaryfill_row_positions for row in rows))
    return CommentaryfillBoard(tuple(judged),
                       commentaryfill_binding_line.commentaryfill_line_name,
                       commentaryfill_overall,
                       sum(line.commentaryfill_line_spare for line in judged))


def commentaryfill_summary(board: CommentaryfillBoard) -> CommentaryfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    commentaryfill_headline = ("commentaryfill_summary_strong"
                         if board.commentaryfill_overall_bp >= 9000
                         else "commentaryfill_summary_watch")
    return CommentaryfillSummary(commentaryfill_headline, board.commentaryfill_binding,
                        board.commentaryfill_overall_bp)
