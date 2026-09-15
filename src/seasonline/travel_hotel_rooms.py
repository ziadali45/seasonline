"""Team hotel room provision against plan.

Judged against the declared plan, with the largest overrun
named and total variance stated exactly.  Declared facts only;
nothing is estimated or silently corrected.
"""

from collections.abc import Sequence
from typing import NamedTuple

from seasonline.judged_board import judge_board, summary_verdict

__all__ = ("HotelroomBoard", "HotelroomLine", "HotelroomRow",
           "HotelroomSummary", "hotelroom_board", "hotelroom_summary")


class HotelroomRow(NamedTuple):
    """Declared team hotel room provision against plan facts for one row."""

    hotelroom_row_name: str
    hotelroom_row_planned_rooms: int
    hotelroom_row_booked_rooms: int


class HotelroomLine(NamedTuple):
    """Judged team hotel room provision against plan line for one row."""

    hotelroom_line_name: str
    hotelroom_line_planned_rooms: int
    hotelroom_line_booked_rooms: int
    hotelroom_line_rate_bp: int
    hotelroom_line_variance: int
    hotelroom_line_verdict: str


class HotelroomBoard(NamedTuple):
    """All team hotel room provision against plan lines with the binding row named."""

    hotelroom_lines: tuple[HotelroomLine, ...]
    hotelroom_binding: str
    hotelroom_overall_bp: int
    hotelroom_total_variance: int


class HotelroomSummary(NamedTuple):
    """Headline team hotel room provision against plan summary for operators."""

    hotelroom_summary_verdict: str
    hotelroom_summary_binding: str
    hotelroom_summary_overall_bp: int


def hotelroom_board(rows: Sequence[HotelroomRow], *,
                   hotelroom_floor_bp: int = 10000) -> HotelroomBoard:
    """Judge team hotel room provision against plan row by row against the floor."""
    hotelroom_judged = judge_board(
        tuple((row.hotelroom_row_name, row.hotelroom_row_planned_rooms,
               row.hotelroom_row_booked_rooms) for row in rows),
        floor_bp=hotelroom_floor_bp,
        verdicts=("hotelroom_missing", "hotelroom_short", "hotelroom_booked"),
        prefix="hotelroom", against_plan=True)
    return HotelroomBoard(
        tuple(HotelroomLine(*line) for line in hotelroom_judged.judged_lines),
        hotelroom_judged.judged_binding, hotelroom_judged.judged_overall_bp,
        hotelroom_judged.judged_total_diff)


def hotelroom_summary(board: HotelroomBoard, *,
                   hotelroom_floor_bp: int = 10000) -> HotelroomSummary:
    """Headline verdict: overall rate against the declared floor."""
    return HotelroomSummary(
        summary_verdict("hotelroom", board.hotelroom_overall_bp,
                        hotelroom_floor_bp),
        board.hotelroom_binding, board.hotelroom_overall_bp)
