"""Single-use plastics board."""

from seasonline.errors import InputError
from seasonline.single_use_plastics import PlasticsItem, plastics_board
from tests.factories import assert_refusals


def test_plastics_phase_out_by_volume() -> None:
    board = plastics_board([
        PlasticsItem("cups", 8000, True),
        PlasticsItem("cutlery", 5000, False),
        PlasticsItem("straws", 2000, False),
        PlasticsItem("bottles", 6000, True),
    ], matchdays=25)
    by_item = {line.plastic_line_item: line for line in board.plastic_lines}
    assert by_item["cups"].plastic_line_season_units == 200000
    assert by_item["cups"].plastic_line_verdict == "alternative_in_place"
    assert by_item["cutlery"].plastic_line_season_units == 125000
    assert by_item["cutlery"].plastic_line_verdict == "no_alternative"
    assert board.plastic_unaddressed_units == 175000
    assert board.plastic_items_open == 2
    assert board.plastic_lines[0].plastic_line_item == "cups"


def test_plastics_all_addressed() -> None:
    board = plastics_board([PlasticsItem("cups", 100, True)], matchdays=10)
    assert board.plastic_unaddressed_units == 0
    assert board.plastic_items_open == 0


def test_plastics_refusals() -> None:
    assert_refusals([
        ("plastic_no_items", lambda: plastics_board([], matchdays=1)),
        ("plastic_count_negative",
         lambda: plastics_board([PlasticsItem("cups", -1, True)],
                                matchdays=1)),
    ], InputError)
