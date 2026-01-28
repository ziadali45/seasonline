"""Online safety moderation cover by channel.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("OnlinecoverBoard", "OnlinecoverLine", "OnlinecoverRow",
           "OnlinecoverSummary", "onlinecover_board", "onlinecover_summary")


class OnlinecoverRow(NamedTuple):
    """Declared online safety moderation cover by channel facts for one row."""

    onlinecover_row_name: str
    onlinecover_row_channels: int
    onlinecover_row_moderated: int


class OnlinecoverLine(NamedTuple):
    """Judged online safety moderation cover by channel line for one row."""

    onlinecover_line_name: str
    onlinecover_line_channels: int
    onlinecover_line_moderated: int
    onlinecover_line_rate_bp: int
    onlinecover_line_failed: int
    onlinecover_line_verdict: str


class OnlinecoverBoard(NamedTuple):
    """All online safety moderation cover by channel lines with the binding row named."""

    onlinecover_lines: tuple[OnlinecoverLine, ...]
    onlinecover_binding: str
    onlinecover_overall_bp: int
    onlinecover_total_failed: int


class OnlinecoverSummary(NamedTuple):
    """Headline online safety moderation cover by channel summary for operators."""

    onlinecover_summary_verdict: str
    onlinecover_summary_binding: str
    onlinecover_summary_overall_bp: int


def onlinecover_board(rows: Sequence[OnlinecoverRow], *,
                   onlinecover_floor_bp: int = 9000) -> OnlinecoverBoard:
    """Judge online safety moderation cover by channel row by row against the floor."""
    onlinecover_judged = judge_board(
        tuple((row.onlinecover_row_name, row.onlinecover_row_channels,
               row.onlinecover_row_moderated) for row in rows),
        floor_bp=onlinecover_floor_bp,
        verdicts=("onlinecover_unmoderated", "onlinecover_exposed", "onlinecover_moderated"),
        prefix="onlinecover")
    return OnlinecoverBoard(
        tuple(OnlinecoverLine(*line) for line in onlinecover_judged.judged_lines),
        onlinecover_judged.judged_binding, onlinecover_judged.judged_overall_bp,
        onlinecover_judged.judged_total_diff)


def onlinecover_summary(board: OnlinecoverBoard, *,
                   onlinecover_floor_bp: int = 9000) -> OnlinecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    return OnlinecoverSummary(
        summary_verdict("onlinecover", board.onlinecover_overall_bp,
                        onlinecover_floor_bp),
        board.onlinecover_binding, board.onlinecover_overall_bp)
