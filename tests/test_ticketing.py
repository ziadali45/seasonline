"""Gate fixture facts: validation refuses fabricated gate data."""

from datetime import date

from seasonline.errors import InputError
from seasonline.ticketing import GateFixture, checked_gate
from tests.factories import assert_refusals


def gate_row(fixture_id: int = 1, **overrides: object) -> GateFixture:
    """One played Premier fixture, 800 in a 1,000-capacity venue."""
    gate_base = GateFixture(gate_fixture_id=fixture_id, gate_division="Premier",
        gate_tier=1, gate_home="Alpha", gate_away="Beta", gate_on=date(2026, 9, 5),
        gate_status="played", gate_attendance=800, gate_capacity=1000,
        gate_venue="North Ground")
    return gate_base._replace(**overrides)


def test_checked_gate_sorts_by_date_then_id() -> None:
    gate_later = gate_row(2, gate_on=date(2026, 9, 12))
    gate_earlier = gate_row(3, gate_on=date(2026, 9, 5))
    assert [row.gate_fixture_id for row in checked_gate((gate_later, gate_earlier))] == [3, 2]


def test_checked_gate_refuses_malformed_facts() -> None:
    assert_refusals((
        ("gate_fixtures_empty", lambda: checked_gate(())),
        ("gate_fixture_id", lambda: checked_gate((gate_row(0),))),
        ("gate_fixture_duplicate", lambda: checked_gate((gate_row(1), gate_row(1)))),
        ("gate_names_blank", lambda: checked_gate((gate_row(gate_home=" "),))),
        ("gate_club_self", lambda: checked_gate((gate_row(gate_away="Alpha"),))),
        ("gate_tier", lambda: checked_gate((gate_row(gate_tier=21),))),
        ("gate_attendance_negative", lambda: checked_gate((gate_row(gate_attendance=-1),))),
        ("gate_capacity_negative", lambda: checked_gate((gate_row(gate_capacity=-5),))),
    ), InputError)


def test_checked_gate_keeps_unmeasured_facts_visible() -> None:
    gate_unmeasured = gate_row(gate_attendance=None, gate_capacity=None, gate_venue=None)
    gate_checked = checked_gate((gate_unmeasured,))
    assert gate_checked[0].gate_attendance is None and gate_checked[0].gate_capacity is None


def test_capacity_lines_exact_fill_and_gate() -> None:
    from seasonline.ticketing import capacity_lines

    cap_board = capacity_lines((gate_row(1), gate_row(2, gate_attendance=1100),
        gate_row(3, gate_attendance=None), gate_row(4, gate_status="scheduled"),
        gate_row(5, gate_attendance=960), gate_row(6, gate_attendance=300)),
        ticket_cents=1250)
    assert [row.cap_fixture_id for row in cap_board] == [2, 5, 1, 6, 3]
    assert [row.cap_verdict for row in cap_board] == [
        "over_capacity", "sellout", "healthy", "sparse", "unmeasured"]
    cap_alpha = cap_board[2]
    assert cap_alpha.cap_fill_basis_points == 8000 and cap_alpha.cap_headroom == 200
    assert cap_alpha.cap_gate_cents == 1000000
    assert cap_board[-1].cap_gate_cents is None and cap_board[-1].cap_fill_basis_points is None


def test_capacity_lines_refuses_bad_model() -> None:
    from seasonline.ticketing import capacity_lines

    assert_refusals((("gate_ticket_cents",
                      lambda: capacity_lines((gate_row(),), ticket_cents=-1)),
                     ("gate_sellout_bp",
                      lambda: capacity_lines((gate_row(),), sellout_bp=0))), InputError)


def test_capacity_fill_is_monotone_in_attendance() -> None:
    from seasonline.ticketing import capacity_lines

    cap_rows = tuple(gate_row(index + 1, gate_attendance=index * 137)
                     for index in range(12))
    cap_board = capacity_lines(cap_rows, ticket_cents=700)
    cap_fills = [row.cap_fill_basis_points or 0 for row in cap_board]
    assert cap_fills == sorted(cap_fills, reverse=True)
    assert all(row.cap_gate_cents == (row.cap_attendance or 0) * 700
               for row in cap_board)
    assert all((row.cap_headroom or 0) + (row.cap_attendance or 0) == 1000
               for row in cap_board)


def test_mix_lines_allocate_attendance_exactly() -> None:
    from seasonline.ticketing import mix_lines

    mix_board = mix_lines((gate_row(1), gate_row(2, gate_attendance=101),
                           gate_row(3, gate_attendance=None)),
                          adult_bp=7000, concession_bp=2000,
                          adult_cents=1200, concession_cents=600)
    assert [row.mix_fixture_id for row in mix_board] == [1, 2]
    mix_alpha = mix_board[0]
    assert (mix_alpha.mix_adult, mix_alpha.mix_concession,
            mix_alpha.mix_complimentary) == (560, 160, 80)
    assert mix_alpha.mix_gate_cents == 768000 and mix_alpha.mix_yield_cents == 960
    assert mix_alpha.mix_paid_share_basis_points == 9000
    assert mix_alpha.mix_verdict == "adult_led"
    assert sum((mix_board[1].mix_adult, mix_board[1].mix_concession,
                mix_board[1].mix_complimentary)) == 101


