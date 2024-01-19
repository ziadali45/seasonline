from datetime import date, time

import pytest

from seasonline.errors import InputError
from seasonline.timeutil import (
    age_on,
    days_between,
    minutes_of,
    overlaps,
    parse_date,
    parse_time,
    time_of,
)
from tests.factories import refused


@pytest.mark.parametrize(("bad", "code"), [
    ("2026-9-5", "date_format"), ("05/09/2026", "date_format"),
    ("05-09-2026", "date_format"), ("2026/09/05", "date_format"),
    ("20260905", "date_format"), ("", "date_format"),
    ("tomorrow", "date_format"), ("2026-02-30", "date_invalid"),
    ("2026-13-01", "date_invalid"),])
def test_parse_date_refuses_non_iso_and_impossible(bad: str, code: str) -> None:
    assert parse_date("2026-09-05") == date(2026, 9, 5)
    with refused(code, InputError):
        parse_date(bad)


@pytest.mark.parametrize(("bad", "code"), [
    ("7:45", "time_format"), ("19-45", "time_format"),
    ("3pm", "time_format"), ("15", "time_format"), ("", "time_format"),
    ("24:00", "time_invalid"), ("19:60", "time_invalid"),
    ("15:60", "time_invalid"),])
def test_parse_time_refuses_non_hhmm_and_impossible(bad: str, code: str) -> None:
    assert parse_time("19:45") == time(19, 45)
    assert minutes_of(parse_time("15:30")) == 930
    with refused(code, InputError):
        parse_time(bad)


def test_minutes_of_day_edges() -> None:
    assert minutes_of(time(19, 45)) == 1185
    assert minutes_of(time(0, 0)) == 0
    assert minutes_of(time(23, 59)) == 1439


def test_age_on_birthday_boundaries() -> None:
    assert age_on(date(2012, 9, 1), date(2026, 8, 31)) == 13
    assert age_on(date(2012, 9, 1), date(2026, 9, 1)) == 14
    born = date(2008, 9, 5)
    assert age_on(born, date(2026, 9, 4)) == 17
    assert age_on(born, date(2026, 9, 5)) == 18
    assert age_on(born, date(2026, 9, 6)) == 18
    leap = date(2008, 2, 29)
    assert age_on(leap, date(2026, 2, 28)) == 17
    assert age_on(leap, date(2026, 3, 1)) == 18
    with refused("date_of_birth_future", InputError):
        age_on(date(2027, 1, 1), date(2026, 1, 1))


def test_overlaps_half_open() -> None:
    assert overlaps(600, 700, 650, 750)
    assert not overlaps(600, 700, 700, 800)
    assert not overlaps(700, 800, 600, 700)
    assert overlaps(600, 900, 700, 800)


def test_days_between_signed() -> None:
    assert days_between(date(2026, 9, 1), date(2026, 9, 30)) == 29
    assert days_between(date(2026, 9, 30), date(2026, 9, 1)) == -29
    assert days_between(date(2026, 9, 1), date(2026, 9, 1)) == 0


@pytest.mark.parametrize(("minutes", "expected"), [
    (0, "00:00"), (65, "01:05"), (900, "15:00"), (1439, "23:59"),
    (1440, "24:00"),
])
def test_time_of_formats_minutes(minutes: int, expected: str) -> None:
    assert time_of(minutes) == expected


@pytest.mark.parametrize("minutes", [-1, 1441, 10000])
def test_time_of_refuses_past_midnight(minutes: int) -> None:
    with refused("time_range", InputError):
        time_of(minutes)
