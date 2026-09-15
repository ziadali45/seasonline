"""Scheduling conflict blockers: venue, team, same-day and rest rules.

Split from ``domain_scheduling`` at the blocker seam: the write
verbs (schedule, postpone, reschedule, cancel) stay with the domain
module, while the read-only blocker queries ``fixture_conflicts``
composes live here.  Each blocker family is one function so a rule
change touches one query, not the whole conflict judgement.
"""

from __future__ import annotations

from datetime import date, timedelta

from seasonline.domain_bookings import venue_gate_blockers
from seasonline.fixture_constraints import (
    Blackout,
    TeamFixture,
    absolute_minutes,
    blackout_blockers,
    rest_blockers,
)
from seasonline.repository import Repository, json_ids
from seasonline.sql_shapes import (
    FIXTURE_DIVISION_JOIN,
    live_fixture_clause,
    team_fixture_clause,
)
from seasonline.store import Row
from seasonline.timeutil import (
    minutes_of,
    occupancy_window,
    overlaps,
    parse_date,
    parse_time,
)

LIVE_STATUSES = ("scheduled", "confirmed", "played", "forfeited")


def _venue_blockers(repo: Repository, venue_id: int, pitch: int,
                    scheduled_on: str, start: int, end: int) -> list[str]:
    """Shared venue gate plus confirmed-booking blackouts on the pitch."""
    found = venue_gate_blockers(repo, venue_id, pitch, start, end)
    venue_day = parse_date(scheduled_on, field="scheduled_on")
    # A late fixture crosses midnight into tomorrow's bookings, so
    # both days judge with their own date on the blackout.
    venue_bookings = repo.store.query(
        "SELECT booked_on, starts_at, ends_at, purpose FROM venue_bookings"
        " WHERE venue_id = ? AND pitch = ? AND booked_on BETWEEN ? AND ?"
        " AND status = 'confirmed' ORDER BY booked_on, starts_at",
        (venue_id, pitch, scheduled_on,
         (venue_day + timedelta(days=1)).isoformat()))
    blackouts = tuple(Blackout(
        venue_id, parse_date(str(row["booked_on"])),
        minutes_of(parse_time(str(row["starts_at"]))),
        minutes_of(parse_time(str(row["ends_at"]))),
        str(row["purpose"] or "booked")) for row in venue_bookings)
    found.extend(blackout_blockers(venue_id, venue_day, start, end - start, blackouts))
    return found


