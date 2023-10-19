"""Calendar generation: round-robin creation and mirrored previews.

Generation is all-or-nothing inside one transaction; every fixture goes
through the same conflict checks as a hand-scheduled one, so a clash in
the last round rolls the whole calendar back.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.domain_scheduling import schedule_fixture
from seasonline.errors import InputError, RefusalError
from seasonline.fixture_planning import (
    PlannedFixture,
    home_counts,
    mirror_errors,
    mirrored_calendar,
    pairing_counts,
    round_robin_rounds,
)
from seasonline.repository import Repository
from seasonline.store import Row
from seasonline.timeutil import parse_date, parse_time


def generate_round_robin(
    repo: Repository, *, division_id: int, first_round_on: str, kickoff_at: str,
    actor: str, at: str, double: bool = False, venue_id: int | None = None,
    round_gap_days: int = 7, mirror_venues: bool = False, ) -> list[Row]:
    """Create a full round-robin for active teams; all-or-nothing.

    Every fixture is conflict-checked inside one transaction, so a clash in
    round 9 rolls back rounds 1-8 instead of leaving a half-built calendar.
    With ``mirror_venues`` the calendar is the mirrored double round-robin:
    return fixtures swap home and away and sit at the other side's home
    venue, pitches numbered per venue within each round.
    """
    if round_gap_days < 1:
        raise InputError("round_gap", "round gap must be at least one day")
    first = parse_date(first_round_on, field="first_round_on")
    teams = repo.list_rows("team", status="active",
                           filters={"division_id": division_id}, order_by="name")
    if len(teams) < 2:
        raise RefusalError("round_robin_teams", "division needs at least two active teams")
    created: list[Row] = []
    with repo.store.transaction():
        if mirror_venues:
            for row in _mirrored_rows(teams, first, kickoff_at, round_gap_days):
                created.append(schedule_fixture(
                    repo, division_id=division_id,
                    home_team_id=row.home_team_id, away_team_id=row.away_team_id,
                    round_number=row.round_number,
                    scheduled_on=row.scheduled_on.isoformat(),
                    kickoff_at=kickoff_at, actor=actor, at=at,
                    venue_id=row.venue_id, pitch=row.pitch))
            return created
        rounds = round_robin_rounds([int(team["id"]) for team in teams],
                                    double=double)
        for index, pairs in enumerate(rounds):
            day = first + timedelta(days=index * round_gap_days)
            for pitch, (home, away) in enumerate(pairs, start=1):
                created.append(schedule_fixture(
                    repo, division_id=division_id, home_team_id=home, away_team_id=away,
                    round_number=index + 1, scheduled_on=day.isoformat(),
                    kickoff_at=kickoff_at, actor=actor, at=at,
                    venue_id=venue_id, pitch=pitch if venue_id else 1,
                ))
    return created


def _mirrored_rows(teams: list[Row], first: date, kickoff_at: str,
                   round_gap_days: int) -> tuple[PlannedFixture, ...]:
    """Mirrored plan rows for stored teams and their home venues."""
    kickoff = parse_time(kickoff_at, field="kickoff_at")
    return mirrored_calendar(
        [int(team["id"]) for team in teams],
        {int(team["id"]): team["home_venue_id"] for team in teams},
        first_round_on=first,
        kickoff_minutes=kickoff.hour * 60 + kickoff.minute,
        round_gap_days=round_gap_days)


def calendar_plan(repo: Repository, *, division_id: int, first_round_on: str,
                  kickoff_at: str,
                  round_gap_days: int = 7) -> dict[str, object]:
    """Preview the mirrored calendar without writing any fixture.

    Rows carry team and venue names beside ids; the summary certifies
    pairing counts, home balance and mirror correctness before commit.
    """
    first = parse_date(first_round_on, field="first_round_on")
    teams = repo.list_rows("team", status="active",
                           filters={"division_id": division_id}, order_by="name")
    if len(teams) < 2:
        raise RefusalError("round_robin_teams",
                           "division needs at least two active teams")
    rows = _mirrored_rows(teams, first, kickoff_at, round_gap_days)
    names = {int(team["id"]): team["name"] for team in teams}
    venue_ids = sorted({row.venue_id for row in rows if row.venue_id})
    venues = repo.get_many("venue", venue_ids)
    return {
        "division_id": division_id, "fixtures": len(rows),
        "rounds": max(row.round_number for row in rows),
        "pairings": len(pairing_counts(rows)),
        "meetings_per_pairing": sorted(set(pairing_counts(rows).values())),
        "home_counts": {names[team]: count
                        for team, count in sorted(home_counts(rows).items())},
        "mirror_errors": list(mirror_errors(rows)),
        "rows": [{"round": row.round_number, "leg": row.leg,
                  "home_team": names[row.home_team_id],
                  "away_team": names[row.away_team_id],
                  "venue": (venues[row.venue_id]["name"]
                            if row.venue_id in venues else None),
                  "pitch": row.pitch,
                  "scheduled_on": row.scheduled_on.isoformat()}
                 for row in rows]}


