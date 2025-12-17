"""Replay latency against production target.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

__all__ = ("ReplayclockBoard", "ReplayclockLine", "ReplayclockRow",
           "ReplayclockSummary", "replayclock_board", "replayclock_summary")


class ReplayclockRow(NamedTuple):
    """Declared replay latency against production target facts for one row."""

    replayclock_row_name: str
    replayclock_row_target_seconds: int
    replayclock_row_actual_seconds: int


class ReplayclockLine(NamedTuple):
    """Judged replay latency against production target line for one row."""

    replayclock_line_name: str
    replayclock_line_target_seconds: int
    replayclock_line_actual_seconds: int
    replayclock_line_rate_bp: int
    replayclock_line_variance: int
    replayclock_line_verdict: str


class ReplayclockBoard(NamedTuple):
    """All replay latency against production target lines with the binding row named."""

    replayclock_lines: tuple[ReplayclockLine, ...]
    replayclock_binding: str
    replayclock_overall_bp: int
    replayclock_total_variance: int


class ReplayclockSummary(NamedTuple):
    """Headline replay latency against production target summary for operators."""

    replayclock_summary_verdict: str
    replayclock_summary_binding: str
    replayclock_summary_overall_bp: int


def replayclock_board(rows: Sequence[ReplayclockRow], *,
                   replayclock_floor_bp: int = 10000) -> ReplayclockBoard:
    """Judge replay latency against production target row by row against the floor."""
    refuse_empty(rows, "replayclock_no_rows", "no replayclock rows declared")
    refuse_range(replayclock_floor_bp, 0, 10000, "replayclock_floor_range",
                 "replayclock floor", " basis points")
    judged: list[ReplayclockLine] = []
    for row in rows:
        refuse_negative("replayclock_count_negative",
                        f"replayclock row {row.replayclock_row_name!r}",
                        row.replayclock_row_target_seconds, row.replayclock_row_actual_seconds)
        replayclock_rate = basis_points_of(row.replayclock_row_actual_seconds,
                                        row.replayclock_row_target_seconds)
        replayclock_diff = (row.replayclock_row_actual_seconds
                         - row.replayclock_row_target_seconds)
        replayclock_verdict = (
            "replayclock_instant" if replayclock_diff < 0
            else "replayclock_lagging" if replayclock_diff > 0
            else "replayclock_ready")
        judged.append(ReplayclockLine(row.replayclock_row_name,
                                row.replayclock_row_target_seconds,
                                row.replayclock_row_actual_seconds, replayclock_rate,
                                replayclock_diff, replayclock_verdict))
    replayclock_binding_line = max(
        judged, key=lambda line: line.replayclock_line_variance)
    replayclock_overall = basis_points_of(
        sum(row.replayclock_row_actual_seconds for row in rows),
        sum(row.replayclock_row_target_seconds for row in rows))
    return ReplayclockBoard(tuple(judged),
                       replayclock_binding_line.replayclock_line_name,
                       replayclock_overall,
                       sum(line.replayclock_line_variance for line in judged))


def replayclock_summary(board: ReplayclockBoard) -> ReplayclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    replayclock_headline = ("replayclock_summary_strong"
                         if board.replayclock_overall_bp >= 10000
                         else "replayclock_summary_watch")
    return ReplayclockSummary(replayclock_headline, board.replayclock_binding,
                        board.replayclock_overall_bp)
