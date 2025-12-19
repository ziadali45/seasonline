"""Subtitle accuracy by programme strand.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("SubtitlerateBoard", "SubtitlerateLine", "SubtitlerateRow",
           "SubtitlerateSummary", "subtitlerate_board", "subtitlerate_summary")


class SubtitlerateRow(NamedTuple):
    """Declared subtitle accuracy by programme strand facts for one row."""

    subtitlerate_row_name: str
    subtitlerate_row_lines: int
    subtitlerate_row_correct: int


class SubtitlerateLine(NamedTuple):
    """Judged subtitle accuracy by programme strand line for one row."""

    subtitlerate_line_name: str
    subtitlerate_line_lines: int
    subtitlerate_line_correct: int
    subtitlerate_line_rate_bp: int
    subtitlerate_line_failed: int
    subtitlerate_line_verdict: str


class SubtitlerateBoard(NamedTuple):
    """All subtitle accuracy by programme strand lines with the binding row named."""

    subtitlerate_lines: tuple[SubtitlerateLine, ...]
    subtitlerate_binding: str
    subtitlerate_overall_bp: int
    subtitlerate_total_failed: int


class SubtitlerateSummary(NamedTuple):
    """Headline subtitle accuracy by programme strand summary for operators."""

    subtitlerate_summary_verdict: str
    subtitlerate_summary_binding: str
    subtitlerate_summary_overall_bp: int


def subtitlerate_board(rows: Sequence[SubtitlerateRow], *,
                   subtitlerate_floor_bp: int = 9700) -> SubtitlerateBoard:
    """Judge subtitle accuracy by programme strand row by row against the floor."""
    refuse_empty(rows, "subtitlerate_no_rows", "no subtitlerate rows declared")
    refuse_range(subtitlerate_floor_bp, 0, 10000, "subtitlerate_floor_range",
                 "subtitlerate floor", " basis points")
    judged: list[SubtitlerateLine] = []
    for row in rows:
        refuse_negative("subtitlerate_count_negative",
                        f"subtitlerate row {row.subtitlerate_row_name!r}",
                        row.subtitlerate_row_lines, row.subtitlerate_row_correct)
        subtitlerate_rate = basis_points_of(row.subtitlerate_row_correct,
                                        row.subtitlerate_row_lines)
        subtitlerate_diff = (row.subtitlerate_row_lines
                         - row.subtitlerate_row_correct)
        subtitlerate_verdict = (
            "subtitlerate_blank" if not row.subtitlerate_row_lines
            else "subtitlerate_erring" if subtitlerate_rate < subtitlerate_floor_bp
            else "subtitlerate_exact")
        judged.append(SubtitlerateLine(row.subtitlerate_row_name,
                                row.subtitlerate_row_lines,
                                row.subtitlerate_row_correct, subtitlerate_rate,
                                subtitlerate_diff, subtitlerate_verdict))
    subtitlerate_binding_line = max(
        judged, key=lambda line: line.subtitlerate_line_failed)
    subtitlerate_overall = basis_points_of(
        sum(row.subtitlerate_row_correct for row in rows),
        sum(row.subtitlerate_row_lines for row in rows))
    return SubtitlerateBoard(tuple(judged),
                       subtitlerate_binding_line.subtitlerate_line_name,
                       subtitlerate_overall,
                       sum(line.subtitlerate_line_failed for line in judged))


def subtitlerate_summary(board: SubtitlerateBoard) -> SubtitlerateSummary:
    """Headline verdict: overall rate against the declared floor."""
    subtitlerate_headline = ("subtitlerate_summary_strong"
                         if board.subtitlerate_overall_bp >= 9700
                         else "subtitlerate_summary_watch")
    return SubtitlerateSummary(subtitlerate_headline, board.subtitlerate_binding,
                        board.subtitlerate_overall_bp)
