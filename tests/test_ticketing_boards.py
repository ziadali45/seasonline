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


def test_conc_lines_exact_shares_and_cumulative() -> None:
    from seasonline.ticketing_boards import conc_lines

    conc_board = conc_lines((gate_row(1, gate_attendance=600),
                             gate_row(2, gate_attendance=300),
                             gate_row(3, gate_home="Beta", gate_away="Alpha",
                                      gate_attendance=100),
                             gate_row(4, gate_attendance=None)),
                            ticket_cents=1000)
    assert [row.conc_home for row in conc_board] == ["Alpha", "Beta"]
    assert conc_board[0].conc_share_basis_points == 9000
    assert conc_board[0].conc_gate_cents == 900000
    assert conc_board[0].conc_verdict == "dominant"
    assert conc_board[1].conc_cumulative_basis_points == 10000
    assert conc_board[1].conc_verdict == "material"


def test_conc_lines_refuses_bad_model() -> None:
    from seasonline.ticketing_boards import conc_lines

    assert_refusals((("gate_conc_ticket",
                      lambda: conc_lines((gate_row(),), ticket_cents=-1)),
                     ("gate_conc_dominant",
                      lambda: conc_lines((gate_row(),), dominant_bp=0))), InputError)


def test_conc_shares_sum_to_season_gate() -> None:
    from seasonline.ticketing_boards import conc_lines

    conc_rows = tuple(gate_row(index + 1, gate_home=f"Club{index % 4}",
                               gate_away="Visitors",
                               gate_attendance=100 + index * 53)
                      for index in range(12))
    conc_board = conc_lines(conc_rows, ticket_cents=450)
    assert sum(row.conc_gate_cents for row in conc_board) == (
        sum(row.gate_attendance or 0 for row in conc_rows) * 450)
    conc_cumulative = [row.conc_cumulative_basis_points for row in conc_board]
    assert conc_cumulative == sorted(conc_cumulative)
    assert 9990 <= conc_cumulative[-1] <= 10000
