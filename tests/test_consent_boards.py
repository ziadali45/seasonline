"""Consent coverage and withdrawal propagation boards."""

from datetime import date

from seasonline.consent_boards import (
    ConsentPurpose,
    WithdrawalFact,
    consent_board,
    withdrawal_board,
)
from seasonline.errors import InputError
from tests.factories import assert_refusals


def test_consent_coverage_per_purpose() -> None:
    board = consent_board([
        ConsentPurpose("registration", 500, 500, True),
        ConsentPurpose("photography", 500, 430, True),
        ConsentPurpose("marketing", 500, 210, False),
        ConsentPurpose("medical sharing", 500, 495, True),
    ])
    by_purpose = {line.consent_line_purpose: line
                  for line in board.consent_lines}
    assert by_purpose["registration"].consent_line_verdict == "complete"
    assert by_purpose["photography"].consent_line_coverage_bp == 8600
    assert by_purpose["photography"].consent_line_missing == 70
    assert by_purpose["photography"].consent_line_verdict == "required_gap"
    assert by_purpose["marketing"].consent_line_verdict == "optional_gap"
    assert board.consent_required_gaps == 2
    assert board.consent_players_missing == 365
    assert board.consent_lines[0].consent_line_purpose == "marketing"


def test_consent_over_recorded_named() -> None:
    board = consent_board([ConsentPurpose("registration", 10, 11, True)])
    assert board.consent_lines[0].consent_line_verdict == "over_recorded"
    assert board.consent_lines[0].consent_line_missing == -1
    assert board.consent_players_missing == 0


def test_consent_refusals() -> None:
    assert_refusals([
        ("consent_no_purposes", lambda: consent_board([])),
        ("consent_count_negative",
         lambda: consent_board([ConsentPurpose("registration", -1, 0, True)])),
    ], InputError)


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
