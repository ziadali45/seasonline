"""Rebooking cascade for league fixtures displaced by cup ties.

Displacement names the squeezed league fixtures; this engine
answers where they can go.  A league fixture is displaced when
a cup tie for either club sits inside the buffer, and its
rebooking is the earliest later date inside the horizon where
neither club has any fixture inside the buffer.  Proposals
reserve their dates as they are made, in fixture order, so
two displaced fixtures for one club cannot be rebooked onto
each other -- the cascade is the point.  A fixture with no
clean date inside the horizon reports ``no_slot`` rather than
a date that merely moves the squeeze.
"""

from collections.abc import Sequence
from datetime import date, timedelta
from typing import NamedTuple

from seasonline.cup_planning import CupFixtureSlot
from seasonline.cup_rest import nearest_day
from seasonline.errors import refuse_input_if as _rebook_bad


class LeagueFixture(NamedTuple):
    """One league fixture that a cup tie may displace."""

    fixture_id: int
    home_team_id: int
    away_team_id: int
    fixture_on: date


class RebookLine(NamedTuple):
    """Displacement verdict and proposed date for one fixture."""

    rebook_fixture_id: int
    rebook_home_team_id: int
    rebook_away_team_id: int
    rebook_original_on: date
    rebook_status: str
    rebook_proposed_on: date | None
    rebook_delay_days: int
    rebook_cup_on: date | None


def _checked_fixtures(
        fixtures: Sequence[LeagueFixture]) -> tuple[LeagueFixture, ...]:
    """League fixtures in date order, refusing malformed rows."""
    _rebook_bad(not fixtures, "rebook_fixtures_empty",
                "at least one league fixture is required")
    _rebook_bad(any(item.fixture_id < 1 or item.home_team_id < 1
                    or item.away_team_id < 1 for item in fixtures),
                "rebook_fixture_ids", "fixture and team ids must be positive")
    _rebook_bad(any(item.home_team_id == item.away_team_id
                    for item in fixtures),
                "rebook_fixture_self", "a team cannot play itself")
    ids = [item.fixture_id for item in fixtures]
    _rebook_bad(len(set(ids)) != len(ids), "rebook_fixture_duplicate",
                "a league fixture rebooks once")
    return tuple(sorted(fixtures,
                        key=lambda item: (item.fixture_on, item.fixture_id)))


def _nearest_cup_on(fixture: LeagueFixture,
                    cup_dates: dict[int, list[date]],
                    min_gap_days: int) -> date | None:
    """Nearest cup date inside the buffer for either club."""
    inside = [day for team_id in (fixture.home_team_id,
                                  fixture.away_team_id)
              for day in cup_dates.get(team_id, ())
              if abs((day - fixture.fixture_on).days) <= min_gap_days]
    if not inside:
        return None
    return nearest_day(inside, fixture.fixture_on)


def rebooking_plan(fixtures: Sequence[LeagueFixture],
                   slots: Sequence[CupFixtureSlot], *,
                   cup_competition: str = "cup",
                   league_competition: str = "league",
                   min_gap_days: int = 3,
                   horizon_days: int = 42) -> tuple[RebookLine, ...]:
    """Propose a clean date for every cup-displaced league league_fixture.

    ``slots`` is the combined calendar both clubs already play;
    the displaced league_fixture's own slot does not block its new
    date, but every other league_fixture inside the buffer does, and
    so does an earlier proposal in the same cascade.  Fixtures
    no cup tie squeezes report ``stands`` with no proposal.
    """
    _rebook_bad(not 0 <= min_gap_days <= 14, "rebook_gap",
                "displacement buffer must lie in 0..14 days")
    _rebook_bad(not 1 <= horizon_days <= 120, "rebook_horizon",
                "rebooking horizon must lie in 1..120 days")
    _rebook_bad(not cup_competition.strip()
                or not league_competition.strip()
                or cup_competition == league_competition,
                "rebook_competition_names",
                "cup and league competitions must be named and differ")
    ordered_fixtures = _checked_fixtures(fixtures)
    busy_dates: dict[int, set[tuple[date, str]]] = {}
    cup_dates_by_team: dict[int, list[date]] = {}
    for slot in slots:
        busy_dates.setdefault(slot.slot_team_id, set()).add(
            (slot.slot_on, slot.slot_competition))
        if slot.slot_competition == cup_competition:
            cup_dates_by_team.setdefault(slot.slot_team_id, []).append(slot.slot_on)
    reserved_dates: dict[int, set[date]] = {}
    rebook_lines: list[RebookLine] = []
    for league_fixture in ordered_fixtures:
        nearest_cup = _nearest_cup_on(league_fixture, cup_dates_by_team, min_gap_days)
        if nearest_cup is None:
            rebook_lines.append(RebookLine(
                league_fixture.fixture_id, league_fixture.home_team_id,
                league_fixture.away_team_id, league_fixture.fixture_on,
                "stands", None, 0, None))
            continue
        proposed_date: date | None = None
        for offset in range(1, horizon_days + 1):
            candidate = league_fixture.fixture_on + timedelta(days=offset)
            blocked = False
            for team_id in (league_fixture.home_team_id, league_fixture.away_team_id):
                taken = {day for day, competition
                         in busy_dates.get(team_id, set())
                         if (day, competition) != (league_fixture.fixture_on,
                                                   league_competition)}
                taken |= reserved_dates.get(team_id, set())
                if any(abs((day - candidate).days) <= min_gap_days
                       for day in taken):
                    blocked = True
                    break
            if not blocked:
                proposed_date = candidate
                break
        if proposed_date is not None:
            for team_id in (league_fixture.home_team_id, league_fixture.away_team_id):
                reserved_dates.setdefault(team_id, set()).add(proposed_date)
        rebook_lines.append(RebookLine(
            league_fixture.fixture_id, league_fixture.home_team_id,
            league_fixture.away_team_id, league_fixture.fixture_on,
            "rebooked" if proposed_date else "no_slot", proposed_date,
            (proposed_date - league_fixture.fixture_on).days if proposed_date else 0,
            nearest_cup))
    return tuple(rebook_lines)
