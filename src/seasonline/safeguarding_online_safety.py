"""Online safety moderation cover by channel.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "onlinecover_no_rows", "no onlinecover rows declared")
    refuse_range(onlinecover_floor_bp, 0, 10000, "onlinecover_floor_range",
                 "onlinecover floor", " basis points")
    judged: list[OnlinecoverLine] = []
    for row in rows:
        refuse_negative("onlinecover_count_negative",
                        f"onlinecover row {row.onlinecover_row_name!r}",
                        row.onlinecover_row_channels, row.onlinecover_row_moderated)
        onlinecover_rate = basis_points_of(row.onlinecover_row_moderated,
                                        row.onlinecover_row_channels)
        onlinecover_diff = (row.onlinecover_row_channels
                         - row.onlinecover_row_moderated)
        onlinecover_verdict = (
            "onlinecover_unmoderated" if not row.onlinecover_row_channels
            else "onlinecover_exposed" if onlinecover_rate < onlinecover_floor_bp
            else "onlinecover_moderated")
        judged.append(OnlinecoverLine(row.onlinecover_row_name,
                                row.onlinecover_row_channels,
                                row.onlinecover_row_moderated, onlinecover_rate,
                                onlinecover_diff, onlinecover_verdict))
    onlinecover_binding_line = max(
        judged, key=lambda line: line.onlinecover_line_failed)
    onlinecover_overall = basis_points_of(
        sum(row.onlinecover_row_moderated for row in rows),
        sum(row.onlinecover_row_channels for row in rows))
    return OnlinecoverBoard(tuple(judged),
                       onlinecover_binding_line.onlinecover_line_name,
                       onlinecover_overall,
                       sum(line.onlinecover_line_failed for line in judged))


def onlinecover_summary(board: OnlinecoverBoard) -> OnlinecoverSummary:
    """Headline verdict: overall rate against the declared floor."""
    onlinecover_headline = ("onlinecover_summary_strong"
                         if board.onlinecover_overall_bp >= 9000
                         else "onlinecover_summary_watch")
    return OnlinecoverSummary(onlinecover_headline, board.onlinecover_binding,
                        board.onlinecover_overall_bp)
