"""Renewable generation board."""

from seasonline.errors import InputError
from seasonline.renewable_generation import GenerationVenue, generation_board
from tests.factories import assert_refusals


def test_generation_self_sufficiency_judged() -> None:
    board = generation_board([
        GenerationVenue("Arena", 500, 600000, 450000, 1200000, 8760),
        GenerationVenue("Old Ground", 200, 300000, 100000, 800000, 8760),
        GenerationVenue("Dome", 100, 90000, 85000, 500000, 8760),
    ])
    by_venue = {line.generation_line_venue: line
                for line in board.generation_lines}
    arena = by_venue["Arena"]
    assert arena.generation_line_self_sufficiency_bp == 3750
    assert arena.generation_line_exported_kwh == 150000
    assert arena.generation_line_capacity_factor_bp == 1369
    assert arena.generation_line_verdict == "self_sufficient"
    old = by_venue["Old Ground"]
    assert old.generation_line_exported_kwh == 200000
    assert old.generation_line_verdict == "exporting_surplus"
    dome = by_venue["Dome"]
    assert dome.generation_line_self_sufficiency_bp == 1700
    assert dome.generation_line_verdict == "low_self_consumption"
    assert board.generation_exported_kwh == 355000
    assert board.generation_self_sufficient == 1
    assert board.generation_lines[0].generation_line_venue == "Arena"


def test_generation_threshold_declared() -> None:
    board = generation_board(
        [GenerationVenue("Dome", 100, 90000, 85000, 500000, 8760)],
        min_self_sufficiency_bp=1500)
    assert board.generation_lines[0].generation_line_verdict == (
        "self_sufficient")


def test_generation_refusals() -> None:
    assert_refusals([
        ("generation_no_venues", lambda: generation_board([])),
        ("generation_count_negative",
         lambda: generation_board(
             [GenerationVenue("Arena", -1, 0, 0, 0, 8760)])),
    ], InputError)
