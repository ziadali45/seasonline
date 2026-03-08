"""Sleep monitoring returns against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("SleepcheckBoard", "SleepcheckLine", "SleepcheckRow",
           "SleepcheckSummary", "sleepcheck_board", "sleepcheck_summary")


class SleepcheckRow(NamedTuple):
    """Declared sleep monitoring returns against plan facts for one row."""

    sleepcheck_row_name: str
    sleepcheck_row_planned_returns: int
    sleepcheck_row_received_returns: int


class SleepcheckLine(NamedTuple):
    """Judged sleep monitoring returns against plan line for one row."""

    sleepcheck_line_name: str
    sleepcheck_line_planned_returns: int
    sleepcheck_line_received_returns: int
    sleepcheck_line_rate_bp: int
    sleepcheck_line_variance: int
    sleepcheck_line_verdict: str


class SleepcheckBoard(NamedTuple):
    """All sleep monitoring returns against plan lines with the binding row named."""

    sleepcheck_lines: tuple[SleepcheckLine, ...]
    sleepcheck_binding: str
    sleepcheck_overall_bp: int
    sleepcheck_total_variance: int


class SleepcheckSummary(NamedTuple):
    """Headline sleep monitoring returns against plan summary for operators."""

    sleepcheck_summary_verdict: str
    sleepcheck_summary_binding: str
    sleepcheck_summary_overall_bp: int


def sleepcheck_board(rows: Sequence[SleepcheckRow], *,
                   sleepcheck_floor_bp: int = 10000) -> SleepcheckBoard:
    """Judge sleep monitoring returns against plan row by row against the floor."""
    sleepcheck_judged = judge_board(
        tuple((row.sleepcheck_row_name, row.sleepcheck_row_planned_returns,
               row.sleepcheck_row_received_returns) for row in rows),
        floor_bp=sleepcheck_floor_bp,
        verdicts=("sleepcheck_missing", "sleepcheck_partial", "sleepcheck_received"),
        prefix="sleepcheck", against_plan=True)
    return SleepcheckBoard(
        tuple(SleepcheckLine(*line) for line in sleepcheck_judged.judged_lines),
        sleepcheck_judged.judged_binding, sleepcheck_judged.judged_overall_bp,
        sleepcheck_judged.judged_total_diff)


def sleepcheck_summary(board: SleepcheckBoard, *,
                   sleepcheck_floor_bp: int = 10000) -> SleepcheckSummary:
    """Headline verdict: overall rate against the declared floor."""
    return SleepcheckSummary(
        summary_verdict("sleepcheck", board.sleepcheck_overall_bp,
                        sleepcheck_floor_bp),
        board.sleepcheck_binding, board.sleepcheck_overall_bp)
