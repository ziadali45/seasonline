"""Matchday waste diversion board."""

from seasonline.errors import InputError
from seasonline.waste_diversion import WasteVenue, waste_board
from tests.factories import assert_refusals


def test_waste_diversion_rate_exact() -> None:
    board = waste_board([
        WasteVenue("Arena", 600, 300, 100, 10000),
        WasteVenue("Old Ground", 200, 100, 700, 4000),
        WasteVenue("Dome", 350, 350, 300, 5000),
    ])
    by_venue = {line.waste_line_venue: line for line in board.waste_lines}
    assert by_venue["Arena"].waste_line_diversion_bp == 9000
    assert by_venue["Arena"].waste_line_landfill_per_attendee_bp == 100
    assert by_venue["Arena"].waste_line_verdict == "diverting"
    assert by_venue["Old Ground"].waste_line_diversion_bp == 3000
    assert by_venue["Old Ground"].waste_line_verdict == "below_target"
    assert by_venue["Dome"].waste_line_diversion_bp == 7000
    assert by_venue["Dome"].waste_line_verdict == "diverting"
    assert board.waste_below_target == 1
    assert board.waste_landfill_kg == 1100
    assert board.waste_lines[0].waste_line_venue == "Old Ground"


def test_waste_no_waste_declared() -> None:
    board = waste_board([WasteVenue("Arena", 0, 0, 0, 10000)])
    assert board.waste_lines[0].waste_line_verdict == "no_waste_declared"
    assert board.waste_below_target == 0


def test_waste_refusals() -> None:
    assert_refusals([
        ("waste_no_venues", lambda: waste_board([])),
        ("waste_count_negative",
         lambda: waste_board([WasteVenue("Arena", -1, 0, 0, 1)])),
    ], InputError)
