"""Crowd density board."""

from seasonline.crowd_density import DensityStand, density_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_density_verdicts_and_binding() -> None:
    board = density_board([
        DensityStand("North terrace", 4000, 2500),
        DensityStand("South terrace", 3000, 1200),
        DensityStand("East seats", 2000, 2000),
    ])
    by_stand = {line.density_line_stand: line for line in board.density_lines}
    assert by_stand["North terrace"].density_line_per_m2_bp == 16000
    assert by_stand["North terrace"].density_line_verdict == "within_cap"
    assert by_stand["South terrace"].density_line_per_m2_bp == 25000
    assert by_stand["South terrace"].density_line_excess_people == 600
    assert by_stand["South terrace"].density_line_verdict == "over_cap"
    assert board.density_binding_stand == "South terrace"
    assert board.density_over_cap == 1


def test_density_refusals() -> None:
    assert_refusals([
        ("density_no_stands", lambda: density_board([])),
        ("density_area_not_positive", lambda: density_board([DensityStand('North', 100, 0)])),
        ("density_cap_not_positive",
         lambda: density_board([DensityStand('North', 100, 100)], cap_per_m2_bp=0)),
    ], InputError)
