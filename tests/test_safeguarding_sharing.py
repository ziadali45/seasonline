"""Safeguarding sharing board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.safeguarding_sharing import SharingFact, sharing_board
from tests.factories import assert_refusals


def test_sharing_basis_and_recording_judged() -> None:
    board = sharing_board([
        SharingFact("SG-1", "county welfare", "risk_of_harm",
                    date(2026, 10, 1), date(2026, 10, 2)),
        SharingFact("SG-2", "school", "consent",
                    date(2026, 10, 5), None),
        SharingFact("SG-3", "", "statutory_duty",
                    date(2026, 10, 6), date(2026, 10, 6)),
        SharingFact("SG-4", "police", "court_order",
                    date(2026, 10, 7), date(2026, 10, 15)),
        SharingFact("SG-5", "county welfare", "",
                    date(2026, 10, 8), date(2026, 10, 8)),
    ])
    by_ref = {line.sharing_line_reference: line
              for line in board.sharing_lines}
    assert by_ref["SG-1"].sharing_line_verdict == "recorded"
    assert by_ref["SG-2"].sharing_line_verdict == "unrecorded"
    assert by_ref["SG-3"].sharing_line_verdict == "without_basis_or_recipient"
    assert by_ref["SG-4"].sharing_line_verdict == "recorded_late"
    assert by_ref["SG-5"].sharing_line_verdict == "without_basis_or_recipient"
    assert board.sharing_unrecorded == 1
    assert board.sharing_without_basis == 2


def test_sharing_all_recorded() -> None:
    board = sharing_board([
        SharingFact("SG-1", "school", "consent",
                    date(2026, 10, 1), date(2026, 10, 1))])
    assert board.sharing_unrecorded == 0
    assert board.sharing_without_basis == 0


def test_sharing_refusals() -> None:
    assert_refusals([
        ("sharing_no_shares", lambda: sharing_board([])),
        ("sharing_basis_unknown",
         lambda: sharing_board([SharingFact(
             "SG-1", "school", "goodwill", date(2026, 10, 1), None)])),
    ], InputError)
