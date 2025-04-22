"""Season gate boards over stored attendance."""

from seasonline.errors import InputError
from seasonline.ticketing_boards import turn_lines
from tests.factories import assert_refusals
from tests.test_ticketing import gate_row


def test_turn_lines_exact_variance() -> None:
    turn_board = turn_lines((gate_row(1), gate_row(2, gate_attendance=400),
                             gate_row(3, gate_attendance=950),
                             gate_row(4, gate_attendance=None)),
                            expected_fill_bp=7500, tolerance_bp=1000)
    assert [row.turn_fixture_id for row in turn_board] == [2, 1, 3, 4]
    assert turn_board[0].turn_expected == 750 and turn_board[0].turn_variance == -350
    assert turn_board[0].turn_variance_basis_points == 4666
    assert [row.turn_verdict for row in turn_board] == [
        "shortfall", "as_expected", "surge", "unmeasured"]


def test_turn_lines_refuses_bad_fill() -> None:
    assert_refusals((("gate_expected_fill",
                      lambda: turn_lines((gate_row(),), expected_fill_bp=10001)),
                     ("gate_turn_tolerance",
                      lambda: turn_lines((gate_row(),), tolerance_bp=-1))), InputError)
