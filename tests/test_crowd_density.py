"""Crowd density board."""

from seasonline.crowd_density import CrowddensityStand, crowddensity_board
from tests.factories import refusal_batch


def test_density_verdicts_and_binding() -> None:
    board = crowddensity_board((
        CrowddensityStand("North terrace", 4000, 2500),
        CrowddensityStand("South terrace", 3000, 1200),
        CrowddensityStand("East seats", 2000, 2000),
    ))
    by_stand = {line.crowddensity_line_stand: line for line in board.crowddensity_lines}
    assert by_stand["North terrace"].crowddensity_line_per_m2_bp == 16000
    assert by_stand["North terrace"].crowddensity_line_verdict == "within_cap"
    assert by_stand["South terrace"].crowddensity_line_per_m2_bp == 25000
    assert by_stand["South terrace"].crowddensity_line_excess_people == 600
    assert by_stand["South terrace"].crowddensity_line_verdict == "over_cap"
    assert board.crowddensity_binding_stand == "South terrace"
    assert board.crowddensity_over_cap == 1


def test_density_refusals() -> None:
    with refusal_batch("crowddensity_refusals") as case:
        case("crowddensity_no_stands", lambda: crowddensity_board([]))
        case("crowddensity_area_not_positive",
             lambda: crowddensity_board([CrowddensityStand('North', 100, 0)]))
        case("crowddensity_cap_not_positive",
         lambda: crowddensity_board([CrowddensityStand('North', 100, 100)], cap_per_m2_bp=0))
