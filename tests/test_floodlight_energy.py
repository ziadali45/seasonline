"""Floodlight energy board."""

from seasonline.errors import InputError
from seasonline.floodlight_energy import FloodlightVenue, floodlight_board
from tests.factories import assert_refusals


def test_floodlight_cost_and_payback_exact() -> None:
    board = floodlight_board([
        FloodlightVenue("Arena", 200, 300, 120, 4000000),
        FloodlightVenue("Old Ground", 150, 200, 140, 3000000),
        FloodlightVenue("Dome", 80, 400, 80, 1000000),
    ], tariff_cents_per_kwh=30)
    by_venue = {line.floodlight_line_venue: line
                for line in board.floodlight_lines}
    arena = by_venue["Arena"]
    assert arena.floodlight_line_season_kwh == 60000
    assert arena.floodlight_line_season_cost_cents == 1800000
    assert arena.floodlight_line_saving_cents == 720000
    assert arena.floodlight_line_payback_seasons_bp == 55555
    assert arena.floodlight_line_verdict == "retrofit_slow"
    old = by_venue["Old Ground"]
    assert old.floodlight_line_saving_cents == 60000
    assert old.floodlight_line_verdict == "retrofit_slow"
    assert by_venue["Dome"].floodlight_line_verdict == "no_saving"
    assert board.floodlight_total_cost_cents == 3660000
    assert board.floodlight_worth_retrofit == 0


def test_floodlight_retrofit_pays() -> None:
    board = floodlight_board(
        [FloodlightVenue("Arena", 200, 300, 100, 2000000)],
        tariff_cents_per_kwh=30)
    line = board.floodlight_lines[0]
    assert line.floodlight_line_saving_cents == 900000
    assert line.floodlight_line_payback_seasons_bp == 22222
    assert line.floodlight_line_verdict == "retrofit_pays"
    assert board.floodlight_worth_retrofit == 1


def test_floodlight_refusals() -> None:
    assert_refusals([
        ("floodlight_no_venues",
         lambda: floodlight_board([], tariff_cents_per_kwh=30)),
        ("floodlight_count_negative",
         lambda: floodlight_board(
             [FloodlightVenue("Arena", -1, 1, 1, 1)],
             tariff_cents_per_kwh=30)),
    ], InputError)
