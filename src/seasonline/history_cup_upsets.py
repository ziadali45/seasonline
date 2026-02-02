"""Cup upset rate by round across seasons.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("UpsetrateBoard", "UpsetrateLine", "UpsetrateRow",
           "UpsetrateSummary", "upsetrate_board", "upsetrate_summary")


class UpsetrateRow(NamedTuple):
    """Declared cup upset rate by round across seasons facts for one row."""

    upsetrate_row_name: str
    upsetrate_row_ties: int
    upsetrate_row_upsets: int


class UpsetrateLine(NamedTuple):
    """Judged cup upset rate by round across seasons line for one row."""

    upsetrate_line_name: str
    upsetrate_line_ties: int
    upsetrate_line_upsets: int
    upsetrate_line_rate_bp: int
    upsetrate_line_failed: int
    upsetrate_line_verdict: str


class UpsetrateBoard(NamedTuple):
    """All cup upset rate by round across seasons lines with the binding row named."""

    upsetrate_lines: tuple[UpsetrateLine, ...]
    upsetrate_binding: str
    upsetrate_overall_bp: int
    upsetrate_total_failed: int


class UpsetrateSummary(NamedTuple):
    """Headline cup upset rate by round across seasons summary for operators."""

    upsetrate_summary_verdict: str
    upsetrate_summary_binding: str
    upsetrate_summary_overall_bp: int


def upsetrate_board(rows: Sequence[UpsetrateRow], *,
                   upsetrate_floor_bp: int = 2000) -> UpsetrateBoard:
    """Judge cup upset rate by round across seasons row by row against the floor."""
    upsetrate_judged = judge_board(
        tuple((row.upsetrate_row_name, row.upsetrate_row_ties,
               row.upsetrate_row_upsets) for row in rows),
        floor_bp=upsetrate_floor_bp,
        verdicts=("upsetrate_none", "upsetrate_rare", "upsetrate_volatile"),
        prefix="upsetrate")
    return UpsetrateBoard(
        tuple(UpsetrateLine(*line) for line in upsetrate_judged.judged_lines),
        upsetrate_judged.judged_binding, upsetrate_judged.judged_overall_bp,
        upsetrate_judged.judged_total_diff)


def upsetrate_summary(board: UpsetrateBoard, *,
                   upsetrate_floor_bp: int = 2000) -> UpsetrateSummary:
    """Headline verdict: overall rate against the declared floor."""
    return UpsetrateSummary(
        summary_verdict("upsetrate", board.upsetrate_overall_bp,
                        upsetrate_floor_bp),
        board.upsetrate_binding, board.upsetrate_overall_bp)
