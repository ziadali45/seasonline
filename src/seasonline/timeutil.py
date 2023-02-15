"""Explicit dates and times.

Domain and report code never reads the wall clock: anything time-relative
takes an explicit ``as_of`` date from the caller, which keeps results
reproducible and tests deterministic.  This module is the one home for
parsing and arithmetic on ISO dates/times.
"""

from __future__ import annotations

import re
from datetime import date, time, timedelta

from seasonline.errors import InputError

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def parse_date(text: str, *, field: str = "date") -> date:
    """Parse a strict ``YYYY-MM-DD`` date or refuse with a typed error."""
    raw = text.strip()
    if not _DATE_RE.match(raw):
        raise InputError("date_format", f"{field} {text!r} must be YYYY-MM-DD")
    try:
        return date.fromisoformat(raw)
    except ValueError:
        raise InputError("date_invalid", f"{field} {text!r} is not a real calendar date") from None


def parse_time(text: str, *, field: str = "time") -> time:
    """Parse a strict 24-hour ``HH:MM`` time or refuse."""
    raw = text.strip()
    if not _TIME_RE.match(raw):
        raise InputError("time_format", f"{field} {text!r} must be HH:MM (24-hour)")
    hour, minute = int(raw[:2]), int(raw[3:])
    if hour > 23 or minute > 59:
        raise InputError("time_invalid", f"{field} {text!r} is not a real time of day")
    return time(hour, minute)


def minutes_of(value: time) -> int:
    """Minutes since midnight; the unit all scheduling arithmetic uses."""
    return value.hour * 60 + value.minute


def time_of(minutes: int) -> str:
    """Render minutes since midnight as ``HH:MM``; may exceed 24h as ``26:02``.

    Fixture boards report arrival/clearance times past midnight honestly
    instead of wrapping the clock, so hours above 23 are preserved.
    """
    if minutes < 0:
        raise InputError("time_negative", "minutes must not be negative")
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def add_days(day: date, days: int) -> date:
    return day + timedelta(days=days)


def days_between(start: date, end: date) -> int:
    """Signed whole days from ``start`` to ``end``."""
    return (end - start).days


def age_on(born: date, on: date) -> int:
    """Completed years of age on a date; refuses a birth date in the future."""
    if born > on:
        raise InputError("date_of_birth_future", "date of birth is after the reference date")
    years = on.year - born.year
    if (on.month, on.day) < (born.month, born.day):
        years -= 1
    return years


def season_year(day: date, *, start_month: int = 8) -> int:
    """League season year containing ``day`` for an August-start season."""
    if not 1 <= start_month <= 12:
        raise InputError("season_start_month", "start month must be 1..12")
    return day.year if day.month >= start_month else day.year - 1


def overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Half-open interval overlap in minutes; touching endpoints do not clash."""
    return start_a < end_b and start_b < end_a


def iso(day: date) -> str:
    return day.isoformat()
