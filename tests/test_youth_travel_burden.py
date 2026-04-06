"""Youth travel burden board."""

from seasonline.errors import InputError
from seasonline.youth_travel_burden import YouthtravelTeam, youthtravel_board
from tests.factories import refused

CAPS = {"U12": (40, 300), "U16": (80, 700)}


def test_travel_caps_longest_and_total() -> None:
    board = youthtravel_board((
        YouthtravelTeam("Alpha U12", "U12", (10, 20, 30)),
        YouthtravelTeam("Beta U12", "U12", (10, 55)),
        YouthtravelTeam("Gamma U16", "U16", (70,) * 11),
    ), caps_km=CAPS)
    by_team = {line.youthtravel_line_team: line for line in board.youthtravel_lines}
    assert by_team["Alpha U12"].youthtravel_line_total_km == 60
    assert by_team["Alpha U12"].youthtravel_line_verdict == "within_caps"
    assert by_team["Beta U12"].youthtravel_line_longest_km == 55
    assert by_team["Beta U12"].youthtravel_line_verdict == "longest_trip_over_cap"
    assert by_team["Gamma U16"].youthtravel_line_total_km == 770
    assert by_team["Gamma U16"].youthtravel_line_verdict == "season_total_over_cap"
    assert board.youthtravel_over_cap == 2


def test_travel_refusals() -> None:
    with refused("youthtravel_no_teams", InputError):
        youthtravel_board([], caps_km=CAPS)
    with refused("youthtravel_unknown_band", InputError):
        youthtravel_board([YouthtravelTeam("X", "U14", (10,))], caps_km=CAPS)
    with refused("youthtravel_trip_negative", InputError):
        youthtravel_board([YouthtravelTeam("X", "U12", (-5,))], caps_km=CAPS)
