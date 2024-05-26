"""Loan limits, emergency loan and recall engine tests."""

import random
from datetime import date

from seasonline.errors import InputError
from seasonline.loan_rules import (
    LoanEntry,
    emergency_loan_verdict,
    loan_limit_board,
    recall_activation,
)
from tests.factories import assert_refusals


def test_loan_limit_board_exact_caps() -> None:
    board = loan_limit_board([
        LoanEntry("Borrowed One", "in", "Beta", loan_same_division=True),
        LoanEntry("Borrowed Two", "in", "Gamma", loan_same_division=True),
        LoanEntry("Borrowed Three", "in", "Delta", loan_same_division=True),
        LoanEntry("Lent One", "out", "Epsilon"),
        LoanEntry("Lent Two", "out", "Zeta", loan_same_division=True),
    ], club="Alpha", max_in=2, max_out=8, max_same_division_in=2)
    assert (board.loan_in_count, board.loan_out_count,
            board.loan_same_division_in) == (3, 2, 3)
    assert board.loan_blockers == ("loans_in_over_cap:3/2",
                                   "same_division_over_cap:3/2")
    assert board.loan_verdict == "blocked"
    clear = loan_limit_board([], club="Alpha")
    assert clear.loan_verdict == "within_limits"


JANUARY = [(date(2027, 1, 1), date(2027, 1, 31))]


def _emergency(registered: int, unavailable: int, *, open_now: bool = False):
    return emergency_loan_verdict(registered_goalkeepers=registered,
                                  unavailable_goalkeepers=unavailable,
                                  window_open=open_now)


def test_emergency_and_recall_exact() -> None:
    crisis = _emergency(3, 2)
    assert crisis.emergency_eligible is True
    assert crisis.emergency_fit_goalkeepers == 1
    open_window = _emergency(3, 3, open_now=True)
    assert open_window.emergency_blockers == ("window_open_sign_normally",)
    covered = _emergency(3, 1)
    assert covered.emergency_blockers == ("fit_goalkeepers:2/2",)
    windows = JANUARY
    active = recall_activation(windows, as_of=date(2027, 1, 20),
                               appearances=6, min_appearances=5)
    assert (active.recall_status, active.recall_days_left) == ("active", 11)
    short = recall_activation(windows, as_of=date(2027, 1, 20),
                              appearances=3, min_appearances=5)
    assert short.recall_status == "appearances_short"
    outside = recall_activation(windows, as_of=date(2027, 2, 1), appearances=9)
    assert outside.recall_status == "outside_window"


def test_loan_refusals() -> None:
    entry = LoanEntry("Kid", "in", "Beta")
    loan_cases = (
        ("loan_club_name", lambda: loan_limit_board([entry], club=" ")),
        ("loan_max_in", lambda: loan_limit_board([entry], club="Alpha",
                                                 max_in=21)),
        ("loan_max_out", lambda: loan_limit_board([entry], club="Alpha",
                                                  max_out=31)),
        ("loan_max_same_division", lambda: loan_limit_board(
            [entry], club="Alpha", max_in=1, max_same_division_in=2)),
        ("loan_entry_names", lambda: loan_limit_board(
            [entry._replace(loan_player="")], club="Alpha")),
        ("loan_direction", lambda: loan_limit_board(
            [entry._replace(loan_direction="sideways")], club="Alpha")),
        ("loan_counterpart_self", lambda: loan_limit_board(
            [entry._replace(loan_counterpart="Alpha")], club="Alpha")),
        ("loan_player_duplicate", lambda: loan_limit_board(
            [entry, entry], club="Alpha")),
        ("loan_goalkeepers", lambda: _emergency(11, 0)),
        ("loan_goalkeepers_unavailable", lambda: _emergency(2, 3)),
        ("recall_windows_empty", lambda: recall_activation(
            [], as_of=date(2027, 1, 1), appearances=0)),
        ("recall_window_span", lambda: recall_activation(
            [(date(2027, 2, 1), date(2027, 1, 1))],
            as_of=date(2027, 1, 1), appearances=0)),
        ("recall_appearances", lambda: recall_activation(
            JANUARY, as_of=date(2027, 1, 1), appearances=-1)),
        ("recall_min_appearances", lambda: recall_activation(
            JANUARY, as_of=date(2027, 1, 1), appearances=0,
            min_appearances=61)),
    )
    assert_refusals(loan_cases, InputError)


def test_loan_property_counts() -> None:
    rng = random.Random(121001)
    for loan_trial in range(100):
        entries = [LoanEntry(f"P{loan_trial}-{index}",
                             rng.choice(("in", "out")), f"Club{index}",
                             loan_same_division=rng.random() > 0.5)
                   for index in range(rng.randint(0, 11))]
        judged = loan_limit_board(entries, club="Alpha")
        assert judged.loan_in_count + judged.loan_out_count == len(entries)
        assert judged.loan_same_division_in <= judged.loan_in_count
