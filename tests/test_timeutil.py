from datetime import date, time

import pytest

from seasonline.errors import InputError
from seasonline.timeutil import (
    add_days,
    age_on,
    days_between,
    minutes_of,
    overlaps,
    parse_date,
    parse_time,
    season_year,
    time_of,
)


def test_parse_date_strict() -> None:
    assert parse_date("2026-09-05") == date(2026, 9, 5)
    for bad in ("2026-9-5", "05/09/2026", "2026-02-30", "", "20260905"):
        with pytest.raises(InputError):
            parse_date(bad)


def test_parse_time_strict() -> None:
    assert parse_time("19:45") == time(19, 45)
    for bad in ("7:45", "24:00", "19:60", "19-45"):
        with pytest.raises(InputError):
            parse_time(bad)


def test_minutes_round_trip_and_past_midnight() -> None:
    assert minutes_of(time(19, 45)) == 1185
    assert time_of(1185) == "19:45"
    assert time_of(1562) == "26:02"
    with pytest.raises(InputError):
        time_of(-1)


def test_age_on_birthday_boundary() -> None:
    born = date(2012, 9, 1)
    assert age_on(born, date(2026, 8, 31)) == 13
    assert age_on(born, date(2026, 9, 1)) == 14
    with pytest.raises(InputError):
        age_on(date(2027, 1, 1), date(2026, 1, 1))


def test_season_year_august_start() -> None:
    assert season_year(date(2026, 8, 1)) == 2026
    assert season_year(date(2027, 5, 31)) == 2026
    assert season_year(date(2026, 7, 31)) == 2025
    with pytest.raises(InputError):
        season_year(date(2026, 1, 1), start_month=13)


def test_overlaps_half_open() -> None:
    assert overlaps(600, 700, 650, 750)
    assert not overlaps(600, 700, 700, 800)
    assert not overlaps(700, 800, 600, 700)
    assert overlaps(600, 900, 700, 800)


def test_add_and_between() -> None:
    assert add_days(date(2026, 12, 31), 1) == date(2027, 1, 1)
    assert days_between(date(2026, 9, 1), date(2026, 9, 30)) == 29
    assert days_between(date(2026, 9, 30), date(2026, 9, 1)) == -29


def test_parse_date_strictness() -> None:
    assert parse_date("2026-09-05") == date(2026, 9, 5)
    for bad in ("2026-9-5", "05-09-2026", "2026/09/05", "2026-13-01",
                "2026-02-30", "", "tomorrow"):
        with pytest.raises(InputError):
            parse_date(bad)


def test_parse_time_and_minutes_round_trip() -> None:
    assert minutes_of(parse_time("15:30")) == 930
    assert time_of(930) == "15:30"
    assert time_of(0) == "00:00"
    assert time_of(1562) == "26:02"  # past-midnight durations render plainly
    for bad in ("24:00", "15:60", "3pm", "15", ""):
        with pytest.raises(InputError):
            parse_time(bad)


def test_age_on_birthday_boundaries() -> None:
    born = date(2008, 9, 5)
    assert age_on(born, date(2026, 9, 4)) == 17
    assert age_on(born, date(2026, 9, 5)) == 18
    assert age_on(born, date(2026, 9, 6)) == 18
    leap = date(2008, 2, 29)
    assert age_on(leap, date(2026, 2, 28)) == 17
    assert age_on(leap, date(2026, 3, 1)) == 18
