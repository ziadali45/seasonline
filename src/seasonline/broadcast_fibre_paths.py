"""Broadcast fibre path redundancy by route.

Judged as exact basis points, with the largest failure count
named and the overall rate stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "fibrecov_no_rows", "no fibrecov rows declared")
    refuse_range(fibrecov_floor_bp, 0, 10000, "fibrecov_floor_range",
                 "fibrecov floor", " basis points")
    judged: list[FibrecovLine] = []
    for row in rows:
        refuse_negative("fibrecov_count_negative",
                        f"fibrecov row {row.fibrecov_row_name!r}",
                        row.fibrecov_row_paths, row.fibrecov_row_live)
        fibrecov_rate = basis_points_of(row.fibrecov_row_live,
                                        row.fibrecov_row_paths)
        fibrecov_diff = (row.fibrecov_row_paths
                         - row.fibrecov_row_live)
        fibrecov_verdict = (
            "fibrecov_dark" if not row.fibrecov_row_paths
            else "fibrecov_single" if fibrecov_rate < fibrecov_floor_bp
            else "fibrecov_redundant")
        judged.append(FibrecovLine(row.fibrecov_row_name,
                                row.fibrecov_row_paths,
                                row.fibrecov_row_live, fibrecov_rate,
                                fibrecov_diff, fibrecov_verdict))
    fibrecov_binding_line = max(
        judged, key=lambda line: line.fibrecov_line_failed)
    fibrecov_overall = basis_points_of(
        sum(row.fibrecov_row_live for row in rows),
        sum(row.fibrecov_row_paths for row in rows))
    return FibrecovBoard(tuple(judged),
                       fibrecov_binding_line.fibrecov_line_name,
                       fibrecov_overall,
                       sum(line.fibrecov_line_failed for line in judged))


def fibrecov_summary(board: FibrecovBoard) -> FibrecovSummary:
    """Headline verdict: overall rate against the declared floor."""
    fibrecov_headline = ("fibrecov_summary_strong"
                         if board.fibrecov_overall_bp >= 9000
                         else "fibrecov_summary_watch")
    return FibrecovSummary(fibrecov_headline, board.fibrecov_binding,
                        board.fibrecov_overall_bp)
