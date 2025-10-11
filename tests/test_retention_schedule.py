"""Record retention schedule board."""

from datetime import date

from seasonline.errors import InputError
from seasonline.retention_schedule import RetentionClass, retention_board
from tests.factories import assert_refusals

AS_OF = date(2026, 11, 1)


def test_retention_due_and_overdue() -> None:
    board = retention_board([
        RetentionClass("registrations", date(2025, 9, 1), 12, 800, 5),
        RetentionClass("medical notes", date(2026, 9, 1), 24, 300, 0),
        RetentionClass("photographs", date(2026, 8, 15), 2, 1200, 0),
    ], as_of=AS_OF)
    by_class = {line.retention_line_class: line
                for line in board.retention_lines}
    assert by_class["registrations"].retention_line_due_on == date(2026, 9, 1)
    assert by_class["registrations"].retention_line_deletable == 795
    assert by_class["registrations"].retention_line_verdict == "overdue"
    assert by_class["medical notes"].retention_line_verdict == (
        "within_retention")
    assert by_class["photographs"].retention_line_due_on == date(2026, 10, 15)
    assert by_class["photographs"].retention_line_verdict == "due"
    assert board.retention_overdue_records == 795


def test_retention_month_end_clamped() -> None:
    board = retention_board(
        [RetentionClass("registrations", date(2026, 1, 31), 1, 10, 0)],
        as_of=AS_OF)
    assert board.retention_lines[0].retention_line_due_on == date(2026, 2, 28)


def test_retention_refusals() -> None:
    assert_refusals([
        ("retention_no_classes", lambda: retention_board([], as_of=AS_OF)),
        ("record_retention_count_negative",
         lambda: retention_board(
             [RetentionClass("x", AS_OF, -1, 0, 0)], as_of=AS_OF)),
    ], InputError)
