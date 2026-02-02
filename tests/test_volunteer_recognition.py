"""Volunteer recognition milestones board."""

from seasonline.errors import InputError
from seasonline.volunteer_recognition import (
    Milestone,
    VolunteerService,
    recognition_board,
)
from tests.factories import refused

MILESTONES = (Milestone("bronze", 2, 100), Milestone("silver", 5, 400),
              Milestone("gold", 10, 1000))


def test_recognition_crossings_this_season() -> None:
    board = recognition_board((
        VolunteerService("Alex", 5, 420, 60),
        VolunteerService("Ben", 3, 150, 40),
        VolunteerService("Cal", 1, 30, 30),
        VolunteerService("Dee", 10, 990, 50),
    ), MILESTONES)
    by_name = {line.recognition_line_name: line
               for line in board.recognition_lines}
    assert by_name["Alex"].recognition_line_milestone == "silver"
    assert by_name["Alex"].recognition_line_crossed == "silver"
    assert by_name["Ben"].recognition_line_milestone == "bronze"
    assert by_name["Ben"].recognition_line_crossed is None
    assert by_name["Cal"].recognition_line_milestone is None
    assert by_name["Dee"].recognition_line_milestone == "silver"
    assert board.recognition_crossed == 1


def test_recognition_refusals() -> None:
    with refused("recognition_no_volunteers", InputError):
        recognition_board([], MILESTONES)
    with refused("recognition_no_milestones", InputError):
        recognition_board([VolunteerService("Alex", 1, 10, 10)], ())
    with refused("recognition_count_negative", InputError):
        recognition_board([VolunteerService("Alex", -1, 10, 10)], MILESTONES)
