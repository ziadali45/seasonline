"""Youth travel burden board."""

from seasonline.errors import InputError
from seasonline.youth_travel_burden import TravelTeam, travel_board
from tests.factories import refused

CAPS = {"U12": (40, 300), "U16": (80, 700)}


def test_travel_caps_longest_and_total() -> None:
    board = travel_board([
        TravelTeam("Alpha U12", "U12", (10, 20, 30)),
        TravelTeam("Beta U12", "U12", (10, 55)),
        TravelTeam("Gamma U16", "U16", (70,) * 11),
    ], caps_km=CAPS)
    by_team = {line.travel_line_team: line for line in board.travel_lines}
    assert by_team["Alpha U12"].travel_line_total_km == 60
    assert by_team["Alpha U12"].travel_line_verdict == "within_caps"
    assert by_team["Beta U12"].travel_line_longest_km == 55
    assert by_team["Beta U12"].travel_line_verdict == "longest_trip_over_cap"
    assert by_team["Gamma U16"].travel_line_total_km == 770
    assert by_team["Gamma U16"].travel_line_verdict == "season_total_over_cap"
    assert board.travel_over_cap == 2


def test_travel_refusals() -> None:
    with refused("travel_no_teams", InputError):
        travel_board([], caps_km=CAPS)
    with refused("travel_unknown_band", InputError):
        travel_board([TravelTeam("X", "U14", (10,))], caps_km=CAPS)
    with refused("travel_trip_negative", InputError):
        travel_board([TravelTeam("X", "U12", (-5,))], caps_km=CAPS)
