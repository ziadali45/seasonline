"""Venue energy intensity board."""

from seasonline.errors import InputError
from seasonline.venue_energy import EnergyVenue, energy_board
from tests.factories import assert_refusals


def test_energy_intensity_and_renewable_share() -> None:
    board = energy_board([
        EnergyVenue("Arena", 12000, 9000, 10000),
        EnergyVenue("Old Ground", 9000, 1000, 4000),
        EnergyVenue("Training Dome", 3000, 600, 5000),
    ])
    by_venue = {line.energy_line_venue: line for line in board.energy_lines}
    assert by_venue["Arena"].energy_line_kwh_per_attendee_bp == 12000
    assert by_venue["Arena"].energy_line_renewable_bp == 7500
    assert by_venue["Arena"].energy_line_verdict == "inefficient"
    assert by_venue["Training Dome"].energy_line_kwh_per_attendee_bp == 6000
    assert board.energy_total_kwh == 24000


def test_energy_thresholds_declared() -> None:
    board = energy_board(
        [EnergyVenue("Arena", 1500, 1200, 10000),
         EnergyVenue("Dome", 1500, 300, 10000),
         EnergyVenue("Empty", 500, 500, 0)],
        max_kwh_per_attendee_bp=20000)
    by_venue = {line.energy_line_venue: line for line in board.energy_lines}
    assert by_venue["Arena"].energy_line_kwh_per_attendee_bp == 1500
    assert by_venue["Arena"].energy_line_verdict == "efficient_renewable"
    assert by_venue["Dome"].energy_line_verdict == "fossil_heavy"
    assert by_venue["Empty"].energy_line_verdict == "no_attendance"
    assert board.energy_inefficient == 0


def test_energy_refusals() -> None:
    assert_refusals([
        ("energy_no_venues", lambda: energy_board([])),
        ("energy_count_negative",
         lambda: energy_board([EnergyVenue("Arena", -1, 0, 1)])),
    ], InputError)
