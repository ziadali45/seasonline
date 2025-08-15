"""Volunteer shift coverage board."""

from seasonline.errors import InputError
from seasonline.volunteer_shifts import ShiftRole, shift_board
from tests.factories import assert_refusals


def test_shift_coverage_and_critical_gaps() -> None:
    board = shift_board([
        ShiftRole("safeguarding lead", 1, 0, True),
        ShiftRole("turnstile", 6, 4, False),
        ShiftRole("programme sellers", 4, 6, False),
        ShiftRole("announcer", 1, 1, False),
    ])
    by_role = {line.shift_line_role: line for line in board.shift_lines}
    assert by_role["safeguarding lead"].shift_line_verdict == "critical_gap"
    assert by_role["turnstile"].shift_line_short == 2
    assert by_role["turnstile"].shift_line_coverage_bp == 6666
    assert by_role["programme sellers"].shift_line_verdict == "surplus"
    assert by_role["announcer"].shift_line_verdict == "covered"
    assert board.shift_critical_gaps == 1 and board.shift_total_short == 3


def test_shift_refusals() -> None:
    assert_refusals([
        ("shift_no_roles", lambda: shift_board([])),
        ("shift_count_negative", lambda: shift_board([ShiftRole('turnstile', -1, 0, False)])),
    ], InputError)
