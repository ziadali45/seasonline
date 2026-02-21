"""Ball crew post cover against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("BallcrewBoard", "BallcrewLine", "BallcrewRow",
           "BallcrewSummary", "ballcrew_board", "ballcrew_summary")


class BallcrewRow(NamedTuple):
    """Declared ball crew post cover against plan facts for one row."""

    ballcrew_row_name: str
    ballcrew_row_planned_posts: int
    ballcrew_row_staffed_posts: int


class BallcrewLine(NamedTuple):
    """Judged ball crew post cover against plan line for one row."""

    ballcrew_line_name: str
    ballcrew_line_planned_posts: int
    ballcrew_line_staffed_posts: int
    ballcrew_line_rate_bp: int
    ballcrew_line_variance: int
    ballcrew_line_verdict: str


class BallcrewBoard(NamedTuple):
    """All ball crew post cover against plan lines with the binding row named."""

    ballcrew_lines: tuple[BallcrewLine, ...]
    ballcrew_binding: str
    ballcrew_overall_bp: int
    ballcrew_total_variance: int


class BallcrewSummary(NamedTuple):
    """Headline ball crew post cover against plan summary for operators."""

    ballcrew_summary_verdict: str
    ballcrew_summary_binding: str
    ballcrew_summary_overall_bp: int


def ballcrew_board(rows: Sequence[BallcrewRow], *,
                   ballcrew_floor_bp: int = 10000) -> BallcrewBoard:
    """Judge ball crew post cover against plan row by row against the floor."""
    ballcrew_judged = judge_board(
        tuple((row.ballcrew_row_name, row.ballcrew_row_planned_posts,
               row.ballcrew_row_staffed_posts) for row in rows),
        floor_bp=ballcrew_floor_bp,
        verdicts=("ballcrew_dark", "ballcrew_thin", "ballcrew_ready"),
        prefix="ballcrew", against_plan=True)
    return BallcrewBoard(
        tuple(BallcrewLine(*line) for line in ballcrew_judged.judged_lines),
        ballcrew_judged.judged_binding, ballcrew_judged.judged_overall_bp,
        ballcrew_judged.judged_total_diff)


def ballcrew_summary(board: BallcrewBoard, *,
                   ballcrew_floor_bp: int = 10000) -> BallcrewSummary:
    """Headline verdict: overall rate against the declared floor."""
    return BallcrewSummary(
        summary_verdict("ballcrew", board.ballcrew_overall_bp,
                        ballcrew_floor_bp),
        board.ballcrew_binding, board.ballcrew_overall_bp)
