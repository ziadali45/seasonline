"""Drone window usage against clearance.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative, refuse_range
from seasonline.money import basis_points_of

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
    refuse_empty(rows, "droneclock_no_rows", "no droneclock rows declared")
    refuse_range(droneclock_floor_bp, 0, 10000, "droneclock_floor_range",
                 "droneclock floor", " basis points")
    judged: list[DroneclockLine] = []
    for row in rows:
        refuse_negative("droneclock_count_negative",
                        f"droneclock row {row.droneclock_row_name!r}",
                        row.droneclock_row_cleared_minutes, row.droneclock_row_flown_minutes)
        droneclock_rate = basis_points_of(row.droneclock_row_flown_minutes,
                                        row.droneclock_row_cleared_minutes)
        droneclock_diff = (row.droneclock_row_flown_minutes
                         - row.droneclock_row_cleared_minutes)
        droneclock_verdict = (
            "droneclock_grounded" if droneclock_diff < 0
            else "droneclock_overrun" if droneclock_diff > 0
            else "droneclock_cleared")
        judged.append(DroneclockLine(row.droneclock_row_name,
                                row.droneclock_row_cleared_minutes,
                                row.droneclock_row_flown_minutes, droneclock_rate,
                                droneclock_diff, droneclock_verdict))
    droneclock_binding_line = max(
        judged, key=lambda line: line.droneclock_line_variance)
    droneclock_overall = basis_points_of(
        sum(row.droneclock_row_flown_minutes for row in rows),
        sum(row.droneclock_row_cleared_minutes for row in rows))
    return DroneclockBoard(tuple(judged),
                       droneclock_binding_line.droneclock_line_name,
                       droneclock_overall,
                       sum(line.droneclock_line_variance for line in judged))


def droneclock_summary(board: DroneclockBoard) -> DroneclockSummary:
    """Headline verdict: overall rate against the declared floor."""
    droneclock_headline = ("droneclock_summary_strong"
                         if board.droneclock_overall_bp >= 10000
                         else "droneclock_summary_watch")
    return DroneclockSummary(droneclock_headline, board.droneclock_binding,
                        board.droneclock_overall_bp)
