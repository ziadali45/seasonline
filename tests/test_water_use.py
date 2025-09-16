"""Venue water use board."""

from seasonline.errors import InputError
from seasonline.water_use import WaterVenue, water_board
from tests.factories import assert_refusals


def test_water_intensity_and_recycling() -> None:
    board = water_board([
        WaterVenue("Arena", 120000, 36000, 10000, 2, 40000),
        WaterVenue("Old Ground", 90000, 4500, 4000, 1, 30000),
        WaterVenue("Dome", 30000, 9000, 5000, 0, 0),
    ])
    by_venue = {line.water_line_venue: line for line in board.water_lines}
    assert by_venue["Arena"].water_line_litres_per_attendee_bp == 120000
    assert by_venue["Arena"].water_line_recycled_bp == 3000
    assert by_venue["Arena"].water_line_irrigation_per_pitch == 20000
    assert by_venue["Arena"].water_line_verdict == "sustainable"
    assert by_venue["Old Ground"].water_line_litres_per_attendee_bp == 225000
    assert by_venue["Old Ground"].water_line_verdict == "high_use"
    assert by_venue["Dome"].water_line_verdict == "sustainable"
    assert board.water_high_use == 1
    assert board.water_total_litres == 240000


def test_water_low_recycling_named() -> None:
    board = water_board([WaterVenue("Arena", 50000, 5000, 10000, 1, 10000)])
    assert board.water_lines[0].water_line_recycled_bp == 1000
    assert board.water_lines[0].water_line_verdict == "low_recycling"


def test_water_refusals() -> None:
    assert_refusals([
        ("water_no_venues", lambda: water_board([])),
        ("water_count_negative",
         lambda: water_board([WaterVenue("Arena", -1, 0, 1, 1, 0)])),
    ], InputError)
