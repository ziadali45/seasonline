"""Inter-league and cup calendar harmonisation engines.

League, cup and playoff divisions share clubs, venues and
officials, so a date that is clear inside one competition can
still clash across the combined calendar.  These pure engines
judge dated fixtures from every division together: same-day
cross-competition clashes, protected windows no fixture may
enter, and how densely each club's combined calendar runs.
Malformed input is a typed refusal, never a repaired calendar.
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from typing import NamedTuple

from seasonline.errors import refuse_input_if as _harm_bad


class DatedFixture(NamedTuple):
    """One fixture on the combined calendar, clubs already keyed."""

    harm_fixture_id: int
    harm_competition: str
    harm_on: date
    harm_home_club: str
    harm_away_club: str
    harm_venue: str | None = None
    harm_officials: tuple[str, ...] = ()
    harm_status: str = "scheduled"


class ClashLine(NamedTuple):
    """One resource double-booked across competitions on one day."""

    clash_kind: str
    clash_resource: str
    clash_on: date
    clash_competitions: tuple[str, ...]
    clash_fixture_ids: tuple[int, ...]
    clash_verdict: str


def checked_fixtures(fixtures: Sequence[DatedFixture]) -> tuple[DatedFixture, ...]:
    """Fixtures in date order, refusing blanks and duplicate ids.

    A club cannot play itself and an official cannot be named
    twice on one fixture; both shapes would fabricate clashes
    downstream, so they refuse here rather than being deduped.
    """
    _harm_bad(not fixtures, "harm_fixtures_empty", "at least one dated fixture is required")
    _harm_bad(any(row.harm_fixture_id < 1 for row in fixtures), "harm_fixture_id",
              "dated fixture id must be positive")
    _harm_bad(len({row.harm_fixture_id for row in fixtures}) != len(fixtures),
              "harm_fixture_duplicate", "dated fixture ids must be unique")
    _harm_bad(any(not row.harm_competition.strip() for row in fixtures),
              "harm_competition_blank", "dated fixture competition must be named")
    _harm_bad(any(not row.harm_home_club.strip() or not row.harm_away_club.strip()
                  for row in fixtures), "harm_club_blank", "dated fixture clubs must be named")
    _harm_bad(any(row.harm_home_club == row.harm_away_club for row in fixtures),
              "harm_club_self", "a club cannot play itself on the combined calendar")
    _harm_bad(any(row.harm_venue is not None and not row.harm_venue.strip()
                  for row in fixtures), "harm_venue_blank", "dated fixture venue must be named")
    _harm_bad(any(any(not name.strip() for name in row.harm_officials)
                  or len(set(row.harm_officials)) != len(row.harm_officials)
                  for row in fixtures), "harm_officials_bad",
              "dated fixture officials must be named once each")
    return tuple(sorted(fixtures, key=lambda row: (row.harm_on, row.harm_fixture_id)))


def _clash_resources(row: DatedFixture) -> tuple[tuple[str, str], ...]:
    """Every shared resource one fixture occupies on its date."""
    harm_resources = [("club", row.harm_home_club), ("club", row.harm_away_club)]
    if row.harm_venue is not None:
        harm_resources.append(("venue", row.harm_venue))
    harm_resources.extend(("official", name) for name in row.harm_officials)
    return tuple(harm_resources)


def clash_lines(fixtures: Sequence[DatedFixture]) -> tuple[ClashLine, ...]:
    """Same-day clashes where competitions collide over a resource.

    Only cross-competition collisions count: two league fixtures
    for one club on a day are that division's own scheduling
    fault, already judged there, while a league tie and a cup
    tie claiming the same club, venue or official is the
    harmonisation failure no single scheduler owns.  Rows sort
    club, venue, then official, earliest date first inside each.
    """
    clash_groups: dict[tuple[str, str, date], list[DatedFixture]] = {}
    for clash_row in checked_fixtures(fixtures):
        for clash_kind, clash_name in _clash_resources(clash_row):
            clash_groups.setdefault((clash_kind, clash_name, clash_row.harm_on),
                                    []).append(clash_row)
    clash_found: list[ClashLine] = []
    for (clash_kind, clash_name, clash_day), clash_rows in clash_groups.items():
        clash_competitions = tuple(sorted({row.harm_competition for row in clash_rows}))
        if len(clash_rows) > 1 and len(clash_competitions) > 1:
            clash_found.append(ClashLine(clash_kind=clash_kind, clash_resource=clash_name,
                clash_on=clash_day, clash_competitions=clash_competitions,
                clash_fixture_ids=tuple(sorted(row.harm_fixture_id for row in clash_rows)),
                clash_verdict="cross_competition"))
    clash_rank = {"club": 0, "venue": 1, "official": 2}
    return tuple(sorted(clash_found, key=lambda row: (clash_rank[row.clash_kind], row.clash_on,
                                                      row.clash_resource)))