def _rest_blockers(repo: Repository, division: Row, team_ids: tuple[int, int],
                   day: date, start: int, end: int,
                   exclude_fixture_id: int | None, min_rest_hours: int,
                   allow_double_header: bool) -> list[str]:
    """Same-day and rest-hours blockers from each side's nearby fixtures."""
    span = max(2, min_rest_hours // 24 + 2)
    rest_rows = repo.store.query("SELECT f.id, f.scheduled_on, f.kickoff_at, f.home_team_id,"
        " f.away_team_id, d.match_minutes, d.turnaround_minutes"
        " FROM fixtures f" + FIXTURE_DIVISION_JOIN + " WHERE " + team_fixture_clause()
        + " AND " + live_fixture_clause(rest=True) + " AND (? IS NULL OR f.id != ?)"
        " AND f.scheduled_on BETWEEN ? AND ? ORDER BY f.scheduled_on, f.id",
        (json_ids(team_ids), json_ids(team_ids), exclude_fixture_id,
         exclude_fixture_id, (day - timedelta(days=span)).isoformat(),
         (day + timedelta(days=span)).isoformat()))
    rest_found: list[str] = []
    for side in dict.fromkeys(team_ids):
        candidate = TeamFixture(0, side, absolute_minutes(day, start), absolute_minutes(day, end))
        existing = []
        for fixture_row in [row for row in rest_rows if side in (
                row["home_team_id"], row["away_team_id"])]:
            other_day = parse_date(str(fixture_row["scheduled_on"]))
            other_start = absolute_minutes(
                other_day, minutes_of(parse_time(str(fixture_row["kickoff_at"]))))
            occupancy = int(fixture_row["match_minutes"]) + int(fixture_row["turnaround_minutes"])
            existing.append(TeamFixture(int(fixture_row["id"]), side, other_start,
                                        other_start + occupancy))
        rest_found.extend(f"team_rest:{side}:{reason}" for reason in rest_blockers(
            candidate, existing, min_rest_hours=min_rest_hours,
            allow_double_header=allow_double_header))
    return rest_found


def _team_blockers(repo: Repository, division_id: int,
                   home_team_id: int, away_team_id: int) -> tuple[dict[int, Row], list[str]]:
    """Existence, division and status blockers for the two teams."""
    teams = repo.get_many("team", [home_team_id, away_team_id])
    team_issue_list: list[str] = []
    for team_id in dict.fromkeys((home_team_id, away_team_id)):
        team = teams.get(team_id)
        if team is None:
            team_issue_list.append(f"team_not_found:{team_id}")
        if team is not None and int(team["division_id"]) != division_id:
            team_issue_list.append(f"team_not_in_division:{team_id}")
        if team is not None and team["status"] in ("withdrawn", "archived"):
            team_issue_list.append(f"team_not_active:{team_id}:{team['status']}")
    return teams, team_issue_list


def _same_day_blockers(repo: Repository, *, teams: dict[int, Row],
                       home_team_id: int, away_team_id: int,
                       venue_id: int | None, pitch: int, scheduled_on: str, start: int, end: int,
                       exclude_fixture_id: int | None) -> list[str]:
    """Pitch and team clashes with fixtures overlapping the window.

    Neighbouring days are included with a minute offset: a late
    kickoff's occupancy crosses midnight into the next day, and an
    early kickoff can collide with the previous day's tail.
    """
    day = parse_date(scheduled_on, field="scheduled_on")
    same_day = repo.store.query(
        "SELECT f.id, f.scheduled_on, f.kickoff_at, f.venue_id, f.pitch,"
        " f.home_team_id, f.away_team_id,"
        " d.match_minutes, d.turnaround_minutes FROM fixtures f" + FIXTURE_DIVISION_JOIN +
        " WHERE f.scheduled_on BETWEEN ? AND ? AND " + live_fixture_clause()
        + " AND (? IS NULL OR f.id != ?)",
        ((day - timedelta(days=1)).isoformat(), (day + timedelta(days=1)).isoformat(),
         exclude_fixture_id, exclude_fixture_id),)
    same_day_issue_list: list[str] = []
    for other in same_day:
        offset = (parse_date(str(other["scheduled_on"])) - day).days * 1440
        same_day_start, same_day_end = occupancy_window(
            str(other["kickoff_at"]), int(other["match_minutes"]), int(other["turnaround_minutes"]))
        same_day_start += offset
        same_day_end += offset
        if overlaps(start, end, same_day_start, same_day_end) and \
                venue_id is not None and other["venue_id"] == venue_id \
                and other["pitch"] == pitch:
            same_day_issue_list.append(f"venue_pitch_booked:{other['id']}")
        shared = ({home_team_id, away_team_id}
                  & {other["home_team_id"], other["away_team_id"]}
                  if overlaps(start, end, same_day_start, same_day_end) else set())
        for team_id in sorted(shared):
            same_day_issue_list.append(
                f"team_already_plays:{team_id}:fixture:{other['id']}")
    return same_day_issue_list


def _rest_day_blockers(repo: Repository, *, division: Row, teams: dict[int, Row], home_team_id: int,
                       away_team_id: int, scheduled_on: str, day: date,
                       exclude_fixture_id: int | None) -> list[str]:
    """Division rest-day blockers from nearby fixtures of either team."""
    rest = int(division["rest_days"])
    if not rest:
        return []
    nearby = repo.store.query("SELECT id, scheduled_on, home_team_id, away_team_id FROM fixtures"
        " WHERE " + team_fixture_clause("")
        + " AND " + live_fixture_clause("", rest=True) +
        " AND scheduled_on != ? AND (? IS NULL OR id != ?)"
        " AND scheduled_on BETWEEN ? AND ? ORDER BY scheduled_on, id",
        (json_ids((home_team_id, away_team_id)), json_ids((home_team_id, away_team_id)),
         scheduled_on, exclude_fixture_id, exclude_fixture_id,
         (day - timedelta(days=rest)).isoformat(), (day + timedelta(days=rest)).isoformat()),
    )
    rest_day_issue_list: list[str] = []
    for other in nearby:
        gap = abs((parse_date(str(other["scheduled_on"])) - day).days)
        playing = ({int(other["home_team_id"]), int(other["away_team_id"])}
                   if gap <= rest else set())
        for team_id in dict.fromkeys((home_team_id, away_team_id)):
            if team_id in playing and team_id in teams:
                rest_day_issue_list.append(
                    f"rest_days_shortfall:{team_id}:fixture:{other['id']}"
                    f":gap:{gap}:needs:{rest}")
    return rest_day_issue_list
