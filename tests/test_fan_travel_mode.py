"""Fan travel mode board."""

from seasonline.errors import InputError
from seasonline.fan_travel_mode import FanTravelMode, fan_travel_board
from tests.factories import assert_refusals


def test_fan_mode_share_and_footprint() -> None:
    board = fan_travel_board([
        FanTravelMode("car", 5000, 20),
        FanTravelMode("rail", 3000, 30),
        FanTravelMode("bus", 1000, 15),
        FanTravelMode("walk", 1000, 2),
    ])
    by_mode = {line.fan_line_mode: line for line in board.fan_lines}
    assert by_mode["car"].fan_line_share_bp == 5000
    assert by_mode["car"].fan_line_kg == 12000
    assert by_mode["car"].fan_line_verdict == "car_dominant"
    assert by_mode["rail"].fan_line_kg == 3600
    assert by_mode["bus"].fan_line_kg == 900
    assert by_mode["walk"].fan_line_kg == 0
    assert board.fan_car_share_bp == 5000
    assert board.fan_total_kg == 16500
    assert board.fan_verdict == "car_share_over_cap"


def test_fan_mode_balanced() -> None:
    board = fan_travel_board([
        FanTravelMode("car", 2000, 20),
        FanTravelMode("rail", 8000, 30),
    ])
    assert board.fan_car_share_bp == 2000
    assert board.fan_verdict == "mode_share_balanced"


def test_fan_travel_refusals() -> None:
    assert_refusals([
        ("fan_travel_no_modes", lambda: fan_travel_board([])),
        ("fan_travel_mode_unknown",
         lambda: fan_travel_board([FanTravelMode("scooter", 10, 5)])),
        ("fan_travel_count_negative",
         lambda: fan_travel_board([FanTravelMode("car", -1, 5)])),
    ], InputError)
