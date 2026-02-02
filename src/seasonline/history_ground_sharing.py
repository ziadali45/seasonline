"""Ground sharing seasons completed by club.

Judged stage by stage, with the largest shortfall named and the
end-to-end rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SharehistoryBoard", "SharehistoryLine", "SharehistoryRow",
           "SharehistorySummary", "sharehistory_board", "sharehistory_summary")


class SharehistoryRow(NamedTuple):
    """Declared ground sharing seasons completed by club facts for one row."""

    sharehistory_row_name: str
    sharehistory_row_agreements: int
    sharehistory_row_completed: int


class SharehistoryLine(NamedTuple):
    """Judged ground sharing seasons completed by club line for one row."""

    sharehistory_line_name: str
    sharehistory_line_agreements: int
    sharehistory_line_completed: int
    sharehistory_line_rate_bp: int
    sharehistory_line_shortfall: int
    sharehistory_line_verdict: str


class SharehistoryBoard(NamedTuple):
    """All ground sharing seasons completed by club lines with the binding row named."""

    sharehistory_lines: tuple[SharehistoryLine, ...]
    sharehistory_binding: str
    sharehistory_overall_bp: int
    sharehistory_total_shortfall: int


class SharehistorySummary(NamedTuple):
    """Headline ground sharing seasons completed by club summary for operators."""

    sharehistory_summary_verdict: str
    sharehistory_summary_binding: str
    sharehistory_summary_overall_bp: int


def sharehistory_board(rows: Sequence[SharehistoryRow], *,
                   sharehistory_floor_bp: int = 8000) -> SharehistoryBoard:
    """Judge ground sharing seasons completed by club row by row against the floor."""
    sharehistory_judged = judge_board(
        tuple((row.sharehistory_row_name, row.sharehistory_row_agreements,
               row.sharehistory_row_completed) for row in rows),
        floor_bp=sharehistory_floor_bp,
        verdicts=("sharehistory_unstarted", "sharehistory_fragile", "sharehistory_stable"),
        prefix="sharehistory", end_to_end=True)
    return SharehistoryBoard(
        tuple(SharehistoryLine(*line) for line in sharehistory_judged.judged_lines),
        sharehistory_judged.judged_binding, sharehistory_judged.judged_overall_bp,
        sharehistory_judged.judged_total_diff)


def sharehistory_summary(board: SharehistoryBoard, *,
                   sharehistory_floor_bp: int = 8000) -> SharehistorySummary:
    """Headline verdict: overall rate against the declared floor."""
    return SharehistorySummary(
        summary_verdict("sharehistory", board.sharehistory_overall_bp,
                        sharehistory_floor_bp),
        board.sharehistory_binding, board.sharehistory_overall_bp)
