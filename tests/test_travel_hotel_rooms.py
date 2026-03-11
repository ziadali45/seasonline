"""Team hotel room provision against plan board."""

from seasonline.travel_hotel_rooms import (
    HotelroomRow,
    hotelroom_board,
    hotelroom_summary,
)
from tests.factories import refusal_batch


def test_hotelroom_rates_binding_and_summary() -> None:
    board = hotelroom_board((
        HotelroomRow("north stand", 24, 21),
        HotelroomRow("east stand", 10, 12),
        HotelroomRow("south stand", 14, 14),
    ))
    assert [line.hotelroom_line_rate_bp
            for line in board.hotelroom_lines] == [8750, 12000, 10000]
    assert [line.hotelroom_line_verdict
            for line in board.hotelroom_lines] == [
        'hotelroom_missing',
        'hotelroom_short',
        'hotelroom_booked']
    assert board.hotelroom_binding == "east stand"
    assert board.hotelroom_overall_bp == 9791
    assert board.hotelroom_total_variance == -1
    summary = hotelroom_summary(board)
    assert summary.hotelroom_summary_verdict == "hotelroom_summary_watch"
    assert summary.hotelroom_summary_binding == "east stand"
    assert summary.hotelroom_summary_overall_bp == 9791


def test_hotelroom_refusals() -> None:
    with refusal_batch("hotelroom_refusals") as case:
        case("hotelroom_no_rows", lambda: hotelroom_board(()))
        case("hotelroom_count_negative",
             lambda: hotelroom_board((HotelroomRow("probe", -1, 0),)))
        case("hotelroom_floor_range",
             lambda: hotelroom_board((HotelroomRow("probe", 10, 5),),
                                    hotelroom_floor_bp=10001))
