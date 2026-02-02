"""Broadcast fibre path redundancy by route.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("FibrecovBoard", "FibrecovLine", "FibrecovRow",
           "FibrecovSummary", "fibrecov_board", "fibrecov_summary")


class FibrecovRow(NamedTuple):
    """Declared broadcast fibre path redundancy by route facts for one row."""

    fibrecov_row_name: str
    fibrecov_row_paths: int
    fibrecov_row_live: int


class FibrecovLine(NamedTuple):
    """Judged broadcast fibre path redundancy by route line for one row."""

    fibrecov_line_name: str
    fibrecov_line_paths: int
    fibrecov_line_live: int
    fibrecov_line_rate_bp: int
    fibrecov_line_failed: int
    fibrecov_line_verdict: str


class FibrecovBoard(NamedTuple):
    """All broadcast fibre path redundancy by route lines with the binding row named."""

    fibrecov_lines: tuple[FibrecovLine, ...]
    fibrecov_binding: str
    fibrecov_overall_bp: int
    fibrecov_total_failed: int


class FibrecovSummary(NamedTuple):
    """Headline broadcast fibre path redundancy by route summary for operators."""

    fibrecov_summary_verdict: str
    fibrecov_summary_binding: str
    fibrecov_summary_overall_bp: int


def fibrecov_board(rows: Sequence[FibrecovRow], *,
                   fibrecov_floor_bp: int = 9000) -> FibrecovBoard:
    """Judge broadcast fibre path redundancy by route row by row against the floor."""
    fibrecov_judged = judge_board(
        tuple((row.fibrecov_row_name, row.fibrecov_row_paths,
               row.fibrecov_row_live) for row in rows),
        floor_bp=fibrecov_floor_bp,
        verdicts=("fibrecov_dark", "fibrecov_single", "fibrecov_redundant"),
        prefix="fibrecov")
    return FibrecovBoard(
        tuple(FibrecovLine(*line) for line in fibrecov_judged.judged_lines),
        fibrecov_judged.judged_binding, fibrecov_judged.judged_overall_bp,
        fibrecov_judged.judged_total_diff)


def fibrecov_summary(board: FibrecovBoard, *,
                   fibrecov_floor_bp: int = 9000) -> FibrecovSummary:
    """Headline verdict: overall rate against the declared floor."""
    return FibrecovSummary(
        summary_verdict("fibrecov", board.fibrecov_overall_bp,
                        fibrecov_floor_bp),
        board.fibrecov_binding, board.fibrecov_overall_bp)
