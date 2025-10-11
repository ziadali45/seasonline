"""Record retention schedule: due and overdue deletions.

Each record class declares a retention period from its
trigger date; records past period are due for deletion or
anonymisation, and overdue beyond a declared grace window
is named per class in heads, never averaged away.
"""

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_empty, refuse_negative

__all__ = ("RetentionBoard", "RetentionClass", "RetentionLine",
           "retention_board")


class RetentionClass(NamedTuple):
    """One record class: trigger, period, volume, holds."""

    retention_class: str
    retention_trigger_on: date
    retention_months: int
    retention_records: int
    retention_legal_holds: int


class RetentionLine(NamedTuple):
    """Retention verdict for one record class."""

    retention_line_class: str
    retention_line_due_on: date
    retention_line_deletable: int
    retention_line_verdict: str


class RetentionBoard(NamedTuple):
    """All classes with overdue deletions counted."""

    retention_lines: tuple[RetentionLine, ...]
    retention_overdue_records: int


def _add_months(day: date, months: int) -> date:
    year = day.year + (day.month - 1 + months) // 12
    month = (day.month - 1 + months) % 12 + 1
    month_days = (31, 29 if year % 4 == 0 and (year % 100 != 0
                                               or year % 400 == 0) else 28,
                  31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    return date(year, month, min(day.day, month_days[month - 1]))


def retention_board(classes: Sequence[RetentionClass], *, as_of: date,
                    grace_days: int = 30) -> RetentionBoard:
    """Retention due dates and overdue deletions per class."""
    refuse_empty(classes, "retention_no_classes",
                 "no record classes declared")
    refuse_negative("retention_grace_negative", "grace days", grace_days)
    lines: list[RetentionLine] = []
    overdue_records = 0
    for record_class in classes:
        refuse_negative("record_retention_count_negative",
                        f"class {record_class.retention_class!r}",
                        record_class.retention_months,
                        record_class.retention_records,
                        record_class.retention_legal_holds)
        due_on = _add_months(record_class.retention_trigger_on,
                             record_class.retention_months)
        deletable = (record_class.retention_records
                     - record_class.retention_legal_holds)
        days_past = (as_of - due_on).days
        verdict = ("within_retention" if days_past < 0
                   else "due" if days_past <= grace_days
                   else "overdue")
        if verdict == "overdue":
            overdue_records += max(0, deletable)
        lines.append(RetentionLine(record_class.retention_class, due_on,
                                   deletable, verdict))
    lines.sort(key=lambda line: line.retention_line_due_on)
    return RetentionBoard(tuple(lines), overdue_records)
