"""Calendar generation: round-robin creation and mirrored previews.

Generation is all-or-nothing inside one transaction; every fixture goes
through the same conflict checks as a hand-scheduled one, so a clash in
the last round rolls the whole calendar back.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline import domain_bookings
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
from seasonline.repository import Repository, atomic
from seasonline.store import Row
from seasonline.timeutil import minutes_of, parse_date, parse_time, time_of


@atomic("generate_round_robin")
def generate_round_robin(
    repo: Repository, *, division_id: int, first_round_on: str, kickoff_at: str,
    actor: str, at: str, double: bool = False, venue_id: int | None = None,
    round_gap_days: int = 7, mirror_venues: bool = False,
    min_rest_hours: int = 0, allow_double_header: bool = False) -> list[Row]:
    """Create a full round-robin for active teams; all-or-nothing.

    Every fixture is conflict-checked inside one transaction, so a clash in
    round 9 rolls back rounds 1-8 instead of leaving a half-built calendar.
    With ``mirror_venues`` the calendar is the mirrored double round-robin:
    return fixtures swap home and away and sit at the other side's home
    venue, pitches numbered per venue within each round.  Rest rules apply
    across the whole generation: a ``min_rest_hours`` the round gap cannot
    honour refuses the calendar whole rather than placing short-rest rows.
    """
    if round_gap_days < 1:
        raise InputError("round_gap", "round gap must be at least one day")
    generate_first = parse_date(first_round_on, field="first_round_on")
    repo.get("division", division_id)
    generate_teams = _active_teams(repo, division_id)
    generate_planned = (_mirrored_rows(generate_teams, generate_first, kickoff_at, round_gap_days)
               if mirror_venues else
               _plain_rows(generate_teams, generate_first, kickoff_at, round_gap_days,
                           double=double, venue_id=venue_id))
    generate_created_fixtures: list[Row] = []
    for row in generate_planned:
        generate_created_fixtures.append(schedule_fixture(repo, division_id=division_id,
            home_team_id=row.home_team_id, away_team_id=row.away_team_id,
            round_number=row.round_number, scheduled_on=row.scheduled_on.isoformat(),
            kickoff_at=kickoff_at, actor=actor, at=at, venue_id=row.venue_id, pitch=row.pitch,
            min_rest_hours=min_rest_hours, allow_double_header=allow_double_header))
    return generate_created_fixtures


def _active_teams(repo: Repository, division_id: int) -> list[Row]:
    """Active division teams in name order; a calendar needs at least two."""
    active_teams = repo.list_rows("team", status="active",
                           filters={"division_id": division_id}, order_by="name")
    if len(active_teams) < 2:
        raise RefusalError("round_robin_teams", "division needs at least two active teams")
    return active_teams


def _plain_rows(teams: list[Row], first: date, kickoff_at: str,
                round_gap_days: int, *, double: bool,
                venue_id: int | None) -> tuple[PlannedFixture, ...]:
    """Single-venue plan rows: pitches numbered within each round."""
    plain_kickoff = minutes_of(parse_time(kickoff_at, field="kickoff_at"))
    plain_rounds = round_robin_rounds([int(team["id"]) for team in teams], double=double)
    plain_half = len(plain_rounds) // 2 if double else len(plain_rounds)
    return tuple(PlannedFixture(index + 1, 1 if index < plain_half else 2, plain_home, plain_away,
                       venue_id, plain_pitch if venue_id else 1,
                       first + timedelta(days=index * round_gap_days), plain_kickoff)
        for index, plain_pairs in enumerate(plain_rounds)
        for plain_pitch, (plain_home, plain_away) in enumerate(plain_pairs, start=1))


def _mirrored_rows(teams: list[Row], first: date, kickoff_at: str,
                   round_gap_days: int) -> tuple[PlannedFixture, ...]:
    """Mirrored plan rows for stored teams and their home venues."""
    mirrored_kickoff = parse_time(kickoff_at, field="kickoff_at")
    return mirrored_calendar([int(team["id"]) for team in teams],
        {int(team["id"]): team["home_venue_id"] for team in teams}, first_round_on=first,
        kickoff_minutes=minutes_of(mirrored_kickoff), round_gap_days=round_gap_days)


def calendar_plan(repo: Repository, *, division_id: int, first_round_on: str, kickoff_at: str,
                  round_gap_days: int = 7) -> dict[str, object]:
    """Preview the mirrored calendar without writing any fixture.

    Rows carry team and venue names beside ids; the summary certifies
    pairing counts, home balance and mirror correctness before commit.
    Each row also lists pitch-window conflicts against the live diary —
    venue gate, confirmed-booking blackouts and existing fixtures — so a
    blacked-out return leg is visible before generation is attempted.
    """
    calendar_first = parse_date(first_round_on, field="first_round_on")
    repo.get("division", division_id)
    calendar_teams = _active_teams(repo, division_id)
    rows = _mirrored_rows(calendar_teams, calendar_first, kickoff_at, round_gap_days)
    planned_division = repo.get("division", division_id)
    window = int(planned_division["match_minutes"]) + int(planned_division["turnaround_minutes"])
    calendar_kickoff = minutes_of(parse_time(kickoff_at))
    calendar_row_conflicts = [domain_bookings.booking_conflicts(
            repo, venue_id=row.venue_id, pitch=row.pitch,
            booked_on=row.scheduled_on.isoformat(), starts_at=kickoff_at,
            ends_at=time_of(calendar_kickoff + window))
        if row.venue_id else [] for row in rows]
    names = {int(team["id"]): team["name"] for team in calendar_teams}
    calendar_venue_ids = sorted({row.venue_id for row in rows if row.venue_id})
    venues = repo.get_many("venue", calendar_venue_ids)
    return {"division_id": division_id, "fixtures": len(rows),
        "rounds": max(row.round_number for row in rows), "pairings": len(pairing_counts(rows)),
        "meetings_per_pairing": sorted(set(pairing_counts(rows).values())),
        "home_counts": {names[team]: calendar_count
                        for team, calendar_count in sorted(home_counts(rows).items())},
        "mirror_errors": list(mirror_errors(rows)),
        "conflicted_rows": sum(1 for calendar_found in calendar_row_conflicts if calendar_found),
        "rows": [{"round": row.round_number, "leg": row.leg, "home_team": names[row.home_team_id],
                  "away_team": names[row.away_team_id], "venue": (venues[row.venue_id]["name"]
                            if row.venue_id in venues else None), "pitch": row.pitch,
                  "scheduled_on": row.scheduled_on.isoformat(), "conflicts": calendar_found}
                 for row, calendar_found in zip(rows, calendar_row_conflicts, strict=True)]}


