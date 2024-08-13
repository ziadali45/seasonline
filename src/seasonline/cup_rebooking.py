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
    """Propose a clean date for every cup-displaced league fixture.

    ``slots`` is the combined calendar both clubs already play;
    the displaced fixture's own slot does not block its new
    date, but every other fixture inside the buffer does, and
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
    ordered = _checked_fixtures(fixtures)
    busy: dict[int, set[tuple[date, str]]] = {}
    cup_dates: dict[int, list[date]] = {}
    for slot in slots:
        busy.setdefault(slot.slot_team_id, set()).add(
            (slot.slot_on, slot.slot_competition))
        if slot.slot_competition == cup_competition:
            cup_dates.setdefault(slot.slot_team_id, []).append(slot.slot_on)
    reserved: dict[int, set[date]] = {}
    lines: list[RebookLine] = []
    for fixture in ordered:
        cup_on = _nearest_cup_on(fixture, cup_dates, min_gap_days)
        if cup_on is None:
            lines.append(RebookLine(
                fixture.fixture_id, fixture.home_team_id,
                fixture.away_team_id, fixture.fixture_on,
                "stands", None, 0, None))
            continue
        proposed: date | None = None
        for offset in range(1, horizon_days + 1):
            candidate = fixture.fixture_on + timedelta(days=offset)
            blocked = False
            for team_id in (fixture.home_team_id, fixture.away_team_id):
                taken = {day for day, competition
                         in busy.get(team_id, set())
                         if (day, competition) != (fixture.fixture_on,
                                                   league_competition)}
                taken |= reserved.get(team_id, set())
                if any(abs((day - candidate).days) <= min_gap_days
                       for day in taken):
                    blocked = True
                    break
            if not blocked:
                proposed = candidate
                break
        if proposed is not None:
            for team_id in (fixture.home_team_id, fixture.away_team_id):
                reserved.setdefault(team_id, set()).add(proposed)
        lines.append(RebookLine(
            fixture.fixture_id, fixture.home_team_id,
            fixture.away_team_id, fixture.fixture_on,
            "rebooked" if proposed else "no_slot", proposed,
            (proposed - fixture.fixture_on).days if proposed else 0,
            cup_on))
    return tuple(lines)
