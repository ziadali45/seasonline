"""Dual-career education hours board."""

from seasonline.education_hours import ScholarHours, education_hours_board
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_education_hours_attendance() -> None:
    board = education_hours_board([
        ScholarHours("Alex", 100, 92, 5),
        ScholarHours("Ben", 100, 70, 5),
        ScholarHours("Cal", 80, 80, 0),
    ])
    by_name = {line.education_line_name: line for line in board.education_lines}
    assert by_name["Alex"].education_line_attendance_bp == 9700
    assert by_name["Alex"].education_line_verdict == "compliant"
    assert by_name["Ben"].education_line_attendance_bp == 7500
    assert by_name["Ben"].education_line_shortfall_hours == 25
    assert by_name["Ben"].education_line_verdict == "below_requirement"
    assert board.education_below == 1
    assert board.education_lines[0].education_line_name == "Ben"


def test_education_hours_refusals() -> None:
    assert_refusals([
        ("education_hours_no_scholars",
         lambda: education_hours_board([])),
        ("education_hours_negative",
         lambda: education_hours_board([ScholarHours("Alex", -1, 0, 0)])),
    ], InputError)
