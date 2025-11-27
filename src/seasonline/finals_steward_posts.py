"""Finals steward post fill by sector.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("PostfillBoard", "PostfillLine", "PostfillRow", "PostfillSummary",
           "postfill_board", "postfill_summary")


class PostfillRow(NamedTuple):
    """Declared finals steward post fill by sector facts for one row."""

    postfill_row_name: str
    postfill_row_posts: int
    postfill_row_stewards: int


class PostfillLine(NamedTuple):
    """Judged finals steward post fill by sector line for one row."""

    postfill_line_name: str
    postfill_line_posts: int
    postfill_line_stewards: int
    postfill_line_rate_bp: int
    postfill_line_spare: int
    postfill_line_verdict: str


class PostfillBoard(NamedTuple):
    """All finals steward post fill by sector lines with the binding row named."""

    postfill_lines: tuple[PostfillLine, ...]
    postfill_binding: str
    postfill_overall_bp: int
    postfill_total_spare: int


class PostfillSummary(NamedTuple):
    """Headline finals steward post fill by sector summary for operators."""

    postfill_summary_verdict: str
    postfill_summary_binding: str
    postfill_summary_overall_bp: int


def postfill_board(rows: Sequence[PostfillRow], *,
                   postfill_floor_bp: int = 9000) -> PostfillBoard:
    """Judge finals steward post fill by sector row by row against the floor."""
    refuse_empty(rows, "postfill_no_rows", "no postfill rows declared")
    refuse_range(postfill_floor_bp, 0, 10000, "postfill_floor_range",
                 "postfill floor", " basis points")
    judged: list[PostfillLine] = []
    for row in rows:
        refuse_negative("postfill_count_negative",
                        f"postfill row {row.postfill_row_name!r}",
                        row.postfill_row_posts, row.postfill_row_stewards)
        postfill_rate = basis_points_of(row.postfill_row_stewards,
                                        row.postfill_row_posts)
        postfill_diff = row.postfill_row_posts - row.postfill_row_stewards
        postfill_verdict = ("postfill_unmanned" if not row.postfill_row_posts
                            else "postfill_thin" if postfill_rate < postfill_floor_bp
                            else "postfill_covered")
        judged.append(PostfillLine(row.postfill_row_name,
                                row.postfill_row_posts,
                                row.postfill_row_stewards, postfill_rate,
                                postfill_diff, postfill_verdict))
    postfill_binding_line = max(
        judged, key=lambda line: line.postfill_line_rate_bp)
    postfill_overall = basis_points_of(
        sum(row.postfill_row_stewards for row in rows),
        sum(row.postfill_row_posts for row in rows))
    return PostfillBoard(tuple(judged),
                       postfill_binding_line.postfill_line_name,
                       postfill_overall,
                       sum(line.postfill_line_spare for line in judged))


def postfill_summary(board: PostfillBoard) -> PostfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    postfill_headline = ("postfill_summary_strong"
                         if board.postfill_overall_bp >= 9000
                         else "postfill_summary_watch")
    return PostfillSummary(postfill_headline, board.postfill_binding,
                        board.postfill_overall_bp)