def test_mix_lines_refuses_bad_shares_and_prices() -> None:
    from seasonline.ticketing import mix_lines

    assert_refusals((("gate_mix_shares",
                      lambda: mix_lines((gate_row(),), adult_bp=8000, concession_bp=3000)),
                     ("gate_mix_prices",
                      lambda: mix_lines((gate_row(),), adult_cents=-1))), InputError)


def test_mix_counts_sum_to_attendance_for_many_crowds() -> None:
    from seasonline.ticketing import mix_lines

    mix_rows = tuple(gate_row(index + 1, gate_attendance=index * 37)
                     for index in range(15))
    for mix_line in mix_lines(mix_rows, adult_bp=6123, concession_bp=2877):
        assert (mix_line.mix_adult + mix_line.mix_concession
                + mix_line.mix_complimentary) == mix_line.mix_attendance
        assert mix_line.mix_gate_cents == (mix_line.mix_adult * 1200
                                           + mix_line.mix_concession * 600)


def test_split_lines_sum_to_gate_exactly() -> None:
    from seasonline.ticketing import split_lines

    split_board = split_lines((gate_row(1, gate_attendance=333),),
                              ticket_cents=999, home_bp=6000, away_bp=3000,
                              levy_bp=1000)
    split_alpha = split_board[0]
    assert split_alpha.split_gate_cents == 332667
    assert (split_alpha.split_home_cents + split_alpha.split_away_cents
            + split_alpha.split_levy_cents) == 332667
    assert split_alpha.split_verdict == "home_led"
    split_levy = split_lines((gate_row(1),), home_bp=4000, away_bp=2000, levy_bp=4000)
    assert split_levy[0].split_verdict == "levy_heavy"


def test_split_lines_refuses_unowned_remainder() -> None:
    from seasonline.ticketing import split_lines

    assert_refusals((("gate_split_shares",
                      lambda: split_lines((gate_row(),), home_bp=6000, away_bp=3000,
                                          levy_bp=500)),
                     ("gate_split_ticket",
                      lambda: split_lines((gate_row(),), ticket_cents=-1))), InputError)


def test_split_shares_never_create_or_destroy_cents() -> None:
    from seasonline.ticketing import split_lines

    split_rows = tuple(gate_row(index + 1, gate_attendance=index * 91 + 3)
                       for index in range(12))
    for split_line in split_lines(split_rows, ticket_cents=733, home_bp=5555,
                                  away_bp=3333, levy_bp=1112):
        assert (split_line.split_home_cents + split_line.split_away_cents
                + split_line.split_levy_cents) == split_line.split_gate_cents
        assert min(split_line.split_home_cents, split_line.split_away_cents,
                   split_line.split_levy_cents) >= 0


def test_comp_lines_exact_cap_and_excess() -> None:
    from seasonline.ticketing import comp_lines

    comp_board = comp_lines((gate_row(1), gate_row(2, gate_capacity=200),
                             gate_row(3, gate_capacity=None)),
                            comp_per_fixture=20, comp_cap_bp=500)
    assert [row.comp_fixture_id for row in comp_board] == [2, 1, 3]
    assert comp_board[0].comp_cap == 10 and comp_board[0].comp_excess == 10
    assert comp_board[0].comp_verdict == "over_cap"
    assert comp_board[1].comp_cap == 50 and comp_board[1].comp_verdict == "within_cap"
    assert comp_board[2].comp_verdict == "unmeasured" and comp_board[2].comp_cap is None


def test_comp_lines_refuses_bad_allocation() -> None:
    from seasonline.ticketing import comp_lines

    assert_refusals((("gate_comp_allocation",
                      lambda: comp_lines((gate_row(),), comp_per_fixture=-1)),
                     ("gate_comp_cap",
                      lambda: comp_lines((gate_row(),), comp_cap_bp=10001))), InputError)


def test_comp_excess_falls_as_capacity_grows() -> None:
    from seasonline.ticketing import comp_lines

    comp_rows = tuple(gate_row(index + 1, gate_capacity=100 * (index + 1))
                      for index in range(8))
    comp_excesses = [row.comp_excess or 0 for row in comp_lines(
        comp_rows, comp_per_fixture=30, comp_cap_bp=500)]
    assert comp_excesses == sorted(comp_excesses, reverse=True)
    assert comp_excesses[0] == 25 and comp_excesses[-1] == 0
