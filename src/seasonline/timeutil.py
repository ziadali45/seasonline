"""Explicit dates and times.

Domain and report code never reads the wall clock: anything time-relative
takes an explicit ``as_of`` date from the caller, which keeps results
reproducible and tests deterministic.  This module is the one home for
parsing and arithmetic on ISO dates/times.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, time

from seasonline.errors import InputError, stripped_text

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_TIME_RE = re.compile(r"^\d{2}:\d{2}$")


def parse_date(text: str, *, field: str = "date") -> date:
    """Parse a strict ``YYYY-MM-DD`` date or refuse with a typed error."""
    date_text = stripped_text(text)
    if not _DATE_RE.match(date_text):
        raise InputError("date_format", f"{field} {text!r} must be YYYY-MM-DD")
    year, month, day = (int(part) for part in date_text.split("-"))
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(year, month)[1]:
        raise InputError("date_invalid", f"{field} {text!r} is not a real calendar date")
    return date(year, month, day)


def parse_time(text: str, *, field: str = "time") -> time:
    """Parse a strict 24-hour ``HH:MM`` time or refuse."""
    time_text = stripped_text(text)
    if not _TIME_RE.match(time_text):
        raise InputError("time_format", f"{field} {text!r} must be HH:MM (24-hour)")
    hour, minute = int(time_text[:2]), int(time_text[3:])
    if hour > 23 or minute > 59:
        raise InputError("time_invalid", f"{field} {text!r} is not a real time of day")
    return time(hour, minute)


def parse_moment(text: str, *, field: str = "moment") -> datetime:
    """Parse ``YYYY-MM-DDTHH:MM:SS`` (optional trailing Z) exactly.

    Naive local moments only: an explicit offset is refused rather than
    silently converted, because deadlines are compared in league time.
    """
    moment_text = stripped_text(text)
    core = moment_text[:-1] if moment_text.endswith(("Z", "z")) else moment_text
    if len(core) != 19 or core[10] != "T":
        raise InputError("moment_format",
                         f"{field} {text!r} must be YYYY-MM-DDTHH:MM:SS")
    day = parse_date(core[:10], field=field)
    clock = parse_time(core[11:16], field=field)
    if core[16] != ":" or not core[17:].isdigit() or int(core[17:]) > 59:
        raise InputError("moment_invalid",
                         f"{field} {text!r} has no real seconds value")
    return datetime.combine(day, clock).replace(second=int(core[17:]))


def as_of_date(as_of: str) -> date:
    """Parse the explicit ``as_of`` day every report is read at.

    One spelling for the field name in refusals, and callers keep
    the parsed day so lexical comparisons use the normalized ISO
    form rather than the operator's padded spelling.
    """
    return parse_date(as_of, field="as_of")


def check_slot(scheduled_on: str, kickoff_at: str) -> None:
    """Refuse a fixture slot whose date or kickoff is malformed.

    Scheduling, rescheduling and playoff slot booking all validate
    the same pair before conflict checks; one spelling keeps the
    field names in refusal messages identical.
    """
    parse_date(scheduled_on, field="scheduled_on")
    parse_time(kickoff_at, field="kickoff_at")


def minutes_of(value: time) -> int:
    """Minutes since midnight; the unit all scheduling arithmetic uses."""
    return value.hour * 60 + value.minute


def time_of(minutes: int) -> str:
    """HH:MM for minutes since midnight; refuses a window past midnight."""
    if not 0 <= minutes <= 24 * 60:
        raise InputError("time_range", f"{minutes} minutes is not a time of day")
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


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


def turns_on(born: date, years: int) -> date:
    """Date a player turns ``years``; 29 Feb birthdays fall on 1 Mar
    in non-leap years, matching ``age_on`` exactly."""
    if (born.month, born.day) == (2, 29) and not calendar.isleap(born.year + years):
        return date(born.year + years, 3, 1)
    return date(born.year + years, born.month, born.day)


def add_months(anchor_day: date, months: int) -> date:
    """Add months keeping the anchor day, clamped only inside short months.

    Anchoring (31 Jan -> 28 Feb -> 31 Mar) stops a month-end schedule
    from drifting earlier every month, which chained addition would
    cause.  Instalment plans and fitness-test validity share this one
    month arithmetic rather than spelling it twice.
    """
    month_index = anchor_day.year * 12 + (anchor_day.month - 1) + months
    shifted_year, shifted_month = divmod(month_index, 12)
    shifted_day = min(anchor_day.day,
                      calendar.monthrange(shifted_year, shifted_month + 1)[1])
    return date(shifted_year, shifted_month + 1, shifted_day)


def overlaps(start_a: int, end_a: int, start_b: int, end_b: int) -> bool:
    """Half-open interval overlap in minutes; touching endpoints do not clash."""
    return start_a < end_b and start_b < end_a


def iso(day: date) -> str:
    return day.isoformat()


def occupancy_window(kickoff: str, match_minutes: int,
                     turnaround_minutes: int) -> tuple[int, int]:
    """Pitch-occupancy window [start, end) in minutes from midnight.

    A fixture holds its pitch and both teams for the match plus the
    division turnaround; scheduling, bookings and officials all measure
    that same window, so the arithmetic lives here exactly once.
    """
    start = minutes_of(parse_time(kickoff, field="kickoff_at"))
    return start, start + match_minutes + turnaround_minutes


def expiry_bucket(days_left: int | None, *, expired_label: str,
                  none_label: str) -> str:
    """Shared expiry bucketing: 30/90/180-day horizons, caller labels.

    Registration and certification forecasts bucket identically;
    only the words for already-expired and unrecorded differ, so
    the horizons live here once and cannot drift apart.
    """
    if days_left is None:
        return none_label
    if days_left < 0:
        return expired_label
    if days_left <= 30:
        return "within_30_days"
    if days_left <= 90:
        return "within_90_days"
    if days_left <= 180:
        return "within_180_days"
    return "later"
