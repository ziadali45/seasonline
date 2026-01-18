"""Subtitle accuracy by programme strand.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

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
    subtitlerate_judged = judge_board(
        tuple((row.subtitlerate_row_name, row.subtitlerate_row_lines,
               row.subtitlerate_row_correct) for row in rows),
        floor_bp=subtitlerate_floor_bp,
        verdicts=("subtitlerate_blank", "subtitlerate_erring", "subtitlerate_exact"),
        prefix="subtitlerate")
    return SubtitlerateBoard(
        tuple(SubtitlerateLine(*line) for line in subtitlerate_judged.judged_lines),
        subtitlerate_judged.judged_binding, subtitlerate_judged.judged_overall_bp,
        subtitlerate_judged.judged_total_diff)


def subtitlerate_summary(board: SubtitlerateBoard, *,
                   subtitlerate_floor_bp: int = 9700) -> SubtitlerateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SubtitlerateSummary(
        summary_verdict("subtitlerate", board.subtitlerate_overall_bp,
                        subtitlerate_floor_bp),
        board.subtitlerate_binding, board.subtitlerate_overall_bp)
