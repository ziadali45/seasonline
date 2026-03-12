"""Squad flight seat provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("FlightseatBoard", "FlightseatLine", "FlightseatRow",
           "FlightseatSummary", "flightseat_board", "flightseat_summary")


class FlightseatRow(NamedTuple):
    """Declared squad flight seat provision against plan facts for one row."""

    flightseat_row_name: str
    flightseat_row_planned_seats: int
    flightseat_row_booked_seats: int


class FlightseatLine(NamedTuple):
    """Judged squad flight seat provision against plan line for one row."""

    flightseat_line_name: str
    flightseat_line_planned_seats: int
    flightseat_line_booked_seats: int
    flightseat_line_rate_bp: int
    flightseat_line_variance: int
    flightseat_line_verdict: str


class FlightseatBoard(NamedTuple):
    """All squad flight seat provision against plan lines with the binding row named."""

    flightseat_lines: tuple[FlightseatLine, ...]
    flightseat_binding: str
    flightseat_overall_bp: int
    flightseat_total_variance: int


class FlightseatSummary(NamedTuple):
    """Headline squad flight seat provision against plan summary for operators."""

    flightseat_summary_verdict: str
    flightseat_summary_binding: str
    flightseat_summary_overall_bp: int


def flightseat_board(rows: Sequence[FlightseatRow], *,
                   flightseat_floor_bp: int = 10000) -> FlightseatBoard:
    """Judge squad flight seat provision against plan row by row against the floor."""
    flightseat_judged = judge_board(
        tuple((row.flightseat_row_name, row.flightseat_row_planned_seats,
               row.flightseat_row_booked_seats) for row in rows),
        floor_bp=flightseat_floor_bp,
        verdicts=("flightseat_missing", "flightseat_short", "flightseat_booked"),
        prefix="flightseat", against_plan=True)
    return FlightseatBoard(
        tuple(FlightseatLine(*line) for line in flightseat_judged.judged_lines),
        flightseat_judged.judged_binding, flightseat_judged.judged_overall_bp,
        flightseat_judged.judged_total_diff)


def flightseat_summary(board: FlightseatBoard, *,
                   flightseat_floor_bp: int = 10000) -> FlightseatSummary:
    """Headline verdict: overall rate against the declared floor."""
    return FlightseatSummary(
        summary_verdict("flightseat", board.flightseat_overall_bp,
                        flightseat_floor_bp),
        board.flightseat_binding, board.flightseat_overall_bp)
