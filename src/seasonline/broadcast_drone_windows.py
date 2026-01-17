"""Drone window usage against clearance.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("DroneclockBoard", "DroneclockLine", "DroneclockRow",
           "DroneclockSummary", "droneclock_board", "droneclock_summary")


class DroneclockRow(NamedTuple):
    """Declared drone window usage against clearance facts for one row."""

    droneclock_row_name: str
    droneclock_row_cleared_minutes: int
    droneclock_row_flown_minutes: int


class DroneclockLine(NamedTuple):
    """Judged drone window usage against clearance line for one row."""

    droneclock_line_name: str
    droneclock_line_cleared_minutes: int
    droneclock_line_flown_minutes: int
    droneclock_line_rate_bp: int
    droneclock_line_variance: int
    droneclock_line_verdict: str


class DroneclockBoard(NamedTuple):
    """All drone window usage against clearance lines with the binding row named."""

    droneclock_lines: tuple[DroneclockLine, ...]
    droneclock_binding: str
    droneclock_overall_bp: int
    droneclock_total_variance: int


class DroneclockSummary(NamedTuple):
    """Headline drone window usage against clearance summary for operators."""

    droneclock_summary_verdict: str
    droneclock_summary_binding: str
    droneclock_summary_overall_bp: int


def droneclock_board(rows: Sequence[DroneclockRow], *,
                   droneclock_floor_bp: int = 10000) -> DroneclockBoard:
    """Judge drone window usage against clearance row by row against the floor."""
    droneclock_judged = judge_board(
        tuple((row.droneclock_row_name, row.droneclock_row_cleared_minutes,
               row.droneclock_row_flown_minutes) for row in rows),
        floor_bp=droneclock_floor_bp,
        verdicts=("droneclock_grounded", "droneclock_overrun", "droneclock_cleared"),
        prefix="droneclock", against_plan=True)
    return DroneclockBoard(
        tuple(DroneclockLine(*line) for line in droneclock_judged.judged_lines),
        droneclock_judged.judged_binding, droneclock_judged.judged_overall_bp,
        droneclock_judged.judged_total_diff)


def droneclock_summary(board: DroneclockBoard, *,
                   droneclock_floor_bp: int = 10000) -> DroneclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    return DroneclockSummary(
        summary_verdict("droneclock", board.droneclock_overall_bp,
                        droneclock_floor_bp),
        board.droneclock_binding, board.droneclock_overall_bp)
