"""Team travel emissions board."""

from seasonline.errors import InputError
from seasonline.travel_emissions import TravelLeg, travel_board
from tests.factories import assert_refusals


def test_travel_emissions_by_mode() -> None:
    board = travel_board([
        TravelLeg("Alpha", "coach", 200, 30),
        TravelLeg("Beta", "flight", 300, 30),
        TravelLeg("Gamma", "rail", 500, 30),
        TravelLeg("Delta", "flight", 1200, 30),
    ])
    by_team = {line.travel_line_team: line for line in board.travel_lines}
    assert by_team["Alpha"].travel_line_kg == 180
    assert by_team["Beta"].travel_line_kg == 2250
    assert by_team["Beta"].travel_line_verdict == "short_flight"
    assert by_team["Gamma"].travel_line_kg == 600
    assert by_team["Delta"].travel_line_kg == 9000
    assert by_team["Delta"].travel_line_verdict == "declared"
    assert board.travel_short_flights == 1
    assert board.travel_total_kg == 12030
    assert board.travel_lines[0].travel_line_team == "Delta"


def test_travel_car_factor() -> None:
    board = travel_board([TravelLeg("Alpha", "car", 100, 5)])
    assert board.travel_lines[0].travel_line_kg == 60


def test_travel_refusals() -> None:
    assert_refusals([
        ("travel_no_legs", lambda: travel_board([])),
        ("travel_mode_unknown",
         lambda: travel_board([TravelLeg("Alpha", "ferry", 100, 30)])),
        ("travel_count_negative",
         lambda: travel_board([TravelLeg("Alpha", "coach", -1, 30)])),
    ], InputError)
