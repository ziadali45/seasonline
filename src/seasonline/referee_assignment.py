"""Assign match officials to fixtures under grade and travel rules.

Officials declare a grade (higher is more senior), a home town,
unavailable dates and a weekly match cap; fixtures declare a date,
a minimum grade and a venue town; travel between towns is declared
in metres and is zero within a town.  Assignment is greedy by
scarcest fixture first, then improved by local swaps and
replacements that strictly lower total cost (travel plus a declared
penalty per surplus grade).  All arithmetic is integer, and a
fixture that cannot be covered refuses the whole plan rather than
returning partial cover an operator might mistake for complete.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date
from typing import NamedTuple

from seasonline.errors import RefusalError

__all__ = ("DistanceLeg", "Fixture", "Official", "assignment_cost",
           "eligible_officials", "travel_metres")

#: Metres charged per grade above a fixture's requirement.
DEFAULT_GRADE_WASTE_METRES = 5_000


class Official(NamedTuple):
    """One declared official; grade runs 1 (junior) to 10 (senior)."""

    official_id: str
    grade: int
    home_town: str
    unavailable_dates: tuple[date, ...] = ()
    max_matches_per_week: int = 2


class Fixture(NamedTuple):
    fixture_id: str
    match_date: date
    required_grade: int
    venue_town: str


class DistanceLeg(NamedTuple):
    """Declared one-way travel between two towns; legs are symmetric."""

    from_town: str
    to_town: str
    metres: int


def _bad(condition: bool, code: str, message: str) -> None:
    if condition:
        raise RefusalError(code, message)


def _validate(officials: tuple[Official, ...], fixtures: tuple[Fixture, ...],
              legs: tuple[DistanceLeg, ...]) -> dict[tuple[str, str], int]:
    """Validate declarations; return the symmetric distance table."""
    _bad(not officials, "referee_no_officials", "no officials declared")
    _bad(not fixtures, "referee_no_fixtures", "no fixtures declared")
    for label, ids in (("official", [o.official_id for o in officials]),
                       ("fixture", [f.fixture_id for f in fixtures])):
        _bad(len(set(ids)) != len(ids), f"referee_duplicate_{label}",
             f"{label} ids must be unique")
    for official in officials:
        _bad(not official.official_id.strip() or not official.home_town.strip(),
             "referee_blank_official", "official id and home town are required")
        _bad(not 1 <= official.grade <= 10, "referee_grade",
             "official grade outside 1..10")
        _bad(not 1 <= official.max_matches_per_week <= 7, "referee_weekly_cap",
             "weekly cap outside 1..7")
        _bad(len(set(official.unavailable_dates)) != len(official.unavailable_dates),
             "referee_duplicate_unavailable", "unavailable dates must be unique")
    for fixture in fixtures:
        _bad(not fixture.fixture_id.strip() or not fixture.venue_town.strip(),
             "referee_blank_fixture", "fixture id and venue town are required")
        _bad(not 1 <= fixture.required_grade <= 10, "referee_grade",
             "fixture grade outside 1..10")
    table: dict[tuple[str, str], int] = {}
    for leg in legs:
        _bad(not leg.from_town.strip() or not leg.to_town.strip(),
             "referee_blank_leg", "distance leg towns are required")
        _bad(leg.from_town == leg.to_town, "referee_self_leg",
             "a town needs no leg to itself")
        _bad(leg.metres < 0, "referee_negative_distance", "distance is negative")
        key = (min(leg.from_town, leg.to_town), max(leg.from_town, leg.to_town))
        _bad(key in table, "referee_duplicate_leg",
             f"distance {key[0]}-{key[1]} declared twice")
        table[key] = leg.metres
    towns = {o.home_town for o in officials} | {f.venue_town for f in fixtures}
    for home in towns:
        for venue in towns:
            if home < venue and (home, venue) not in table:
                raise RefusalError("referee_distance_missing",
                                   f"no distance declared between {home} and {venue}")
    return table


def _metres(table: dict[tuple[str, str], int], home: str, venue: str) -> int:
    return 0 if home == venue else table[(min(home, venue), max(home, venue))]


def _cost(table: dict[tuple[str, str], int], official: Official,
          fixture: Fixture, grade_waste_metres: int) -> int:
    surplus = official.grade - fixture.required_grade
    return (_metres(table, official.home_town, fixture.venue_town)
            + surplus * grade_waste_metres)


def travel_metres(official: Official, fixture: Fixture,
                  legs: Iterable[DistanceLeg]) -> int:
    """Declared travel for one pairing; zero within the same town."""
    return _metres(_validate((official,), (fixture,), tuple(legs)),
                   official.home_town, fixture.venue_town)


def assignment_cost(official: Official, fixture: Fixture,
                    legs: Iterable[DistanceLeg], *,
                    grade_waste_metres: int = DEFAULT_GRADE_WASTE_METRES) -> int:
    """Travel plus the surplus-grade penalty for one pairing."""
    _bad(grade_waste_metres < 0, "referee_grade_waste", "grade waste is negative")
    _bad(official.grade < fixture.required_grade, "referee_undergraded",
         f"{official.official_id} is below the required grade")
    return _cost(_validate((official,), (fixture,), tuple(legs)),
                 official, fixture, grade_waste_metres)


def _statically_eligible(official: Official, fixture: Fixture) -> bool:
    return (official.grade >= fixture.required_grade
            and fixture.match_date not in official.unavailable_dates)


def eligible_officials(fixture: Fixture, officials: Iterable[Official],
                       legs: Iterable[DistanceLeg], *,
                       grade_waste_metres: int = DEFAULT_GRADE_WASTE_METRES,
                       ) -> tuple[str, ...]:
    """Ids able to cover ``fixture`` on grade and availability, cheapest first.

    Weekly caps and same-day clashes depend on the rest of the plan,
    so they are not judged here.
    """
    pool = tuple(officials)
    table = _validate(pool, (fixture,), tuple(legs))
    _bad(grade_waste_metres < 0, "referee_grade_waste", "grade waste is negative")
    ranked = sorted((o for o in pool if _statically_eligible(o, fixture)),
                    key=lambda o: (_cost(table, o, fixture, grade_waste_metres),
                                   o.official_id))
    return tuple(o.official_id for o in ranked)
