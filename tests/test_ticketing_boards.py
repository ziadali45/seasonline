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


def test_fcst_lines_exact_median_forecast() -> None:
    from seasonline.ticketing_boards import fcst_lines

    fcst_rows = tuple(gate_row(index + 1, gate_attendance=crowd)
                      for index, crowd in enumerate((400, 600, 800, 1000)))
    fcst_rows += (gate_row(5, gate_status="scheduled", gate_attendance=None),
                  gate_row(6, gate_status="confirmed", gate_attendance=None),
                  gate_row(7, gate_division="Cup", gate_attendance=200))
    fcst_board = fcst_lines(fcst_rows, ticket_cents=1000, min_played=3)
    assert fcst_board[0].fcst_division == "Premier"
    assert fcst_board[0].fcst_median_attendance == 600
    assert fcst_board[0].fcst_remaining == 2
    assert fcst_board[0].fcst_gate_cents == 1200000
    assert fcst_board[0].fcst_low_cents == 1200000
    assert fcst_board[0].fcst_high_cents == 2000000
    assert fcst_board[1].fcst_verdict == "thin_evidence"
    assert fcst_board[1].fcst_gate_cents is None


def test_fcst_lines_refuses_bad_evidence_floor() -> None:
    from seasonline.ticketing_boards import fcst_lines

    assert_refusals((("gate_fcst_ticket",
                      lambda: fcst_lines((gate_row(),), ticket_cents=-1)),
                     ("gate_fcst_min_played",
                      lambda: fcst_lines((gate_row(),), min_played=0))), InputError)
