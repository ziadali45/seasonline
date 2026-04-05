"""Squad flight seat provision against plan board."""

from seasonline.travel_flight_seats import (
    FlightseatRow,
    flightseat_board,
    flightseat_summary,
)
from tests.factories import board_refusals


def test_flightseat_rates_binding_and_summary() -> None:
    board = flightseat_board((
        FlightseatRow("home end", 13, 10),
        FlightseatRow("away end", 15, 17),
        FlightseatRow("main stand", 17, 17),
    ))
    assert [line.flightseat_line_rate_bp
            for line in board.flightseat_lines] == [7692, 11333, 10000]
    assert [line.flightseat_line_verdict
            for line in board.flightseat_lines] == [
        'flightseat_missing',
        'flightseat_short',
        'flightseat_booked']
    assert board.flightseat_binding == "away end"
    assert board.flightseat_overall_bp == 9777
    assert board.flightseat_total_variance == -1
    summary = flightseat_summary(board)
    assert summary.flightseat_summary_verdict == "flightseat_summary_watch"
    assert summary.flightseat_summary_binding == "away end"
    assert summary.flightseat_summary_overall_bp == 9777


def test_flightseat_refusals() -> None:
    board_refusals("flightseat", flightseat_board, FlightseatRow)
