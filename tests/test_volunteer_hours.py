"""Volunteer hours concentration board."""

from seasonline.errors import InputError
from seasonline.volunteer_hours import VolunteerHours, hours_board
from tests.factories import refused


def test_hours_concentration_and_caps() -> None:
    board = hours_board((
        VolunteerHours("Alex", 220, 40),
        VolunteerHours("Ben", 180, 32),
        VolunteerHours("Cal", 60, 12),
        VolunteerHours("Dee", 40, 8),
    ))
    assert board.hours_total == 500
    assert board.hours_top_two_share_bp == 8000
    assert board.hours_verdict == "concentrated"
    assert board.hours_over_cap == 1
    by_name = {line.hours_line_name: line for line in board.hours_lines}
    assert by_name["Alex"].hours_line_verdict == "over_cap"
    assert by_name["Ben"].hours_line_verdict == "heavy_load"
    assert by_name["Cal"].hours_line_share_bp == 1200
    assert by_name["Cal"].hours_line_verdict == "sustainable"


def test_hours_shared_load_and_refusals() -> None:
    board = hours_board([VolunteerHours(name, 50, 10)
                         for name in ("A", "B", "C", "D", "E")])
    assert board.hours_verdict == "shared_load"
    assert board.hours_top_two_share_bp == 4000
    with refused("hours_no_volunteers", InputError):
        hours_board([])
    with refused("hours_none_recorded", InputError):
        hours_board([VolunteerHours("Alex", 0, 0)])
