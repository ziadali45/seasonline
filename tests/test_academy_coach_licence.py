"""Academy coach licence board."""

from seasonline.academy_coach_licence import CoachLicence, licence_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_licence_shortfalls_named() -> None:
    board = licence_board([
        CoachLicence("foundation", "Alex", 2, 2),
        CoachLicence("youth development", "Ben", 2, 3),
        CoachLicence("professional development", "Cal", 4, 4),
    ])
    by_stage = {line.licence_line_stage: line for line in board.licence_lines}
    assert by_stage["foundation"].licence_line_verdict == "licensed"
    assert by_stage["youth development"].licence_line_levels_short == 1
    assert by_stage["youth development"].licence_line_verdict == "under_licensed"
    assert board.licence_under == 1


def test_licence_refusals() -> None:
    assert_refusals([
        ("licence_no_coaches", lambda: licence_board([])),
        ("licence_level_negative",
         lambda: licence_board([CoachLicence("foundation", "Alex", -1, 2)])),
    ], InputError)
