"""Consent withdrawal propagation board."""

from datetime import date

from seasonline.consent_withdrawal import WithdrawalFact, withdrawal_board
from seasonline.errors import InputError
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_withdrawal_propagation_judged() -> None:
    board = withdrawal_board([
        WithdrawalFact("WD-1", date(2026, 10, 20), 4, 4),
        WithdrawalFact("WD-2", date(2026, 10, 25), 5, 3),
        WithdrawalFact("WD-3", date(2026, 9, 15), 3, 1),
    ], as_of=AS_OF)
    by_ref = {line.withdrawal_line_reference: line
              for line in board.withdrawal_lines}
    assert by_ref["WD-1"].withdrawal_line_verdict == "complete"
    assert by_ref["WD-2"].withdrawal_line_outstanding == 2
    assert by_ref["WD-2"].withdrawal_line_days_open == 7
    assert by_ref["WD-2"].withdrawal_line_verdict == "propagating"
    assert by_ref["WD-3"].withdrawal_line_days_open == 47
    assert by_ref["WD-3"].withdrawal_line_verdict == "overdue"
    assert board.withdrawal_incomplete == 2
    assert board.withdrawal_lines[0].withdrawal_line_reference == "WD-3"


def test_withdrawal_over_confirmed_named() -> None:
    board = withdrawal_board(
        [WithdrawalFact("WD-4", AS_OF, 2, 3)], as_of=AS_OF)
    assert board.withdrawal_lines[0].withdrawal_line_verdict == (
        "over_confirmed")
    assert board.withdrawal_incomplete == 0


def test_withdrawal_refusals() -> None:
    assert_refusals([
        ("withdrawal_no_requests", lambda: withdrawal_board([], as_of=AS_OF)),
        ("withdrawal_count_negative",
         lambda: withdrawal_board([WithdrawalFact("WD-1", AS_OF, -1, 0)],
                                  as_of=AS_OF)),
    ], InputError)
