"""Season gate boards over stored attendance."""

from seasonline.errors import InputError
from seasonline.ticketing_boards import turn_lines
from tests.factories import assert_refusals
from tests.test_ticketing import gate_row


def test_turn_lines_exact_variance() -> None:
    turn_board = turn_lines((gate_row(1), gate_row(2, gate_attendance=400),
                             gate_row(3, gate_attendance=950), gate_row(4, gate_attendance=None)),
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

    conc_board = conc_lines((gate_row(1, gate_attendance=600), gate_row(2, gate_attendance=300),
                             gate_row(3, gate_home="Beta", gate_away="Alpha",
                                      gate_attendance=100), gate_row(4, gate_attendance=None)),
                            ticket_cents=1000)
    assert [row.conc_home for row in conc_board] == ["Alpha", "Beta"]
    assert conc_board[0].conc_share_basis_points == 9000 and conc_board[0].conc_gate_cents == 900000
    assert conc_board[0].conc_verdict == "dominant"
    assert conc_board[1].conc_cumulative_basis_points == 10000
    assert conc_board[1].conc_verdict == "material"


def test_conc_lines_refuses_bad_model() -> None:
    from seasonline.ticketing_boards import conc_lines

    assert_refusals((("gate_conc_ticket", lambda: conc_lines((gate_row(),), ticket_cents=-1)),
                     ("gate_conc_dominant",
                      lambda: conc_lines((gate_row(),), dominant_bp=0))), InputError)


def test_conc_shares_sum_to_season_gate() -> None:
    from seasonline.ticketing_boards import conc_lines

    conc_rows = tuple(gate_row(index + 1, gate_home=f"Club{index % 4}",
                               gate_away="Visitors", gate_attendance=100 + index * 53)
                      for index in range(12))
    conc_board = conc_lines(conc_rows, ticket_cents=450)
    assert sum(row.conc_gate_cents for row in conc_board) == (
        sum(row.gate_attendance or 0 for row in conc_rows) * 450)
    conc_cumulative = [row.conc_cumulative_basis_points for row in conc_board]
    assert conc_cumulative == sorted(conc_cumulative) and 9990 <= conc_cumulative[-1] <= 10000


def test_fcst_lines_exact_median_forecast() -> None:
    from seasonline.ticketing_boards import fcst_lines

    fcst_rows = tuple(gate_row(index + 1, gate_attendance=crowd)
                      for index, crowd in enumerate((400, 600, 800, 1000)))
    fcst_rows += (gate_row(5, gate_status="scheduled", gate_attendance=None),
                  gate_row(6, gate_status="confirmed", gate_attendance=None),
                  gate_row(7, gate_division="Cup", gate_attendance=200))
    fcst_board = fcst_lines(fcst_rows, ticket_cents=1000, min_played=3)
    assert fcst_board[0].fcst_division == "Premier" and fcst_board[0].fcst_median_attendance == 600
    assert fcst_board[0].fcst_remaining == 2 and fcst_board[0].fcst_gate_cents == 1200000
    assert fcst_board[0].fcst_low_cents == 1200000 and fcst_board[0].fcst_high_cents == 2000000
    assert fcst_board[1].fcst_verdict == "thin_evidence" and fcst_board[1].fcst_gate_cents is None


def test_fcst_lines_refuses_bad_evidence_floor() -> None:
    from seasonline.ticketing_boards import fcst_lines

    assert_refusals((("gate_fcst_ticket", lambda: fcst_lines((gate_row(),), ticket_cents=-1)),
                     ("gate_fcst_min_played",
                      lambda: fcst_lines((gate_row(),), min_played=0))), InputError)


def test_turn_variance_signs_and_tolerance_edge() -> None:
    from seasonline.ticketing_boards import turn_lines

    turn_cases = ((675, "as_expected"), (674, "shortfall"), (825, "as_expected"),
                  (826, "surge"), (750, "as_expected"), (0, "shortfall"))
    for turn_index, (turn_crowd, turn_expected_verdict) in enumerate(turn_cases):
        turn_board = turn_lines((gate_row(turn_index + 1, gate_attendance=turn_crowd),),
                                expected_fill_bp=7500, tolerance_bp=1000)
        assert turn_board[0].turn_verdict == turn_expected_verdict, turn_crowd
        assert turn_board[0].turn_variance == turn_crowd - 750


def test_conc_verdict_bands() -> None:
    from seasonline.ticketing_boards import conc_lines

    conc_rows = (gate_row(1, gate_home="Alpha", gate_attendance=500),
                 gate_row(2, gate_home="Beta", gate_away="Alpha", gate_attendance=400),
                 gate_row(3, gate_home="Gamma", gate_away="Alpha", gate_attendance=50),
                 gate_row(4, gate_home="Delta", gate_away="Alpha", gate_attendance=50))
    conc_board = conc_lines(conc_rows, ticket_cents=100, dominant_bp=5000)
    assert [(row.conc_home, row.conc_verdict) for row in conc_board] == [
        ("Alpha", "dominant"), ("Beta", "material"), ("Delta", "peripheral"),
        ("Gamma", "peripheral")]
    assert [row.conc_share_basis_points for row in conc_board] == [5000, 4000, 500, 500]


def test_fcst_complete_and_quartile_bracket() -> None:
    from seasonline.ticketing_boards import fcst_lines

    fcst_rows = tuple(gate_row(index + 1, gate_attendance=crowd)
                      for index, crowd in enumerate((100, 200, 300, 400, 500, 600)))
    fcst_board = fcst_lines(fcst_rows, ticket_cents=200, min_played=3)
    assert fcst_board[0].fcst_verdict == "complete" and fcst_board[0].fcst_median_attendance == 300
    assert fcst_board[0].fcst_low_attendance == 200 and fcst_board[0].fcst_high_attendance == 500
    assert fcst_board[0].fcst_gate_cents == 0 and fcst_board[0].fcst_remaining == 0


def test_gate_boards_ignore_unplayed_and_cancelled() -> None:
    from seasonline.ticketing_boards import conc_lines, turn_lines

    gate_rows = (gate_row(1, gate_status="cancelled"), gate_row(2, gate_status="forfeited"),
                 gate_row(3, gate_status="scheduled", gate_attendance=None))
    assert turn_lines(gate_rows) == () and conc_lines(gate_rows) == ()


def test_capacity_verdict_table() -> None:
    from seasonline.ticketing import capacity_lines

    cap_cases = ((0, "sparse", 0), (499, "sparse", 4990), (500, "healthy", 5000),
                 (949, "healthy", 9490), (950, "sellout", 9500),
                 (1000, "sellout", 10000), (1001, "over_capacity", 10010))
    for cap_index, (cap_crowd, cap_verdict, cap_fill) in enumerate(cap_cases):
        cap_board = capacity_lines((gate_row(cap_index + 1, gate_attendance=cap_crowd),))
        assert cap_board[0].cap_verdict == cap_verdict, cap_crowd
        assert cap_board[0].cap_fill_basis_points == cap_fill, cap_crowd
        assert cap_board[0].cap_headroom == 1000 - cap_crowd, cap_crowd


def test_mix_verdict_table() -> None:
    from seasonline.ticketing import mix_lines

    mix_cases = ((7000, 2000, "adult_led"), (2000, 7000, "concession_heavy"),
                 (1000, 1000, "comp_heavy"), (5000, 5000, "adult_led"),
                 (0, 0, "comp_heavy"), (10000, 0, "adult_led"))
    for mix_adult_bp, mix_concession_bp, mix_verdict in mix_cases:
        mix_board = mix_lines((gate_row(),), adult_bp=mix_adult_bp, concession_bp=mix_concession_bp)
        assert mix_board[0].mix_verdict == mix_verdict, (mix_adult_bp, mix_concession_bp)
        assert mix_board[0].mix_adult + mix_board[0].mix_concession \
            + mix_board[0].mix_complimentary == 800


def test_split_verdict_table() -> None:
    from seasonline.ticketing import split_lines

    split_cases = ((6000, 3000, 1000, "home_led"), (3000, 6000, 1000, "away_led"),
                   (4000, 2000, 4000, "levy_heavy"), (3333, 3333, 3334, "levy_heavy"),
                   (10000, 0, 0, "home_led"), (0, 10000, 0, "away_led"))
    for split_home_bp, split_away_bp, split_levy_bp, split_verdict in split_cases:
        split_board = split_lines((gate_row(),), home_bp=split_home_bp,
                                  away_bp=split_away_bp, levy_bp=split_levy_bp)
        assert split_board[0].split_verdict == split_verdict, split_home_bp
        assert split_board[0].split_home_cents + split_board[0].split_away_cents \
            + split_board[0].split_levy_cents == 800000


def test_comp_cap_table() -> None:
    from seasonline.ticketing import comp_lines

    comp_cases = ((1000, 20, 500, 50, 0), (400, 20, 500, 20, 0),
                  (399, 20, 500, 19, 1), (100, 20, 500, 5, 15),
                  (1000, 0, 0, 0, 0), (1000, 10, 0, 0, 10))
    for comp_capacity, comp_alloc, comp_bp, comp_cap, comp_excess in comp_cases:
        comp_board = comp_lines((gate_row(gate_capacity=comp_capacity),),
                                comp_per_fixture=comp_alloc, comp_cap_bp=comp_bp)
        assert comp_board[0].comp_cap == comp_cap, comp_capacity
        assert comp_board[0].comp_excess == comp_excess, comp_capacity


def test_turn_expected_fill_table() -> None:
    from seasonline.ticketing_boards import turn_lines

    turn_fill_cases = ((0, 0), (2500, 250), (5000, 500), (7500, 750),
                       (9999, 999), (10000, 1000))
    for turn_fill_bp, turn_expected in turn_fill_cases:
        turn_board = turn_lines((gate_row(),), expected_fill_bp=turn_fill_bp,
                                tolerance_bp=10000)
        assert turn_board[0].turn_expected == turn_expected, turn_fill_bp
        assert turn_board[0].turn_variance == 800 - turn_expected, turn_fill_bp


def test_conc_gate_cents_table() -> None:
    from seasonline.ticketing_boards import conc_lines

    conc_price_cases = ((0, 0), (1, 800), (250, 200000), (999, 799200),
                        (1000, 800000), (12345, 9876000))
    for conc_price, conc_gate in conc_price_cases:
        conc_board = conc_lines((gate_row(),), ticket_cents=conc_price)
        assert conc_board[0].conc_gate_cents == conc_gate, conc_price
        assert conc_board[0].conc_share_basis_points == 10000, conc_price


def test_fcst_median_table() -> None:
    from seasonline.ticketing_boards import fcst_lines

    fcst_median_cases = (((100,), 100), ((100, 300), 100), ((100, 200, 900), 200),
                         ((400, 100, 300, 200), 200), ((50, 50, 50, 50, 50), 50))
    for fcst_crowds, fcst_median in fcst_median_cases:
        fcst_rows = tuple(gate_row(index + 1, gate_attendance=crowd)
                          for index, crowd in enumerate(fcst_crowds))
        fcst_board = fcst_lines(fcst_rows, min_played=1)
        assert fcst_board[0].fcst_median_attendance == fcst_median, fcst_crowds


def test_gate_board_totals_reconcile_across_engines() -> None:
    from seasonline.ticketing import capacity_lines, split_lines
    from seasonline.ticketing_boards import conc_lines

    gate_rows = tuple(gate_row(index + 1, gate_attendance=100 * (index + 1))
                      for index in range(6))
    gate_capacity_total = sum(row.cap_gate_cents or 0
                              for row in capacity_lines(gate_rows))
    gate_split_total = sum(row.split_gate_cents for row in split_lines(gate_rows))
    gate_conc_total = sum(row.conc_gate_cents for row in conc_lines(gate_rows))
    assert gate_capacity_total == gate_split_total == gate_conc_total == 2100000
