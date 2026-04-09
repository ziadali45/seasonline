"""Record retention schedule board."""

from datetime import date

from seasonline.retention_schedule import ScheduleretentionClass, scheduleretention_board
from tests.factories import refusal_batch

AS_OF = date(2026, 11, 1)


def test_retention_due_and_overdue() -> None:
    board = scheduleretention_board((
        ScheduleretentionClass("registrations", date(2025, 9, 1), 12, 800, 5),
        ScheduleretentionClass("medical notes", date(2026, 9, 1), 24, 300, 0),
        ScheduleretentionClass("photographs", date(2026, 8, 15), 2, 1200, 0),
    ), as_of=AS_OF)
    by_class = {line.scheduleretention_line_class: line
                for line in board.scheduleretention_lines}
    assert by_class["registrations"].scheduleretention_line_due_on == date(2026, 9, 1)
    assert by_class["registrations"].scheduleretention_line_deletable == 795
    assert by_class["registrations"].scheduleretention_line_verdict == "overdue"
    assert by_class["medical notes"].scheduleretention_line_verdict == (
        "within_retention")
    assert by_class["photographs"].scheduleretention_line_due_on == date(2026, 10, 15)
    assert by_class["photographs"].scheduleretention_line_verdict == "due"
    assert board.scheduleretention_overdue_records == 795


def test_retention_month_end_clamped() -> None:
    board = scheduleretention_board(
        [ScheduleretentionClass("registrations", date(2026, 1, 31), 1, 10, 0)],
        as_of=AS_OF)
    assert board.scheduleretention_lines[0].scheduleretention_line_due_on == date(2026, 2, 28)


def test_retention_refusals() -> None:
    with refusal_batch("scheduleretention_refusals") as case:
        case("scheduleretention_no_classes", lambda: scheduleretention_board([], as_of=AS_OF))
        case("record_retention_count_negative",
         lambda: scheduleretention_board(
             [ScheduleretentionClass("x", AS_OF, -1, 0, 0)], as_of=AS_OF))
