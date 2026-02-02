"""Replay latency against production target.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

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
    replayclock_judged = judge_board(
        tuple((row.replayclock_row_name, row.replayclock_row_target_seconds,
               row.replayclock_row_actual_seconds) for row in rows),
        floor_bp=replayclock_floor_bp,
        verdicts=("replayclock_instant", "replayclock_lagging", "replayclock_ready"),
        prefix="replayclock", against_plan=True)
    return ReplayclockBoard(
        tuple(ReplayclockLine(*line) for line in replayclock_judged.judged_lines),
        replayclock_judged.judged_binding, replayclock_judged.judged_overall_bp,
        replayclock_judged.judged_total_diff)


def replayclock_summary(board: ReplayclockBoard, *,
                   replayclock_floor_bp: int = 10000) -> ReplayclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return ReplayclockSummary(
        summary_verdict("replayclock", board.replayclock_overall_bp,
                        replayclock_floor_bp),
        board.replayclock_binding, board.replayclock_overall_bp)
