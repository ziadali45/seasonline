"""Finals steward post fill by sector.

Judged against declared capacity, with the fullest area named
and spare capacity stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("PostfillBoard", "PostfillLine", "PostfillRow",
           "PostfillSummary", "postfill_board", "postfill_summary")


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
    postfill_judged = judge_board(
        tuple((row.postfill_row_name, row.postfill_row_posts,
               row.postfill_row_stewards) for row in rows),
        floor_bp=postfill_floor_bp,
        verdicts=("postfill_unmanned", "postfill_thin", "postfill_covered"),
        prefix="postfill", binding_by_rate=True)
    return PostfillBoard(
        tuple(PostfillLine(*line) for line in postfill_judged.judged_lines),
        postfill_judged.judged_binding, postfill_judged.judged_overall_bp,
        postfill_judged.judged_total_diff)


def postfill_summary(board: PostfillBoard, *,
                   postfill_floor_bp: int = 9000) -> PostfillSummary:
    """Headline verdict: overall rate against the declared floor."""
    return PostfillSummary(
        summary_verdict("postfill", board.postfill_overall_bp,
                        postfill_floor_bp),
        board.postfill_binding, board.postfill_overall_bp)
