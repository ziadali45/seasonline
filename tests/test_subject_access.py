"""Subject access request board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.subject_access import AccessRequest, access_board
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_access_deadlines_judged() -> None:
    board = access_board([
        AccessRequest("SAR-1", date(2026, 9, 20), date(2026, 10, 10), 0),
        AccessRequest("SAR-2", date(2026, 9, 25), date(2026, 11, 1), 0),
        AccessRequest("SAR-3", date(2026, 10, 10), None, 0),
        AccessRequest("SAR-4", date(2026, 9, 1), None, 60),
    ], as_of=AS_OF)
    by_ref = {line.access_line_reference: line
              for line in board.access_lines}
    assert by_ref["SAR-1"].access_line_due_on == date(2026, 10, 20)
    assert by_ref["SAR-1"].access_line_verdict == "answered"
    assert by_ref["SAR-2"].access_line_verdict == "answered_late"
    assert by_ref["SAR-3"].access_line_days_remaining == 8
    assert by_ref["SAR-3"].access_line_verdict == "open"
    assert by_ref["SAR-4"].access_line_due_on == date(2026, 11, 30)
    assert board.access_breaches == 1
    assert board.access_open == 2


def test_access_due_soon_and_overdue() -> None:
    board = access_board([
        AccessRequest("SAR-5", date(2026, 10, 5), None, 0),
        AccessRequest("SAR-6", date(2026, 9, 15), None, 0),
    ], as_of=AS_OF)
    by_ref = {line.access_line_reference: line
              for line in board.access_lines}
    assert by_ref["SAR-5"].access_line_verdict == "due_soon"
    assert by_ref["SAR-6"].access_line_verdict == "overdue"
    assert board.access_breaches == 1


def test_access_refusals() -> None:
    assert_refusals([
        ("access_no_requests", lambda: access_board([], as_of=AS_OF)),
        ("access_extension_negative",
         lambda: access_board([AccessRequest("SAR-1", AS_OF, None, -1)],
                              as_of=AS_OF)),
    ], InputError)
